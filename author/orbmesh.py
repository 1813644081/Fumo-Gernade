from ids import *
from geometry import D, raw, meshopt, sampling
import numpy as np, make_units as mu
from PIL import Image


def geodesic(source, freq=4):
    # Uniform samples on the authored sphere. Map each subdivided icosahedral
    # direction to a distinct original Blender vertex, then orient triangles outward.
    from scipy.spatial import ConvexHull, cKDTree
    import itertools as it

    phi = (1.0 + np.sqrt(5.0)) * 0.5
    v = np.array(
        [np.roll((0.0, a, b * phi), i) for a, b, i in it.product([-1, 1], [-1, 1], range(3))]
    )

    def unit(x):
        return x / np.linalg.norm(x, axis=1, keepdims=True)

    w = (
        np.array([[a, b, freq - a - b] for a in range(freq + 1) for b in range(freq + 1 - a)])
        / freq
    )
    points = np.unique(np.round((w @ v[ConvexHull(v).simplices]).reshape(-1, 3), 8), axis=0)
    dist, idx = cKDTree(unit(source)).query(unit(points))
    assert max(dist) < 0.05 and len(np.unique(idx)) == len(idx) == 10 * freq**2 + 2
    T = ConvexHull(source[idx]).simplices.copy()
    a, b, c = source[idx][T].transpose(1, 0, 2)
    inv = (np.cross(b - a, c - a) * a).sum(1) < 0
    T[inv] = T[inv, ::-1]
    assert len(T) == 20 * freq * freq
    return idx, T


def makeunit(p, k, shape):
    c, g, _ = parts(SOURCE_MESH, UNIT)
    r = mu.report(c, g)
    assert len(r["layouts"]) == len(r["meshes"]) == 1 and q(c, 8) == q(c, 32) == 0
    l = r["layouts"][0]
    m = r["meshes"][0]
    assert m["skin"] == -1 and m["id"] == "e7ba915b" and len(m["mats"]) == 1 and l["stride"] == 24
    assert np.allclose(mu.xform(c)[m["transform"]], np.eye(4), atol=1e-5)
    nv = len(p["v"])
    nf = len(p["f"])
    vb = mu.vertexbuf(l, p["v"], p["n"], p["uv"], p["f"], None)
    ib = np.asarray(p["f"], dtype="<u2").tobytes()
    gpu = bytearray()
    vo = mu.append(gpu, vb)
    io = mu.append(gpu, ib)
    so = mu.arr(c, 92)[0]
    me = mu.arr(c, 100)[0]
    rawc = bytearray(c[: u(c, 100)])
    mu.put(rawc, so + 352, nv)
    struct.pack_into("<II", rawc, so + 392, 3 * nf, 0)
    struct.pack_into("<4I", rawc, so + 416, vo, len(vb), io, len(ib))
    blocks = mu.mesh_record(c[me:], p["v"], [(ORBSLOT, 0, nv, 0, nf * 3, 0)])
    mu.put(blocks, 40, int(shape, 16))
    assert mu.append(rawc, mu.meshblock(c, [blocks])) == u(c, 100)
    mu.put(rawc, 112, mu.append(rawc, mu.binding_data({ORBSLOT: ORBMAT})))
    mu.put(rawc, 96, mu.append(rawc, c[u(c, 96) :]))
    assert len(rawc) == len(c)
    # Unify the name in the node map, stream map and mesh index as well as the draw header.
    oldid = struct.pack("<I", int(m["id"], 16))
    newid = struct.pack("<I", int(shape, 16))
    assert rawc.count(oldid) == 3
    rawc = rawc.replace(oldid, newid)
    assert rawc.count(newid) == 4
    rr = mu.report(rawc, gpu)
    assert rr["bindings"] == {ORBSLOT: ORBMAT} and rr["meshes"][0]["id"] == shape
    assert pack(SOURCE_MESH) not in rawc
    stage(k, UNIT, rawc, gpu)
    print("mesh", k, "geometry", shape, "material", ORBMAT, len(rawc), len(gpu))


