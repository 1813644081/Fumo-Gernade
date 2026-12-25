"""Decode only the final archive. No SDK state, source blend scene or authoring mesh is needed."""

from pathlib import Path
import numpy as np, struct, sys, json, zipfile
from identity import *
from probe_rig import u, q, arr, hx, binds, report, parse_patch, UNIT, MAT, TEX, PKG, get, ref

PATCH = BUNDLE + ".patch_0"
SUFFIX = ("", ".gpu_resources", ".stream")


def blobs(path=None):
    if path is None:
        path = ROOT / "build" / "Addon"
    path = Path(path)
    if path.is_dir():
        return [(path / (PATCH + x)).read_bytes() for x in SUFFIX]
    with zipfile.ZipFile(path) as z:
        return [z.read("Addon/" + PATCH + x) for x in SUFFIX]


def read_content(bundle):
    return {(hx(n), hx(t)): payload for (n, t), payload in parse_patch(*bundle).items()}


def transform(c, node):
    a = u(c, 52)
    count = u(c, a)
    assert 0 <= node < count
    mat = struct.unpack_from("<16f", c, a + 16 + 64 * (count + node))
    return np.array(mat, float).reshape(4, 4).T


def node_hash(c, node):
    a = u(c, 52)
    return u(c, a + 16 + 132 * u(c, a) + 4 * node)


def driven(c, skin, group, local):
    off = arr(c, 88)[skin]
    n, mi, ji, pi = struct.unpack_from("<4I", c, off)
    assert group < u(c, off + pi)
    localmap, nloc = struct.unpack_from("<2I", c, off + pi + 4 + 8 * group)
    assert 0 <= local < nloc
    real_index = u(c, off + pi + localmap + 4 * local)
    assert 0 <= real_index < n
    node = u(c, off + ji + 4 * real_index)
    inv = np.array(struct.unpack_from("<16f", c, off + mi + 64 * real_index)).reshape(4, 4).T
    return node, transform(c, node) @ inv


def normalized(a):
    return a / np.maximum(1.0e-20, np.linalg.norm(a, axis=1)[:, None])


def apply(x, v):
    return v @ x[:3, :3].T + x[:3, 3]


def read_normal(word):
    a = (word & 1023).astype("f8") / 511.5 - 1.0
    b = (word >> 10 & 1023).astype("f8") / 511.5 - 1.0
    c = 1.0 - abs(a) - abs(b)
    return normalized(
        np.stack(
            (
                np.where(c < 0, (1.0 - abs(b)) * np.sign(a), a),
                np.where(c < 0, (1.0 - abs(a)) * np.sign(b), b),
                c,
            ),
            axis=-1,
        )
    )


