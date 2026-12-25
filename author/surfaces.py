"""Compile the supplied procedural plush materials to a native Basic+ atlas and translucent sections.
The extra atlas charts are true orthographic bakes of the checked dress, with padding at each boundary.
"""

from compare import *
from scipy.ndimage import distance_transform_edt
from functools import lru_cache

ASSETS = ROOT / "compiled"
ASSETS.mkdir(exist_ok=True)


@lru_cache(1)
def nodes():
    return json.loads((ROOT / "source_overview.json").read_text("utf8"))


def materials(data):
    links = {
        m["name"]: next(n["inputs"] for n in m["nodes"] if n["type"] == "BSDF_PRINCIPLED")
        for m in nodes()[data["doll"]]["mats"]
        if any(n["type"] == "BSDF_PRINCIPLED" for n in m["nodes"])
    }
    props = []
    for i, m in enumerate(data["materials"]):
        lookup = links[m["name"]]
        alpha = float(lookup["Alpha"])
        if m.get("alpha_mix") and alpha == 1:
            alpha = 1.0 - float(m["alpha_mix"])
        props.append(
            dict(
                index=i,
                name=m["name"],
                rough=m["rough"],
                metal=float(lookup["Metallic"]),
                color=m["base"][:3],
                alpha=alpha,
                gradient=bool(m.get("attr")),
                plaid="格子布" in m["name"],
            )
        )
    return props


def byte(x):
    return np.rint(np.clip(x, 0, 1) * 255).astype("u1")


