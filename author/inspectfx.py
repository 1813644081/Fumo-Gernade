from localhd import *

dct = {
    int(v, 16): k
    for k, v in (
        l.split()[:2] for l in get(SDK / "hashlists/shadervariables.txt").splitlines() if l.strip()
    )
}
h = {}
sp = "172e1e5393dc59ff"
jet = "78438a33be484a98"
jet_lod = "56d464fccff58ec4"
up = "59888d414c6459d5"
puff = "cc86bf4747269057"
expl = "d8d1dd3df4c206e9"


def sg(v):
    return dct.get(v, "%08x" % v)


def fname(k):
    return (h.get(k, k) or "(off)").replace("content/effects/", "")


def variables(b):
    nt = u(b, 64)
    nv = u(b, 104)
    base = 136 + 12 * nt
    start = base + 20 * nv
    vs = {}
    for i in range(nv):
        vc, el, k, off, sz = struct.unpack_from("<5I", b, base + i * 20)
        arr = struct.unpack_from("<%df" % (vc + 1), b, start + off)
        vs[sg(k)] = dict(id=k, klass=vc, pos=start + off, values=[round(v, 6) for v in arr])
    return vs


def textures(b):
    nt = u(b, 64)
    return {sg(u(b, 136 + 4 * i)): hx(q(b, 136 + 4 * nt + 8 * i)) for i in range(nt)}


def info(k):
    b = read(k, MAT)
    print(fname(k), fname(hx(q(b, 24))), {t: fname(uid) for t, uid in textures(b).items()})
    print(
        " ".join(k + "=" + ",".join("%g" % v for v in m["values"]) for k, m in variables(b).items())
    )


def systems(b):
    assert u(b) == 115
    n = u(b, 24)
    p = 80 + u(b, 20) * 16
    res = []
    for i in range(n):
        size = u(b, p + 256)
        assert size >= 264 and p + size <= len(b), (i, n, size, p, len(b))
        res.append(b[p : p + size])
        p += size
    assert p == len(b), (p, len(b))
    return res


def s(k, i):
    return systems(read(k))[i]


def atom(b, i):
    z = u(b, i)
    f = ff(b, i)
    return (
        "."
        if z == 0
        else dct[z]
        if z in dct
        else "%d" % z
        if z < 200000
        else "%g" % f
        if abs(f) > 0.000001 and abs(f) < 1e6
        else ("-0" if z == 0x80000000 else "%08x" % z)
    )


def brief(b, p=0, end=None, n=8, skip=True):
    for i in range(p, end or len(b), 4 * n):
        ii = list(range(i, min(i + 4 * n, end or len(b)), 4))
        if not skip or any(u(b, j) for j in ii):
            print("%4d" % i, " ".join("%8s" % atom(b, j) for j in ii))


def matid(sys):
    if u(sys, 80) == 0xFFFFFFFF:
        return None
    start = u(sys, 252)
    pos = start + (20 if start < len(sys) and u(sys, start) == 2 else 12)
    return hx(q(sys, pos)) if pos + 8 <= len(sys) else "unknown"
