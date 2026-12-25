from native_scan import *
import numpy as np


def u(b, a):
    return struct.unpack_from("<I", b, a)[0]


def q(b, a):
    return struct.unpack_from("<Q", b, a)[0]


def arr(c, h):
    a = u(c, h)
    if not a:
        return []
    n = u(c, a)
    return [a + u(c, a + 4 + i * 4) for i in range(n)]


def xform(c):
    off = u(c, 52)
    n = u(c, off)
    return (
        np.frombuffer(c, dtype="<f4", count=16 * n, offset=off + 16 + n * 64)
        .reshape(n, 4, 4)
        .transpose(0, 2, 1)
    )


def binds(c):
    a = u(c, 112)
    n = u(c, a)
    return {f"{u(c, a + 4 + 4 * i):08x}": hx(q(c, a + 4 + 4 * n + 8 * i)) for i in range(n)}


def report(c, g):
    out = dict(
        version=u(c, 44),
        bonesref=hx(q(c, 8)),
        header=list(struct.unpack_from("<20I", c, 48)),
        bindings=binds(c),
        transforms=xform(c).round(6).tolist(),
        layouts=[],
        bones=[],
        meshes=[],
    )
    for a in arr(c, 88):
        n, m, r, f = struct.unpack_from("<4I", c, a)
        nodes = struct.unpack_from(f"<{n}I", c, a + r)
        inv = (
            np.frombuffer(c, dtype="<f4", offset=a + m, count=16 * n)
            .reshape(n, 4, 4)
            .transpose(0, 2, 1)
        )
        remaps = [
            struct.unpack_from(f"<{u(c, a + f + 8 + 8 * j)}I", c, a + f + u(c, a + f + 4 + 8 * j))
            for j in range(u(c, a + f))
        ]
        out["bones"].append(dict(nodes=nodes, remap=remaps, inv=inv.round(6).tolist()))
    for a in arr(c, 92):
        comps = [struct.unpack_from("<IIIQ", c, a + 8 + 20 * j) for j in range(q(c, a + 328))]
        layout = dict(
            id=hx(q(c, a)),
            components=comps,
            verts=u(c, a + 352),
            stride=u(c, a + 356),
            indices=u(c, a + 392),
            index_format=u(c, a + 396),
            buffers=struct.unpack_from("<IIII", c, a + 416),
        )
        if len(g):
            start = layout["buffers"][0]
            layout["first_vertex"] = g[start : start + layout["stride"]].hex()
        out["layouts"].append(layout)
    for i, a in enumerate(arr(c, 100)):
        mid, bi, xi, flags, lod, stream = struct.unpack_from("<IIIIiI", c, a + 40)
        nmat = u(c, a + 104)
        ms = [f"{u(c, a + u(c, a + 108) + 4 * j):08x}" for j in range(nmat)]
        sec = [
            struct.unpack_from("<6I", c, a + u(c, a + 124) + 24 * j) for j in range(u(c, a + 120))
        ]
        bounds = np.frombuffer(c, dtype="<f4", count=7, offset=a + 8).round(6).tolist()
        out["meshes"].append(
            dict(
                index=i,
                id=f"{mid:08x}",
                flags=flags,
                bounds=bi,
                transform=xi,
                box=bounds,
                skin=lod,
                stream=stream,
                mats=ms,
                sections=sec,
                head=c[a : a + 8].hex(),
                extra=c[a + 64 : a + 104].hex(),
            )
        )
    return out