def resize_half(x):
    h, w, d = x.shape
    return np.rint(x.reshape(h // 2, 2, w // 2, 2, d).mean((1, 3))).astype("u1")


def texcell(idx):
    return np.array([(idx % 8) / 8, (idx // 8) / 8], np.float32)


def make_projectors(data, props, tile, rgba, pbr):
    """The three checkered panels have thousands of sewn color boundaries.
    Keep the exact per-face yarn colours in six charts for each piece instead of locking all grid vertices."""
    a = load_np(RAW / (data["key"] + ".npz"))
    cameras = [(0, 0), (90, 0), (180, 0), (-90, 0), (0, 90), (0, -90)]
    out = {}
    targets = [
        (i, o)
        for i, o in enumerate(data["objects"])
        if "格" in o["name"] and len(o["materials"]) == 8
    ]
    for no, (oi, o) in enumerate(targets):
        v = a["v"][o["v0"] : o["v0"] + o["nv"]]
        s = slice(o["f0"], o["f0"] + o["nf"])
        f = a["f"][s] - o["v0"]
        mat = a["mat"][s]
        assert all(props[k]["plaid"] for k in np.unique(mat))
        mats = np.array([m["color"] for m in props], np.float32)
        rough = np.array([m["rough"] for m in props])
        out[oi] = []
        for j, (az, el) in enumerate(cameras):
            idx = 40 + no * 8 + j
            x = (idx % 8) * tile
            y = (idx // 8) * tile
            cam = raster(v, f, res=tile, az=az, el=el, cull=False)
            center, span = cam["frame"]
            palette = np.zeros((tile, tile), np.int32)
            palette[cam["mask"]] = mat[cam["tri"]]
            nearest = distance_transform_edt(
                ~cam["mask"], return_distances=False, return_indices=True
            )
            palette = palette[nearest[0], nearest[1]]
            rgb = mats[palette]
            rgba[y : y + tile, x : x + tile, :3] = byte(srgb(rgb))
            pbr[y : y + tile, x : x + tile, 0] = 0
            pbr[y : y + tile, x : x + tile, 1] = byte(rough[palette])
            pbr[y : y + tile, x : x + tile, 2] = 235
            out[oi].append((idx, cam["rot"], center, span, cam["depth"]))
    assert len(out) == 3
    return out


def apply_charts(a, uv, charts):
    f = a["f"].astype("i4")
    v = a["v"]
    obj = a["obj"]
    # Pick the principal, front-facing, unoccluded projection of the original surface.
    fi = np.full(len(f), -1, "i4")
    maps = {}
    for oi, choices in charts.items():
        face = np.flatnonzero(obj[f[:, 0]] == oi)
        if not len(face):
            continue
        tris = f[face]
        p = v[tris]
        mid = p.mean(axis=1)
        nn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-8)
        scores = []
        for idx, rot, center, span, depth in choices:
            xy = mid @ rot
            xy2 = np.clip(
                np.floor(((xy[:, :2] - center) / span + 0.5) * len(depth)).astype(int),
                0,
                len(depth) - 1,
            )
            delta = depth[xy2[:, 1], xy2[:, 0]] - xy[:, 2]
            scores.append(nn @ rot[:, 2] - np.clip((delta - 0.012) * 12, 0, 1.5))
            maps[idx] = (rot, center, span)
        fi[face] = np.array([q[0] for q in choices])[np.argmax(np.stack(scores, 1), axis=1)]
    enc = (fi.astype(np.int64)[:, None] + 1) * len(v) + f
    val, idx = np.unique(enc, return_inverse=True)
    old = (val % len(v)).astype(int)
    chart = val // len(v) - 1
    new = {k: x[old] for k, x in a.items() if k != "f"}
    new["f"] = idx.reshape(-1, 3).astype("u4")
    tex = uv[old]
    for i, (rot, center, span) in maps.items():
        mask = chart == i
        tex[mask] = texcell(i) + ((new["v"][mask] @ rot[:, :2] - center) / span + 0.5) / 8
    return new, tex


def compile_one(d):
    key = d["key"]
    data = read_data(key)
    props = materials(data)
    high = load_np(LOD / (key + "_0.npz"))
    ao = np.ones(data["nv"], np.float32)
    ao[high["src"]] = np.load(AO / (key + ".npy"))
    size = 1024 if key == "09" else 512
    cell = size // 8
    assert len(props) <= 64
    rgba = np.zeros((size, size, 4), "u1")
    pbr = np.full_like(rgba, 255)
    pbr[:, :, 0] = 0
    pbr[:, :, 1] = 198
    norm = np.full_like(rgba, 255)
    norm[:, :, :2] = 128
    rng = np.random.default_rng(37459 + int(key))
    # The source woven and short-pile shaders use small variations about their linear base swatch.
    margin = 0.175
    steps = ((np.arange(cell) + 0.5) / cell - margin) / (1.0 - 2.0 * margin)
    ramp = np.clip(steps, 0, 1)
    coords = {}
    projectors = {}
    for m in props:
        idx = m["index"]
        name = m["name"]
        vx = high["v"][high["mat"] == idx]
        if not len(vx):
            continue
        x = idx % 8 * cell
        y = idx // 8 * cell
        region = np.s_[y : y + cell, x : x + cell]
        rgb = np.array(m["color"], np.float32)
        if m["gradient"]:
            src = high["color"][high["mat"] == idx]
            assert src.max() > 0.8
            vec = np.array([0.78, 0.59, -0.40], np.float32)
            space = src @ vec
            lo = space.min()
            span = space.max() - lo
            order = np.argsort(space)
            rgb = np.stack(
                [np.interp(ramp * span + lo, space[order], src[order, k]) for k in range(3)], -1
            )[None, :, :]
        else:
            vec = np.array([0.813, 0.309, 0.491], np.float32)
            space = vx @ vec
            lo = space.min()
            span = max(0.00001, space.max() - lo)
        coords[idx] = (vec, lo, span)
        g = rng.normal(size=(cell, cell))
        h = 0.52 * g + 0.12 * (
            np.roll(g, 1, 0) + np.roll(g, -1, 0) + np.roll(g, 1, 1) + np.roll(g, -1, 1)
        )
        grain = 0.014 if m["rough"] > 0.66 else 0.008
        # Keep the source hue: shadow only the occluded folds, leaving illuminated fabric untouched.
        rgba[region][:, :, :3] = byte(
            srgb(rgb * (1 + grain * h)[:, :, None] * (0.914 + 0.086 * ramp[:, None, None]))
        )
        pbr[region][:, :, 0] = byte(m["metal"])
        pbr[region][:, :, 1] = byte(m["rough"] + h * 0.018)
        pbr[region][:, :, 2] = byte(0.73 + 0.27 * ramp[:, None])
        norm[region][:, :, 0] = byte(0.502 + np.clip((h - np.roll(h, 1, 1)) * 0.022, -0.05, 0.05))
        norm[region][:, :, 1] = byte(0.502 + np.clip((h - np.roll(h, 1, 0)) * 0.021, -0.05, 0.05))
    if key == "09":
        projectors = make_projectors(data, props, cell, rgba, pbr)
    # Keep full spatial detail for the checked pattern, coarser maps for roughness and fibre response.
    np.savez(
        ASSETS / (key + "_tex.npz"), color=rgba, pbr=resize_half(pbr), normal=resize_half(norm)
    )
    info = dict(
        **d, properties=props, glass=[m["index"] for m in props if m["alpha"] < 0.999], levels=[]
    )
    for lev in range(9):
        a = high if lev == 0 else load_np(LOD / (key + "_" + str(lev) + ".npz"))
        vi = a["src"]
        vis = ao[vi]
        uv = np.empty((len(vi), 2), np.float32)
        for idx in np.unique(a["mat"]):
            mask = a["mat"] == idx
            vec, lo, span = coords[idx]
            q = (a["color"][mask] if props[idx]["gradient"] else a["v"][mask]) @ vec
            u = np.clip((q - lo) / span, 0, 1)
            uv[mask] = (
                texcell(idx) + (margin + (1.0 - 2.0 * margin) * np.stack((u, vis[mask]), 1)) / 8
            )
        if projectors and lev < 5:
            a, uv = apply_charts(a, uv, projectors)
        assert np.isfinite(uv).all() and uv.min() >= 0 and uv.max() <= 1
        assert np.all(np.ptp(a["mat"][a["f"]].astype(int), axis=1) == 0)
        # Sort by true draw pass (opaque or distinct tinted, transparent inserts).
        groups = np.full(len(a["mat"]), -1, np.int16)
        for mi in info["glass"]:
            groups[a["mat"] == mi] = mi
        facegroup = groups[a["f"][:, 0]]
        draws = []
        ff = []
        for group in np.unique(facegroup):
            part = a["f"][facegroup == group]
            draws.append((int(group), len(part) * 3))
            ff.append(part)
        f = np.concatenate(ff)
        assert f.max() < len(a["v"]) and draws[0][0] == -1
        info["levels"].append(dict(nv=len(a["v"]), nf=len(f), draws=draws))
        np.savez(
            ASSETS / (key + "_" + str(lev) + ".npz"),
            v=a["v"],
            n=a["n"],
            f=f,
            src=a["src"],
            uv=uv,
            mat=a["mat"],
            obj=a["obj"],
        )
    (ASSETS / (key + ".json")).write_text(json.dumps(info, indent=1, ensure_ascii=False), "utf8")
    print(
        "MATERIAL",
        key,
        d["doll"],
        size,
        len(props),
        info["glass"],
        info["levels"][0]["nv"],
        flush=True,
    )


if __name__ == "__main__":
    for d in choose(sys.argv[1:]):
        compile_one(d)
