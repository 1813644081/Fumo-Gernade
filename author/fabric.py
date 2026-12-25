from geometry import *
from PIL import Image
from scipy.ndimage import (
    gaussian_filter,
    distance_transform_edt,
    maximum_filter,
    uniform_filter,
    zoom,
)
from scipy.spatial import cKDTree

rng = np.random.default_rng(142)


def rgb(t):
    return np.array(list(bytes.fromhex(t)), dtype="f4")


def byte(x):
    return np.clip(np.rint(x), 0, 255).astype("u1")


def down(a):
    return a.reshape(len(a) // 2, 2, a.shape[1] // 2, 2, *a.shape[2:]).mean((1, 3)).astype("f4")


def noise(sz, sd=0):
    n = rng.standard_normal(sz).astype("f4")
    if sd:
        n = gaussian_filter(n, sd)
    return n / n.std()


def fill(im, valid):
    nearest = distance_transform_edt(~valid, return_distances=False, return_indices=True)
    return im[tuple(nearest)]


def bakevis(obj, which):
    x, y, w, h = charts[which]
    loc = obj["chart"] == labels.index(which)
    rf = np.ascontiguousarray(obj["f"][loc[obj["f"][:, 0]]], "i4")
    uv = obj["uv"] * ATLAS - [x + 0.5, y + 0.5]
    v = np.ascontiguousarray(np.column_stack([uv, obj["occ"]]), "f4")
    z = np.empty((h, w), "f4")
    sampling.rv(v.ctypes.data, len(rf), rf.ctypes.data, w, h, z.ctypes.data, None, 0)
    q = z > -0.1
    occ = fill(z, q)
    g = gaussian_filter(occ, 3.9)
    if which == "face":
        g = gaussian_filter(occ, 10.0)
    return np.clip(g, 0, 1), q


def thread():
    # Project all raised layers through the original curved face, including the black surrounds and both highlights.
    res = charts["face"][2] * 2
    data = load(REPORT / "plush_source.json")["parts"]
    V = []
    N = []
    F = []
    M = []
    L = []
    base = 0
    colors = {
        "深酒红": "880A18",
        "石榴红": "EB313D",
        "绯红": "DC1E2C",
        "墨黑": "140F1A",
        "纯白": "FFFAF4",
        "米白": "E8D3C1",
    }
    material = list(colors)
    for i in [3, *range(8, 19)]:
        a = raw(i)
        ids = [material.index(k.split("/")[-1].strip()) for k in data[i]["materials"]]
        V.append(a["v"])
        N.append(a["n"])
        F.append(a["f"] + base)
        M.append(np.array(ids)[a["fm"]])
        base += len(a["v"])
    view = sampling.raster(
        np.vstack(V),
        np.vstack(F),
        res,
        az=0,
        el=0,
        frame=(np.array([0.0, -CENTER]), SPAN),
        cull=False,
    )
    norm = sampling.interp(np.vstack(N), view)
    mid = np.concatenate(M)[view["tri"]]
    mask = view["mask"]
    fillv = np.zeros((res, res, 3), "f4")
    shade = np.clip(0.5 * norm[:, 2] - 0.19 * norm[:, 0] - 0.38 * norm[:, 1] + 0.53, 0.56, 1.18)
    base_col = np.array([rgb(c) for c in colors.values()])[mid]
    shade = np.where(mid == 4, 1, np.where(mid == 5, 0.98, shade))
    fillv[mask] = base_col * shade[:, None]
    relief = np.zeros((res, res, 2), "f4")
    a = raw(0)
    hd = sampling.raster(a["v"], a["f"], res, az=0, el=0, frame=(np.array([0.0, -CENTER]), SPAN))
    ridge = np.where(mask, view["depth"] - hd["depth"], 0).clip(0, 0.19)
    ridge = gaussian_filter(ridge, 1.05)
    gy, gx = np.gradient(ridge * res / SPAN)
    relief[:, :, 0] = np.clip(-gx * 0.37, -0.44, 0.44)
    relief[:, :, 1] = np.clip(-gy * 0.37, -0.44, 0.44)
    return down(mask.astype("f4")), down(fillv), down(relief)


def capstitches():
    # Surface parametrization of the existing sewn backstitch. Each seam is projected to the cap, never to the face.
    a = sampling.load_np(W / "plush/sheet4.npz")
    c = raw(7)
    v = c["v"]
    _, j = cKDTree(a["v"]).query(v)
    # Infer UV gradients on adjacent rings, then map only the thin embroidery to the atlas.
    tree = cKDTree(a["v"])
    dist, idx = tree.query(v, 8)
    base = a["v"][idx[:, 0]]
    uv = a["uv"][idx[:, 0]]
    delta = a["v"][idx] - base[:, None]
    duv = a["uv"][idx] - uv[:, None]
    B = np.linalg.pinv(delta, rcond=0.041) @ duv
    co = uv + np.einsum("ij,ijk->ik", v - base, B)
    co[:, 1] = 1 - co[:, 1]
    w = charts["hat"][2]
    pts = np.ascontiguousarray(np.column_stack([co * (w - 28) + 13.5, np.ones(len(v))]), "f4")
    ff = np.ascontiguousarray(c["f"], "i4")
    z = np.empty((w, w), "f4")
    sampling.rv(pts.ctypes.data, len(ff), ff.ctypes.data, w, w, z.ctypes.data, None, 0)
    return gaussian_filter(maximum_filter((z > 0.5).astype("f4"), 2), 0.54)


def generate():
    a = sampling.load_np(D / "plush_0.npz")
    color = np.zeros((ATLAS, ATLAS, 4), "u1")
    pbr = np.full_like(color, 255)
    pbr[:, :, 0] = 0
    normal = np.full_like(color, 255)
    normal[:, :, :2] = 128
    for name, (x, y, w, h) in charts.items():
        sz = (h, w)
        zone = np.s_[y : y + h, x : x + w]
        blue = name in ("hat", "right", "left")
        tint = rgb("85D5FA" if blue else "FFF1E7")
        val = np.broadcast_to(tint, (*sz, 3)).copy()
        if name == "legs":
            v = (np.arange(h) - 13.5) / (h - 28)
            sh = np.clip((v - (1.0 - 1.302 / 3.72)) * 340 + 0.5, 0, 1).astype("f4")
            val = val * (1.0 - sh[:, None, None]) + rgb("EB343B") * sh[:, None, None]
        occ, inside = bakevis(a, name)
        print(
            name,
            "area",
            round(float(inside.mean()), 4),
            "AO",
            np.percentile(occ, [10, 50, 90]).round(3),
            flush=True,
        )
        low = noise(sz, 3.0)
        fine = noise(sz)
        fuzz = noise(sz, 0.81)
        pile = np.clip(0.58 * fine + 0.7 * fuzz + 0.22 * low, -2.8, 2.8)
        # Fine yarn direction changes across the cap, so it never reads as metal or hard plastic.
        gy, gx = np.gradient(pile)
        normalv = np.stack([-gx, -gy], -1) * (0.094 if blue else 0.076)
        rough = np.clip((0.86 if not blue else 0.84) + 0.025 * pile, 0.0, 1.0)
        val *= np.clip(1 + 0.023 * pile + 0.008 * low, 0.92, 1.08)[:, :, None]
        if name == "face":
            mask, stitch, relief = thread()
            shadow = gaussian_filter(mask, 4)
            val *= 1 - 0.122 * shadow[:, :, None]
            val = (1 - mask[:, :, None]) * val + stitch
            rough = rough * (1 - mask) + 0.62 * mask
            normalv = normalv * (1 - mask[:, :, None] * 0.76) + relief
        elif name == "hat":
            seam = capstitches()
            val *= 1 - 0.126 * seam[:, :, None]
            sy, sx = np.gradient(seam)
            normalv -= 0.45 * np.stack([sx, sy], 2)
        if blue:
            # Soft fold where two layers of cloth meet.
            d = distance_transform_edt(inside)
            val *= 1 - 0.038 * np.exp(-np.maximum(0, d)[:, :, None] / 5)
        occ = np.clip(occ, 0.0, 1.0)
        val *= 0.944 + 0.056 * occ[:, :, None]
        color[zone][:, :, :3] = byte(val)
        pbr[zone][:, :, 1] = byte(255 * rough)
        pbr[zone][:, :, 2] = byte((0.57 + 0.43 * occ) * 255.0)
        normal[zone][:, :, :2] = byte(128 + np.clip(normalv, -0.5, 0.5) * 127.0)
    # All maps use the native R8G8B8A8 layout, M/R/A packed into RGB, tangent X/Y in RG.
    np.savez(D / "plush_tex.npz", color=color, pbr=byte(down(down(pbr))), normal=byte(down(normal)))
    Image.fromarray(color[:, :, :3]).save(D / "fabric.png")
    Image.fromarray(normal[:, :, :3]).resize((768, 768), Image.Resampling.LANCZOS).save(
        D / "relief.png"
    )
    Image.fromarray(pbr[:, :, :3]).resize((512, 512), Image.Resampling.LANCZOS).save(D / "mra.png")
    Image.fromarray(color[:1232, :1232, :3]).resize((584, 584), Image.Resampling.LANCZOS).save(
        D / "face.png"
    )


if __name__ == "__main__":
    generate()
