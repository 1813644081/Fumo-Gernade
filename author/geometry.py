from localhd import *
import numpy as np

sys.path.insert(0, str(F))
import lod_mesh as meshopt, model_sampling as sampling

D = W / "compiled"
D.mkdir(exist_ok=True)


def raw(i, ball=False):
    return sampling.load_np(W / ("ball" if ball else "plush") / ("%02d.npz" % i))


objects = [0, 1, 2, 4, 5, 6, 19, 20]
charts = dict(
    face=(0, 0, 1232, 1232),
    hat=(0, 1232, 816, 816),
    right=(816, 1232, 416, 816),
    left=(1232, 1232, 416, 816),
    cream=(1232, 704, 816, 528),
    legs=(1232, 0, 816, 704),
    rear=(1648, 1232, 400, 816),
)
labels = list(charts)
ATLAS = 2048
CENTER = 6.08
SPAN = 7.88


def planar(v):
    return np.column_stack([v[:, 0], CENTER - v[:, 2]]) / SPAN + 0.5


targets = [
    [3200, 720, 720, 7200, 2380, 2380, 1640, 1640],
    [2050, 366, 366, 4380, 1170, 1170, 850, 850],
    [1140, 186, 186, 2440, 590, 590, 430, 430],
    [616, 96, 96, 1310, 300, 300, 228, 228],
    [348, 52, 52, 676, 150, 150, 120, 120],
    [1180, 190, 190, 2310, 590, 590, 440, 440],
    [570, 90, 90, 980, 298, 298, 220, 220],
    [272, 42, 42, 582, 136, 136, 96, 96],
    [164, 26, 26, 318, 68, 68, 60, 60],
]


def geomuv(i, v, n, t, f):
    chart_names = {1: "cream", 2: "cream", 4: "hat", 5: "right", 6: "left", 19: "legs", 20: "legs"}
    # Split projection boundaries only after the closed geometry has been reduced.
    if i == 0:
        front = v[f, 1].mean(1) < 0
        uv = planar(v)[f]
        chart = np.where(front, labels.index("face"), labels.index("rear"))
    else:
        chart = np.full(len(f), labels.index(chart_names[i]))
        uv = t[f].copy()
        uv[:, :, 1] = 1 - uv[:, :, 1]
        if i in [1, 2, 19, 20]:
            us = uv[:, :, 0]
            pole = (uv[:, :, 1] < 0.0002) | (uv[:, :, 1] > 0.9998)
            seam = np.ptp(us, axis=1) > 0.5
            us[seam] = (us[seam] + 0.5) % 1 + 0.5
            a = us.copy()
            a[pole] = 0
            un = np.sum(a, 1) / np.maximum(1, (~pole).sum(1))
            us[pole] = np.broadcast_to(un[:, None], us.shape)[pole]
            us[:] = np.clip(us, 0, 1.0)
            if i in (19, 20):
                sign = -1 if i == 19 else 1
                angle = np.deg2rad(16.35 if i == 19 else 15.6)
                axial = (v[:, 2] - 1.168) * np.cos(angle) - (
                    v[:, 0] - sign * 2.035
                ) * sign * np.sin(angle)
                uv[:, :, 1] = 1.0 - ((axial[f] + 1.20) / 3.72)
        elif i in [5, 6]:
            uv[:, :, 0] = (uv[:, :, 0] - 0.16) / 0.68
            uv[:, :, 1] = (uv[:, :, 1] - 0.028) / 0.95
    assert uv.min() > -0.03 and uv.max() < 1.03, (i, uv.min(), uv.max())
    uv = np.clip(uv, 0, 1)
    for key in np.unique(chart):
        what = labels[key]
        x, y, w, h = charts[what]
        border = 0 if what == "face" else 14
        rows = chart == key
        uv[rows] = (
            uv[rows] * np.array([w - 2 * border, h - 2 * border])
            + np.array([x + border, y + border])
        ) / ATLAS
    rec = np.zeros((f.size, 4), np.int64)
    rec[:, 0] = f.ravel()
    rec[:, 1:3] = np.rint(uv.reshape(-1, 2) * 1048576).astype(np.int64)
    rec[:, 3] = chart.repeat(3)
    pix, ix = np.unique(rec, axis=0, return_inverse=True)
    tri = meshopt.optimize(ix.reshape(-1, 3), len(pix))
    return dict(
        v=v[pix[:, 0]],
        n=n[pix[:, 0]],
        uv=(pix[:, 1:3] / 1048576).astype("f4"),
        chart=pix[:, 3].astype("u1"),
        f=tri,
        obj=np.full(len(pix), i, "u1"),
    )


