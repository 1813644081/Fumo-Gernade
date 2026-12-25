"""Author visual buffers against the current native bind pose. The throw/pin/physics skeleton stays native."""

from rig_analysis import *
from identity import *
import ship_view
from functools import lru_cache

ASSETS = ROOT / "compiled"
TARGET = ROOT / "staging"
TARGET.mkdir(exist_ok=True)
# Physical placement is a seat point (on the central axis of the plush) and one uniform height.
# Values in mm, source +Z up and -Y front. Reorient the entire visual as one rigid object per unit.
# Only the holder is nonzero along Y on the hive, to line up with its nose-mounted canister.
MOUNTS = {
    "G-6": (166, -52, 0, 0),
    "G-7": (170, -66, 0, 0),
    "G-10": (174, -59, 0, 0),
    "G-12": (178, -80, 0, 0),
    "TED-63": (177, -83, 0, -3),
    "G-3": (177, -64, 0, 0),
    "G-4": (163, -59, 0, 1),
    "G-8": (186, -70, 0, 0),
    "G-11": (197, 0, 0, 0),
    "G-13": (172, -77, 0, -7),
    "G-16": (167, -74, 0, 0),
    "G-23": (200, -74, 0, 0),
    "G-31": (173, -73, 0, 0),
    "G-48": (302, -78, 0, 0),
    "G-50": (192, -68, 0, 0),
    "G-60": (243, -66, 0, 0),
    "G-89": (147, -49, 0, 0),
    "G-109": (341, -92, 0, 0),
    "G-123": (242, -84, 0, 0),
    "G-142": (153, -32, 0, 0),
    "G/40-K": (219, 0, 0, 0),
    "G/SH-39": (188, 0, 0, 0),
    "K-2": (228, -121, 0, 0),
    "TM-1": (211, 0, 0, 0),
    "BE-3": (243, -121, 0, 139),
    "child-c0b4": (86, 1, 0, 0),
    "child-bde5": (72, -36, 0, 0),
}
assert set(MOUNTS) == {d["code"] for d in inputs()}


def placement(d):
    data = get("raw/" + d["key"] + ".json")
    lo, hi = np.asarray(data["bbox"])
    height, z, x, y = np.array(MOUNTS[d["code"]], dtype=float) * 0.001
    unit_scale = height / (hi[2] - lo[2])
    # The face centre is a more stable reference than the outermost bow, ribbon, tail or weapon.
    core = next(o for o in data["objects"] if o["name"].startswith("脸"))
    seat = np.array([np.mean(core["bbox"], axis=0)[0], 0.0, lo[2]])
    mount = np.array([x, y, z])
    w = np.eye(4)
    w[:3, :3] = unit_scale * ship_view.rotation(d["code"])
    w[:3, 3] = mount - w[:3, :3] @ seat
    return w, seat, mount


def levels(d, r):
    # Order by native face detail: e.g. the first two G-23 LOD entries are not in numerical order.
    zz = {}
    for cat in ("visible", "shadow"):
        mm = sorted(
            [m for m in r["meshes"] if tags(m) == cat],
            key=lambda m: -sum(s[4] for s in m["sections"]),
        )
        order = (
            {3: [0, 2, 4], 4: [0, 1, 2, 4], 5: [0, 1, 2, 3, 4]}
            if cat == "visible"
            else {0: [], 1: [5], 2: [5, 7], 3: [5, 6, 8], 4: [5, 6, 7, 8]}
        )
        if d["code"].startswith("child-"):
            order = (
                {3: [4, 4, 4], 4: [3, 4, 4, 4]} if cat == "visible" else {0: [], 4: [6, 7, 8, 8]}
            )
        for m, l in zip(mm, order[len(mm)]):
            zz[m["index"]] = l
    return zz


def unitize(x):
    return x / np.maximum(1.0e-16, np.linalg.norm(x, axis=1, keepdims=True))


