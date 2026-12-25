"""Rigid Fumo reduction. Original sample positions/normals stay immutable through all LODs.
Every emitted vertex carries the corresponding evaluated .blend vertex index.
No surface fitting to a weapon, smoothing, per-axis scaling, welding between parts or skin deformation.
"""

import os
import json, sys, ctypes as C, numpy as np, time, re
from dolls import *

RAW = ROOT / "raw"
LOD = ROOT / "lod"
LOD.mkdir(exist_ok=True)
lib = C.CDLL(os.environ["MESHOPT_DLL"])
zp = C.c_size_t
ptr = C.c_void_p
simplify = lib.meshopt_simplifyWithAttributes
simplify.argtypes = [ptr, ptr, zp, ptr, zp, zp, ptr, zp, ptr, zp, ptr, zp, C.c_float, C.c_uint, ptr]
simplify.restype = zp
optim = lib.meshopt_optimizeVertexCache
optim.argtypes = [ptr, ptr, zp, zp]
optim.restype = None


def reduce(v, n, faces, goal, lock=None):
    if len(faces) <= goal:
        return faces, 0.0
    f = np.ascontiguousarray(faces, dtype="<u4")
    v = np.ascontiguousarray(v, np.float32)
    n = np.ascontiguousarray(n, np.float32)
    dest = np.empty_like(f)
    err = C.c_float(0.0)
    # A low normal weight retains accent creases without preserving hidden tessellation.
    w = np.full(3, 0.028, np.float32)
    cnt = simplify(
        dest.ctypes.data,
        f.ctypes.data,
        f.size,
        v.ctypes.data,
        len(v),
        12,
        n.ctypes.data,
        12,
        w.ctypes.data,
        3,
        None if lock is None else lock.ctypes.data,
        goal * 3,
        3.0,
        16,
        C.byref(err),
    )
    assert 0 <= cnt <= f.size and cnt % 3 == 0
    return dest[: cnt // 3], float(err.value)


def remap(f):
    ids, ix = np.unique(f, return_inverse=True)
    return ids.astype("i4"), np.ascontiguousarray(ix.reshape(-1, 3), "u4")


def optimize(f, nv):
    f = np.ascontiguousarray(f, "u4")
    dest = np.empty_like(f)
    optim(dest.ctypes.data, f.ctypes.data, f.size, nv)
    return dest


def fur_strands(p, l):
    # Keep whole original profiles, including the very fine tapered ends.
    # No shell, convex hull or rescaling. Re-use original ring vertices verbatim.
    assert len(p["ids"]) == 67392 and len(p["f"]) == 108864
    count = [1296, 432, 168, 70, 28, 96, 32, 14, 6][l]
    rings = [0, 3, 6, 8, 10] if l == 0 else ([0, 4, 7, 10] if l < 3 else [0, 6, 10])
    j = np.arange(count) * 977 % 1296
    stride = 4 * len(rings)
    ii = (
        10368
        + j[:, None, None] * 44
        + np.array(rings)[None, :, None] * 4
        + np.arange(4)[None, None, :]
    )
    index = np.arange(count * stride).reshape(count, -1, 4)
    a = index[:, :-1, :].ravel()
    b = a + 4
    c = np.roll(index[:, 1:, :], 1, axis=2).ravel()
    d = c - 4
    faces = np.stack((a, b, c, a, c, d), axis=1).reshape(-1, 3).astype("u4")
    return p["ids"][ii.ravel()], faces


def eye_curves(p):
    # Resample the 57 embroidered threads along their length, without letting short edge
    # collapses delete entire stitches or move them under the convex eye patch.
    assert len(p["ids"]) == 6156 and len(p["f"]) == 10716
    steps = [0, 1, 3, 5, 6, 8, 10, 12, 14, 15]
    rings = np.arange(684, 6156).reshape(57, 16, 6)[:, steps, :]
    v = np.arange(rings.size).reshape(rings.shape)
    a = v[:, :-1, :].ravel()
    b = a + 6
    c = np.roll(v[:, 1:, :], 1, axis=2).ravel()
    d = c - 6
    f = np.stack((a, b, c, a, c, d), axis=1).reshape(-1, 3).astype("u4")
    return p["ids"][rings.ravel()], f


def redistribute(weights, minima, maxima, cap):
    weights, minima, maxima = map(lambda x: np.asarray(x, dtype="f8"), (weights, minima, maxima))
    budget = np.minimum(minima, maxima)
    if sum(budget) > cap:
        budget = budget * cap / sum(budget)
    for _ in range(len(weights) + 1):
        room = cap - sum(budget)
        if room < 1:
            break
        w = weights * (budget < maxima - 0.1)
        if not w.sum() > 0:
            break
        budget = np.minimum(maxima, budget + w * (room / w.sum()))
    return np.round(budget).astype(int)


def make_parts(data, v, n, f, mat):
    out = []
    vis = json.loads((ROOT / "quality" / (data["key"] + ".parts")).read_text("utf8"))
    for i, o in enumerate(data["objects"]):
        fs = slice(o["f0"], o["f0"] + o["nf"])
        ms = mat[fs]
        ff = f[fs]
        assert o["nv"] and o["nf"]
        plaid = len(o["materials"]) == 8 and all(
            "格子布" in data["materials"][k]["name"] for k in o["materials"]
        )
        if o["gradient"] or plaid:
            ms = np.full_like(ms, o["materials"][0])
        # Keep matched vertices along material borders so adjoining parts cannot split.
        border = np.zeros(o["nv"], np.uint8)
        if len(np.unique(ms)) > 1:
            for k in np.unique(ms):
                idx = np.unique(ff[ms == k]) - o["v0"]
                border[idx] += 1
            border = (border > 1).astype("u1")
        for m in np.unique(ms):
            if len(np.unique(ms)) == 1:
                ids = np.arange(o["v0"], o["v0"] + o["nv"], dtype="i4")
                tris = np.ascontiguousarray(ff - o["v0"], dtype="u4")
            else:
                ids, tris = remap(ff[ms == m])
            bbox = np.ptp(v[ids], axis=0)
            diam = float(np.linalg.norm(bbox))
            name = o["name"]
            curve = o["kind"] == "CURVE"
            eye = bool(
                re.search(
                    "眼|瞳|睫|眉|高光|嘴|口型|笑|嘴角|猫口|表情|唇|绣口|口  ·  绣|抿|瞪", name
                )
            )
            stitch = "竖向绣线" in name
            face = name.startswith("脸  ·  填充体")
            if curve and i < 20:
                eye = True
            if curve and name.startswith("嘴"):
                eye = True
            w = (diam**0.92) * (len(tris) ** 0.30)
            if eye:
                w *= 1.55
            if face:
                w *= 1.40
            if curve and not eye:
                w *= 0.70
            if o["gradient"]:
                w *= 1.18
            if plaid:
                w *= 1.75
            # A six-view coverage survey allocates more detail to revealed folds and fine edge bands,
            # less to enclosed filling. Split material boundaries remain untouched.
            stats = vis[i]
            assert stats["name"] == name
            coverage = stats["visible"]
            w *= np.interp(
                coverage,
                [0, 50, 400, 1800, 5000, 20000, 100000],
                [0.14, 0.25, 0.50, 0.80, 1.0, 1.12, 1.18],
            )
            if curve and not eye:
                w *= 1.22 + (1.0 - min(1, stats["match"] / max(1, coverage))) * 1.45
            if not curve and re.search(
                "荷叶边|褶边|立体褶|压褶|绣花|花边|三角刺|绣纹|领花|锯齿|贴边|裙角", name
            ):
                w *= 1.44
            if "白色贴边" in name:
                w *= 2.65
            if "红结" in name and "折扇形" in name:
                w *= 2.3
            if "头饰" in name or "发箍" in name or "白滚边" in name:
                w *= 1.35
            out.append(
                dict(
                    obj=i,
                    mat=int(m),
                    ids=ids,
                    f=tris,
                    lock=border[ids - o["v0"]],
                    w=w,
                    eye=eye,
                    stitch=stitch,
                    curve=curve,
                    face=face,
                    diam=diam,
                    name=name,
                )
            )
    return out


def allot(p, l):
    if "白色长绒" in p["name"]:
        return 0.01, 4, len(p["f"])
    if l > 0 and p["stitch"]:
        return None
    if p["stitch"]:
        return 0.01, 4, len(p["f"])
    if l >= 5 and (p["curve"] or p["eye"] or p["diam"] < 0.15):
        return None
    if l >= 3 and p["curve"] and not p["eye"] and p["diam"] < (0.60 if l == 3 else 99):
        return None
    if l >= 4 and not p["eye"] and p["diam"] < 0.18:
        return None
    mini = [60, 36, 20, 12, 8, 10, 6, 4, 4][l]
    w = p["w"]
    if p["eye"]:
        mini = [200, 128, 64, 44, 30, 0, 0, 0, 0][l]
        w *= 1.4
    if p["face"]:
        mini = [5650, 2100, 1100, 480, 220, 160, 96, 50, 25][l]
    if (
        "刘海" in p["name"]
        and not p["name"].startswith("脸侧")
        and (p["diam"] >= 2.0 or "后发" in p["name"])
    ):
        mini = [6700, 2850, 1850, 1350, 1020, 360, 185, 120, 55][l]
        if l >= 2:
            w *= 1.40
    if p["name"].startswith("脸侧") and l < 5:
        w *= 1.42
    if not p["curve"] and l in (2, 3, 4):
        if re.search(
            "抽褶帽冠|立体褶裥|波浪荷叶|发箍  ·  白底|白色围裙|软布帽身|折扇形下摆|南瓜裙  ·  蓬松|荷叶边裙|帽檐  ·  宽",
            p["name"],
        ):
            mini = max(mini, [0, 0, 650, 390, 215][l])
            w *= 1.55
    if p["name"].startswith("眼睛") and not p["curve"] and l == 0:
        mini = 1200
    if p["curve"] and not p["eye"]:
        w *= 1 if l < 2 else 0.4
    return w, mini, len(p["f"])


def build(d):
    t0 = time.monotonic()
    key = d["key"]
    data = json.loads((RAW / (key + ".json")).read_text("utf8"))
    a = np.load(RAW / (key + ".npz"))
    v, n, f, mat = (a[x] for x in ("v", "n", "f", "mat"))
    color = a["color"] if "color" in a.files else None
    parts = make_parts(data, v, n, f, mat)
    print("START", key, d["doll"], len(parts), len(f), flush=True)
    stats = []
    for l, limit in enumerate([101500, 38500, 18600, 9300, 5250, 6200, 2700, 1250, 600]):
        items = [(p, allot(p, l)) for p in parts if allot(p, l)]
        goals = redistribute(*zip(*(k for p, k in items)), limit)
        idsall = []
        ids_mat = []
        ids_obj = []
        faces = []
        base = 0
        rows = []
        dropped = []
        for (p, _), t in zip(items, goals):
            idx = p["ids"]
            ff = p["f"]
            fur = "白色长绒" in p["name"]
            if fur:
                idx, ix = fur_strands(p, l)
                err = 0.0
            elif p["stitch"]:
                idx, ix = eye_curves(p)
                err = 0.0
            else:
                ix, err = reduce(
                    v[idx], n[idx], ff, max(4, int(t)), p["lock"] if p["lock"].any() else None
                )
            if len(ix) == 0:
                if l >= 3 and not p["eye"]:
                    dropped.append(p["obj"])
                    continue
                ix, err = reduce(v[idx], n[idx], ff, max(16, int(t) * 2))
                if len(ix) == 0:
                    ix, err = ff, 0
            used, fi = remap(ix)
            vi = idx[used]
            faces.append(fi + base)
            idsall.append(vi)
            ids_mat.append(np.full(len(vi), p["mat"], "u1"))
            ids_obj.append(np.full(len(vi), p["obj"], "u2"))
            rows.append((p["obj"], p["mat"], len(vi), len(fi), round(err, 6)))
            base += len(vi)
            if l == 0 and not fur and not p["stitch"]:
                p["ids"] = vi
                p["f"] = fi
                p["lock"] = p["lock"][used]
        fnew = optimize(np.concatenate(faces), base)
        ids = np.concatenate(idsall)
        assert len(ids) == base and fnew.max() < base and np.isfinite(v[ids]).all()
        nn = n[ids].copy()
        bad = np.linalg.norm(nn, axis=1) < 0.5
        if bad.any():
            # only for degenerate hidden points
            nn[bad] = [0, 0, 1]
        result = dict(
            v=v[ids],
            n=nn,
            src=ids,
            mat=np.concatenate(ids_mat),
            obj=np.concatenate(ids_obj),
            f=fnew,
        )
        if color is not None:
            result["color"] = color[ids]
        np.savez(LOD / (key + "_" + str(l)), **result)
        stats.append(
            dict(
                lod=l,
                nv=base,
                nf=len(fnew),
                objects=len(set(result["obj"])),
                zero_normals=int(bad.sum()),
                bbox=[v[ids].min(0).tolist(), v[ids].max(0).tolist()],
                segments=rows,
                dropped=dropped,
            )
        )
        if l == 0:
            assert len(set(result["obj"])) == len(data["objects"])
            assert base < (120000 if key == "18" else 65535), (key, base)
    (LOD / (key + ".json")).write_text(json.dumps(stats, ensure_ascii=False), "utf8")
    print(
        "LOD",
        key,
        [str(s["nf"]) + "/" + str(s["nv"]) for s in stats],
        round(time.monotonic() - t0, 1),
        flush=True,
    )


if __name__ == "__main__":
    for d in choose(sys.argv[1:]):
        build(d)