def geometry(c, g, r, mesh):
    l = r["layouts"][mesh["stream"]]
    sections = mesh["sections"]
    vbo, vs, ibo, bs = l["buffers"]
    stride = l["stride"]
    vo, nv = sections[0][1:3]
    assert nv > 0 and 0 <= (nv + vo) * stride <= vs
    bb = vbo + vo * stride
    raw = g[bb : bb + nv * stride]
    assert len(raw) == nv * stride
    curs = 0

    def vector(fmt, dim):
        nonlocal curs
        sz = np.dtype(fmt).itemsize
        values = np.ndarray((nv, dim), fmt, buffer=raw, offset=curs, strides=(stride, sz))
        curs += sz * dim
        return values

    indices = []
    materials = []
    uvs = []
    weights = None
    blend = None
    for kind, fmt, num, _ in l["components"]:
        if (kind, fmt) == (5, 4):
            color = vector("u1", 4)
        elif (kind, fmt) == (0, 2):
            local = vector("<f4", 3)
        elif (kind, fmt) == (1, 30):
            normal_words = vector("<u4", 1)[:, 0]
            no = read_normal(normal_words)
        elif (kind, fmt) == (4, 33):
            uvs.append(vector("<f2", 2).astype(np.float32))
        elif (kind, fmt) == (7, 0):
            weights = vector("<f4", 1)
        elif (kind, fmt) == (7, 33):
            weights = vector("<f2", 2)
        elif (kind, fmt) == (7, 29):
            a = vector("<u4", 1)[:, 0]
            weights = np.stack((a & 1023, (a >> 10) & 1023, (a >> 20) & 1023), axis=1) / 1023.0
        elif (kind, fmt) == (6, 28):
            blend = vector("u1", 4)
        else:
            raise AssertionError((kind, fmt))
    assert curs == stride
    node = None
    if mesh["skin"] >= 0:
        assert blend is not None and weights is not None
        assert np.all(weights[:, 0] == 1) and (weights[:, 1:] == 0).all()
        assert (blend[:, 0] == blend[0, 0]).all()
        node, world = driven(c, mesh["skin"], sections[0][5], int(blend[0, 0]))
    else:
        assert blend is None
        world = transform(c, mesh["transform"])
    isz = 2 if l["index_format"] == 0 else 4
    for si, svo, n, io, ni, group in sections:
        assert 0 < ni and ni % 3 == 0 and svo == vo and n == nv and (io + ni) * isz <= bs
        if node is not None:
            assert driven(c, mesh["skin"], group, int(blend[0, 0]))[0] == node
        ix = np.frombuffer(g, dtype="<u%d" % isz, count=ni, offset=ibo + io * isz).reshape(-1, 3)
        assert ix.max() < nv
        indices.append(ix)
        materials.append(np.full(len(ix), si, "i2"))
    f = np.vstack(indices)
    group = np.concatenate(materials)
    matids = [r["bindings"][k] for k in mesh["mats"]]
    assert (
        np.isfinite(local).all()
        and np.isfinite(no).all()
        and all(np.isfinite(x).all() for x in uvs)
    )
    return dict(
        v=apply(world, local),
        n=normalized(no @ np.linalg.inv(world[:3, :3])),
        local=local,
        normal_words=normal_words,
        uv=uvs[0],
        world=world,
        bone=node,
        bone_index=None if node is None else int(blend[0, 0]),
        f=f,
        matids=matids,
        group=group,
        vb=raw,
        indices=indices,
    )


def surface(c):
    nt = u(c, 64)
    nv = u(c, 104)
    a = 136 + 12 * nt
    start = a + nv * 20
    tex = {u(c, 136 + i * 4): hx(q(c, 136 + 4 * nt + i * 8)) for i in range(nt)}
    values = {}
    for i in range(nv):
        klass, num, name, offset, spacing = struct.unpack_from("<5I", c, a + 20 * i)
        values[name] = np.array(
            struct.unpack_from("<%df" % (klass + 1), c, start + offset), np.float32
        )
    return hx(q(c, 24)), tex, values


def texture(data):
    c, g, s = data
    assert len(c) == 340 and c[192:196] == b"DDS " and c[276:280] == b"DX10"
    width, height = u(c, 208), u(c, 204)
    assert width == height and u(c, 320) == 28 and u(c, 220) == 3
    assert len(g) == 4 * (width * height + width * height // 4 + width * height // 16) and not s
    return np.frombuffer(g, "u1", count=4 * width * height).reshape(height, width, 4)


def bilerp(pixels, uv):
    h, w = pixels.shape[:2]
    p = uv * np.array([w, h], np.float32) - 0.5
    i = np.floor(p).astype("i4")
    j = i + 1
    t = p - i
    a = i[:, 0] % w
    b = i[:, 1] % h
    c = j[:, 0] % w
    d = j[:, 1] % h
    u, v = t[:, 0, None], t[:, 1, None]
    return (
        (pixels[b, a] * (1 - u) + pixels[b, c] * u) * (1 - v)
        + (pixels[d, a] * (1 - u) + pixels[d, c] * u) * v
    ) / 255.0


def main_mesh(entries, d, lod=0):
    c, g, s = entries[d["unit"], UNIT]
    r = report(c, g)
    visible = []
    for m in r["meshes"]:
        k = r["bindings"][m["mats"][0]]
        if (k, MAT) in entries:
            visible.append(m)
    visible.sort(key=lambda m: -sum(q[4] for q in m["sections"]))
    return geometry(c, g, r, visible[lod])
