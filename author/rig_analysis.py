from probe_rig import *
from dolls import *


def affine(x, p):
    return p @ x[:3, :3].T + x[:3, 3]


def bind_matrix(c, sk, node):
    a = arr(c, 88)[sk]
    n, io, no, ro = struct.unpack_from("<4I", c, a)
    nodes = struct.unpack_from(f"<{n}I", c, a + no)
    j = nodes.index(node)
    count, off = u(c, a + ro + 8), u(c, a + ro + 4)
    palette = struct.unpack_from(f"<{count}I", c, a + ro + off)
    x = xform(c)[node].astype(float)
    inv = (
        np.frombuffer(c, dtype="<f4", count=16, offset=a + io + 64 * j)
        .reshape(4, 4)
        .T.astype(float)
    )
    return x @ inv, palette.index(j)


def mb(c, m, node):
    return (
        bind_matrix(c, m["skin"], node)
        if m["skin"] >= 0
        else (xform(c)[m["transform"]].astype(float), None)
    )


def tags(m):
    mat = m["mats"][0]
    if mat == "63f5aacd":
        return "shadow"
    if mat == "e9871763":
        return "collision"
    if mat[:4] in ("7df4", "6c3f"):
        return "extra"
    return "visible"


def get_mesh(c, g, v, m):
    l = v["layouts"][m["stream"]]
    start, size, idx, isize = l["buffers"]
    s = m["sections"][0]
    ps = np.ndarray(
        (s[2], 3), dtype="f4", buffer=g, offset=start + s[1] * l["stride"], strides=(l["stride"], 4)
    )
    return ps


def inputs():
    return [
        *DOLLS.values(),
        *[
            dict(DOLLS["G-11"], code="child-" + k[:4], node=None, unit=k)
            for k in ("c0b4502e67c7c867", "bde576c0a4ded35a")
        ],
    ]


if __name__ == "__main__":
    rigs = get("native_rigs.json")
    for d in inputs():
        c, g, s = native(d["unit"])
        r = rigs[d["unit"]]
        node = d["node"]
        seen = set()
        cam = []
        for m in r["meshes"]:
            t = tags(m)
            if t not in ["shadow", "visible"]:
                continue
            x, p = mb(c, m, node)
            xf = xform(c)[m["transform"]]
            seen.add(
                (
                    t,
                    tuple(np.round(1000 * x[:3, 3]).astype(int).tolist()),
                    round(float(np.linalg.det(x[:3, :3])), 4),
                )
            )
            if t == "visible":
                vp = get_mesh(c, g, r, m)
                vd = affine(x, vp)
                cam.append(
                    [
                        m["index"],
                        sum(s[4] for s in m["sections"]) // 3,
                        *np.round(np.array([vd.min(0), vd.max(0)]) * 1000).astype(int).tolist(),
                    ]
                )
        hi = max(cam, key=lambda x: x[1])
        print(
            d["code"],
            [e[1] for e in cam],
            hi[2:],
            ["".join(map(str, (s[0][0], s[1], s[2]))) for s in seen],
            flush=True,
        )