def pack_frame(normal, points, uv, faces):
    # Native 10+10 octahedron, diamond angle around the snapped normal, native UV handedness.
    n = unitize(normal.astype("f8"))
    nn = n / np.abs(n).sum(1)[:, None]
    xy = nn[:, :2].copy()
    neg = nn[:, 2] < 0
    xy[neg] = (1 - np.abs(xy[neg, ::-1])) * np.where(xy[neg] >= 0, 1, -1)
    x, y = np.clip(np.floor((xy + 1) * 511.5 + 0.5), 0, 1023).astype("i4").T
    word = x.astype("u4") | (y.astype("u4") << 10)
    a, b = x * 2 - 1023, y * 2 - 1023
    z = 1023 - abs(a) - abs(b)
    delta = np.minimum(z, 0)
    a = a + np.where(a >= 0, delta, -delta)
    b = b + np.where(b >= 0, delta, -delta)
    norm = unitize(np.column_stack([a, b, z]).astype("f8"))
    use_y = abs(z) < abs(b)
    t0 = unitize(
        np.stack(
            (np.where(use_y, b, z), np.where(use_y, -a, 0), np.where(use_y, 0, -a)), axis=1
        ).astype("f8")
    )
    b0 = np.cross(t0, norm)
    # Average valid triangle tangents in game DDS UV space.
    f = faces.astype("i4")
    p = points.astype(float)
    uv = uv.astype("<f2").astype("f8")
    x0, x1, x2 = f.T
    u1 = uv[x1] - uv[x0]
    u2 = uv[x2] - uv[x0]
    e1 = p[x1] - p[x0]
    e2 = p[x2] - p[x0]
    det = u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]
    sign = np.sign(det)
    tang = unitize(e1 * u2[:, 1, None] - e2 * u1[:, 1, None]) * sign[:, None]
    bit = unitize(e2 * u1[:, 0, None] - e1 * u2[:, 0, None]) * sign[:, None]

    def sum_per_vertex(vec):
        return np.column_stack(
            [np.bincount(f.ravel(), weights=row.repeat(3), minlength=len(n)) for row in vec.T]
        )

    t = sum_per_vertex(tang)
    bt = sum_per_vertex(bit)
    x = (t * t0).sum(1)
    y = (t * b0).sum(1)
    valid = (abs(x) + abs(y)) > 1.0e-6
    xx = x / np.maximum(1.0e-8, np.abs(x) + np.abs(y))
    angle = np.where(y < 0, xx + 1, 3 - xx) * 0.25
    ang = np.clip(np.floor(angle * 1023 + 0.5), 0, 1023).astype("u4")
    # A neutral angle is well-defined on normal-only or constant-UV vertices.
    ang[~valid] = 511
    hand = np.where((np.cross(norm, t) * bt).sum(1) < 0, 3, 1).astype("u4")
    return word | (ang << 20) | (hand << 30)


def vertexbuf(layout, pts, norm, uv, f, local):
    count = len(pts)
    stride = layout["stride"]
    buf = bytearray(count * stride)
    offset = 0

    def col(dtype, n=1):
        nonlocal offset
        item = np.dtype(dtype).itemsize
        z = np.ndarray((count, n), dtype=dtype, buffer=buf, offset=offset, strides=(stride, item))
        offset += n * item
        return z

    assert (local is None) == (not any(k[0] == 7 for k in layout["components"]))
    for kind, fmt, idx, _ in layout["components"]:
        if (kind, fmt) == (0, 2):
            col("<f4", 3)[:] = pts
        elif (kind, fmt) == (1, 30):
            col("<u4")[:, 0] = pack_frame(norm, pts, uv, f)
        elif (kind, fmt) == (4, 33):
            col("<f2", 2)[:] = uv
        elif (kind, fmt) == (5, 4):
            col("u1", 4)[:] = 255
        elif (kind, fmt) == (7, 0):
            col("<f4")[:, 0] = 1.0
        elif (kind, fmt) == (7, 33):
            col("<f2", 2)[:, 0] = 1.0
        elif (kind, fmt) == (7, 29):
            col("<u4")[:, 0] = 0xC00003FF
        elif (kind, fmt) == (6, 28):
            # All influences, including the zero-weight lanes, reference a valid body node.
            col("u1", 4)[:] = local
        else:
            raise AssertionError((kind, fmt))
    assert offset == stride
    return buf