def sphere(src, pearl, palette, lightmap, name, frequency, profile):
    # The silhouette is independent of particle rotation. A forward-facing pearl is
    # framed by inverse hulls that cannot shine additively through one another.
    size0 = np.median(np.linalg.norm(src["v"], axis=1))
    sn = np.linalg.norm(pearl["v"], axis=1) / np.linalg.norm(src["v"], axis=1)
    assert np.allclose(sn, 0.61, atol=0.0001)
    ii, tri = geodesic(src["v"], frequency)
    tri = meshopt.optimize(tri, len(ii)).astype("i4")
    vs = src["v"][ii] / size0
    ns = src["n"][ii]
    assert np.max(abs(np.linalg.norm(vs, axis=1) - 1.0)) < 0.003
    values = []
    normals = []
    uv = []
    faces = []
    for i, (radius, idx, base, glow) in enumerate(profile):
        if i:
            values.append(vs * (0.5 * radius))
        else:
            # Keep the original pearl mesh. Reduce its apparent diameter so the rim survives downscaling.
            values.append(pearl["v"][ii] * (0.5 * radius / (size0 * float(np.median(sn)))))
        normals.append(ns if not i else -ns)
        uv.append(np.column_stack([0.5 + vs[:, 0] * 0.24, (idx + 0.5 + vs[:, 2] * 0.09) / 8]))
        faces.append((tri if not i else tri[:, ::-1]) + i * len(ii))
        palette[idx * 16 : (idx + 1) * 16, :, :3] = base
        lightmap[idx * 16 : (idx + 1) * 16, :, :3] = glow
    p = dict(
        v=np.concatenate(values).astype("f4"),
        n=np.concatenate(normals).astype("f4"),
        uv=np.concatenate(uv).astype("f4"),
        f=np.concatenate(faces).astype("i4"),
    )
    np.savez(D / (name + ".npz"), **p)
    record = dict(
        source="ball_source.json",
        source_ratio=float(np.median(sn)),
        core_radius=profile[0][0],
        unit_diameter=1.0,
        layers=profile,
        vertices=len(p["v"]),
        triangles=len(p["f"]),
        faces_per_layer=len(tri),
        geodesic_frequency=frequency,
        indices_in_source=ii.tolist(),
    )
    put(REPORT / (name + "_geometry.json"), record)
    print(name, record["vertices"], record["triangles"], "core/whole", record["core_radius"])
    return p


def run():
    outer = raw(0, True)
    pearl = raw(1, True)
    assert np.array_equal(outer["f"], pearl["f"])
    albedo = np.zeros((128, 128, 4), "u1")
    glow = np.full_like(albedo, 255)
    # Dedicated bands in a single atlas. The exterior stays red even when the core is clipped to white.
    # Each band is 16 rows. Two pixels of total UV excursion leave a guard at every shipped mip level.
    major = [
        (0.50, 0, (234, 226, 222), (173, 160, 157)),
        (0.635, 1, (115, 4, 19), (21, 0, 1)),
        (0.91, 2, (248, 15, 27), (115, 1, 2)),
        (1.0, 3, (140, 5, 22), (34, 0, 2)),
    ]
    minor = [
        (0.445, 4, (234, 216, 208), (144, 115, 110)),
        (0.845, 5, (245, 13, 27), (91, 1, 2)),
        (1.0, 6, (132, 5, 23), (29, 0, 1)),
    ]
    for k, freq, prof in [(ORB, 4, major), (ORBAUX, 3, minor)]:
        name, shape = SPHERES[k]
        p = sphere(outer, pearl, albedo, glow, name, freq, prof)
        makeunit(p, k, shape)
    albedo[-16:] = albedo[-32:-16]
    glow[-16:] = glow[-32:-16]
    # Rough shells avoid a broad, white specular spot on the red ring.
    nar = np.full((32, 32, 4), [128, 128, 255, 220], dtype="u1")
    np.savez(D / "orb_tex.npz", surface=albedo, light=glow, nar=nar)


if __name__ == "__main__":
    run()