def pack(parts):
    q = [a["f"] + int(n) for n, a in zip(np.cumsum([0] + [len(z["v"]) for z in parts]), parts)]
    return {
        key: np.concatenate([p[key] for p in parts]) for key in ("v", "n", "uv", "chart", "obj")
    } | {"f": np.concatenate(q)}


def ao(a):
    f = a["f"].astype(int)
    v = a["v"]
    n = a["n"]
    occ = sampling.ambient(v, n, f, side=1024, samples=176)
    count = np.maximum(np.bincount(f.ravel(), minlength=len(v)), 1)
    for _ in range(2):
        occ = (
            0.49 * occ
            + 0.51
            * np.bincount(f.ravel(), weights=occ[f].mean(1).repeat(3), minlength=len(v))
            / count
        )
    return occ.astype("f4")


def build():
    from shells import shell

    assets = {
        i: (sampling.load_np(W / "plush" / ("sheet%d.npz" % i)) if i in (4, 5, 6) else raw(i))
        for i in objects
    }
    info = dict(levels=[])
    base = load(REPORT / "plush_source.json")
    original = sum(r["nf"] for r in base["parts"])
    for l, goal in enumerate(targets):
        pts = []
        sub = []
        for i, budget in zip(objects, goal):
            z = assets[i]
            v, n, t, f = z["v"], z["n"], z["uv"], z["f"]
            if i in (4, 5, 6):
                bevel = l <= 1
                g = max(22, int(budget * (0.405 if l <= 1 else 0.431 if l < 4 else 0.422)))
                for trial in range(8):
                    simp, err = meshopt.reduce(v, n, f, g + trial * 27)
                    _, rev, m = np.unique(
                        np.sort(simp, axis=1), axis=0, return_inverse=True, return_counts=True
                    )
                    simp = simp[m[rev] == 1]
                    ids, tri = meshopt.remap(simp)
                    try:
                        vv, nn, tt, tri = shell(i, v[ids], n[ids], t[ids], tri, bevel)
                    except AssertionError:
                        continue
                    break
                else:
                    raise RuntimeError((l, i, g))
                y = geomuv(i, vv, nn, tt, tri)
            else:
                simp, err = meshopt.reduce(v, n, f, budget)
                ids, tri = meshopt.remap(simp)
                y = geomuv(i, v[ids], n[ids], t[ids], tri)
            pts.append(y)
            sub.append(
                dict(
                    id=i,
                    name=base["parts"][i]["name"],
                    source=len(f),
                    triangles=len(tri),
                    v=len(y["v"]),
                    error=round(err, 7),
                )
            )
        a = pack(pts)
        if l == 0:
            a["occ"] = ao(a)
            info.update(bbox=[a["v"].min(0).tolist(), a["v"].max(0).tolist()], original=original)
        ab, bc, cd = a["v"][a["f"]].transpose(1, 0, 2)
        cross = np.cross(bc - ab, cd - ab)
        area = np.linalg.norm(cross, axis=1)
        assert area.min() > 1e-10
        flipped = np.sum(cross * a["n"][a["f"]].mean(1), axis=1) < -1.0e-7
        nv = len(a["v"])
        nf = len(a["f"])
        print(
            l,
            nv,
            nf,
            "inverted against smooth normals",
            int(flipped.sum()),
            "area%",
            round(float(area[flipped].sum() / area.sum() * 100), 4),
        )
        assert (
            np.all(np.isfinite(a["v"])) and np.all((a["uv"] >= 0) & (a["uv"] <= 1)) and nv < 65536
        )
        np.savez(D / ("plush_%d.npz" % l), **a)
        info["levels"].append(
            dict(
                nv=nv, nf=nf, draws=[[-1, nf * 3]], surfaces=sub, tiny_inversions=int(flipped.sum())
            )
        )
    put(D / "plush.json", info)
    print(info["bbox"])


if __name__ == "__main__":
    build()