def align(b, num=16):
    b.extend(bytes((-len(b)) % num))


def append(b, x):
    align(b)
    start = len(b)
    b.extend(x)
    return start


def put(b, k, v):
    struct.pack_into("<I", b, k, v)


def mesh_record(old, pos, sections):
    slots = [slotid for slotid, _, _, _, _, _ in sections]
    lo = pos.min(0) - 0.0004
    hi = pos.max(0) + 0.0004
    radius = max(np.linalg.norm(pos, axis=1).max(), np.linalg.norm((hi - lo) * 0.5)) + 0.0005
    out = bytearray(old[:128])
    struct.pack_into("<7f", out, 8, *lo, *hi, radius)
    struct.pack_into("<2I", out, 104, len(slots), 128)
    struct.pack_into("<2I", out, 120, len(slots), 128 + 4 * len(slots))
    out.extend(struct.pack(f"<{len(slots)}I", *[int(i, 16) for i in slots]))
    for i, (_, vo, vc, io, ic, grp) in enumerate(sections):
        out.extend(struct.pack("<6I", i, vo, vc, io, ic, grp))
    return out


def binding_data(b):
    keys = sorted(b)
    return (
        struct.pack("<I", len(keys))
        + struct.pack("<%dI" % len(keys), *(int(i, 16) for i in keys))
        + struct.pack("<%dQ" % len(keys), *(int(b[i], 16) for i in keys))
    )


def meshblock(c, recs):
    off = u(c, 100)
    n = u(c, off)
    assert n == len(recs)
    out = bytearray(c[off : off + 4 + 8 * n])
    for i, recd in enumerate(recs):
        put(out, 4 + 4 * i, append(out, recd))
    align(out)
    return out


def studio(d, rig):
    c, g, s = native(d["unit"])
    assert not s and u(c, 96) + 16 == len(c) and u(c, 104) == u(c, 108) == 0
    assert u(c, 92) < u(c, 100) < u(c, 112) < u(c, 96)
    raw = bytearray(c[: u(c, 100)])
    gpu = bytearray()
    entries = []
    slotmap = binds(c)
    lv = levels(d, rig)
    compiled = get("compiled/" + d["key"] + ".json")
    model, seat, mount = placement(d)
    key = d["key"]
    addslots = {}
    blocks = []
    for j, a in enumerate(arr(c, 100)):
        m = rig["meshes"][j]
        end = max(u(c, a + 108) + 4 * u(c, a + 104), u(c, a + 124) + 24 * u(c, a + 120))
        blocks.append(c[a : a + end])
    for j, layout in enumerate(rig["layouts"]):
        meshes = [m for m in rig["meshes"] if m["stream"] == j]
        # Preserve the original buffer, draw and byte order on the static collision/warning streams.
        streamoff = arr(c, 92)[j]
        vbo, vbytes, ibo, ibytes = layout["buffers"]
        drawn = [m for m in meshes if m["index"] in lv]
        if not drawn:
            vo = append(gpu, g[vbo : vbo + vbytes])
            io = append(gpu, g[ibo : ibo + ibytes])
            put(raw, streamoff + 416, vo)
            put(raw, streamoff + 424, io)
            continue
        assert all(tags(m) != "collision" or d["code"] == "K-2" for m in meshes)
        use32 = any(compiled["levels"][lv[m["index"]]]["nv"] > 65535 for m in drawn)
        stride = layout["stride"]
        idxsz = 4 if use32 else 2
        vb = bytearray()
        ib = bytearray()
        for m in sorted(meshes, key=lambda a: a["sections"][0][1]):
            i = m["index"]
            vo = len(vb) // stride
            io = len(ib) // idxsz
            if i not in lv:
                # TED-63's small active fuse overlay and K-2's shared shadow/collision stream.
                assert tags(m) in ("extra", "collision") and len(m["sections"]) == 1
                _, v0, nv, i0, ni, _ = m["sections"][0]
                bs = 4 if layout["index_format"] else 2
                if tags(m) == "collision":
                    assert (v0, i0, bs) == (vo, io, idxsz)
                vb.extend(g[vbo + v0 * stride : vbo + (v0 + nv) * stride])
                ib.extend(
                    np.frombuffer(g, "<u%d" % bs, count=ni, offset=ibo + i0 * bs)
                    .astype("<u%d" % idxsz)
                    .tobytes()
                )
                rec = bytearray(blocks[i])
                start = u(rec, 124)
                put(rec, start + 4, vo)
                put(rec, start + 12, io)
                blocks[i] = rec
                continue
            level = lv[i]
            meta = compiled["levels"][level]
            with np.load(ASSETS / (key + "_" + str(level) + ".npz")) as a:
                v, n, uv, f = (a[x] for x in ("v", "n", "uv", "f"))
            # Turn the stock draw's inverse bind and the chosen subject's seat into a rigid mount.
            # In bind pose x_world @ mount_local == model on every point, including all accessories.
            world, palette = mb(c, m, d["node"])
            assert np.allclose(world, xform(c)[m["transform"]], atol=2.0e-5)
            assert np.linalg.det(world[:3, :3]) > 0.9999
            mat = np.linalg.inv(world) @ model
            pos = affine(mat, v).astype("<f4")
            assert np.max(abs(affine(world, pos) - affine(model, v))) < 1.0e-6
            normal = unitize(n @ np.linalg.inv(mat[:3, :3]))
            vb.extend(vertexbuf(layout, pos, normal, uv, f, palette))
            ib.extend(f.astype("<u%d" % idxsz).tobytes())
            records = []
            if tags(m) == "shadow":
                records = [(m["mats"][0], vo, len(v), io, f.size, 0)]
            else:
                for kind, count in meta["draws"]:
                    sid = slot(key, kind)
                    addslots[sid] = material(key, kind)
                    records.append((sid, vo, len(v), io, count, 0))
                    io += count
            blocks[i] = mesh_record(blocks[i], pos, records)
            entries.append(
                dict(
                    mesh=i,
                    role=tags(m),
                    level=level,
                    bone=d["node"] if palette is not None else None,
                    local_index=palette,
                    mount_local=mat.tolist(),
                    vertices=len(v),
                    triangles=len(f),
                    slots=[x[0] for x in records],
                )
            )
        assert len(vb) % stride == len(ib) % idxsz == 0
        vo = append(gpu, vb)
        io = append(gpu, ib)
        put(raw, streamoff + 352, len(vb) // stride)
        struct.pack_into("<II", raw, streamoff + 392, len(ib) // idxsz, int(use32))
        struct.pack_into("<4I", raw, streamoff + 416, vo, len(vb), io, len(ib))
    visual = {slotid for m in rig["meshes"] if tags(m) == "visible" for slotid in m["mats"]}
    assert not set(addslots) & set(slotmap)
    for k in visual:
        slotmap.pop(k)
    slotmap.update(addslots)
    assert len(entries) == len(lv)
    newoff = append(raw, meshblock(c, blocks))
    assert newoff == u(c, 100)
    put(raw, 112, append(raw, binding_data(slotmap)))
    put(raw, 96, append(raw, c[u(c, 96) :]))
    assert binds(raw) == slotmap
    assert len(raw) % 16 == 0
    dest = TARGET / (d["unit"] + "." + UNIT)
    for ext, blob in ((".main", raw), (".gpu", gpu)):
        Path(str(dest) + ext).write_bytes(blob)
    return dict(
        **d,
        origin=seat.tolist(),
        mount=mount.tolist(),
        similarity=model.tolist(),
        draws=entries,
        materials=addslots,
        armory_view_deg=ship_view.angles(d["code"]),
        gpu_size=len(gpu),
        main_size=len(raw),
        original_sha256=hashlib.sha256(c + g).hexdigest(),
    )


if __name__ == "__main__":
    rigs = get("native_rigs.json")
    res = []
    for d in inputs():
        out = studio(d, rigs[d["unit"]])
        res.append(out)
        print(
            "UNIT",
            d["code"],
            d["doll"],
            out["main_size"],
            out["gpu_size"],
            len(out["draws"]),
            flush=True,
        )
    dump("mounts.json", res)
