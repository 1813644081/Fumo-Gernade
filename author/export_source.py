"""Blender back-end. Original files are read-only. Evaluate curves, subdivision, hooks and bevels."""

from pathlib import Path
import bpy, sys, numpy as np, json, hashlib, time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dolls import *

RAW = ROOT / "raw"
RAW.mkdir(exist_ok=True)
materials = json.loads((ROOT / "blend_components.json").read_text("utf8"))


def column(seq, attr, components=1, dt="f4"):
    out = np.empty(len(seq) * components, dtype=dt)
    seq.foreach_get(attr, out)
    return out.reshape(-1, components) if components > 1 else out


def extract(d):
    start = time.monotonic()
    p = ROOT / "source" / (d["doll"] + ".blend")
    bpy.ops.wm.open_mainfile(filepath=str(p), load_ui=False, use_scripts=False)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    objects = []
    palette = {}
    props = {m["name"]: m for m in materials[d["doll"]]["mats"]}
    allv = []
    alln = []
    allf = []
    allmi = []
    allcol = []
    nv = 0
    nf = 0
    for obj in bpy.context.scene.objects:
        if obj.type not in ("MESH", "CURVE") or not obj.visible_get() or obj.hide_render:
            continue
        eo = obj.evaluated_get(graph)
        m = eo.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
        try:
            assert m is not None and len(m.vertices) > 0 and len(m.polygons) > 0, obj.name
            m.calc_loop_triangles()
            basis = np.array(eo.matrix_world, dtype=np.float64)
            v0 = column(m.vertices, "co", 3)
            v = (v0 @ basis[:3, :3].T + basis[:3, 3]).astype("<f4")
            normal = column(m.vertices, "normal", 3) @ np.linalg.inv(basis[:3, :3])
            normal = (normal / np.maximum(1e-18, np.linalg.norm(normal, axis=1)[:, None])).astype(
                "f4"
            )
            f = column(m.loop_triangles, "vertices", 3, "i4")
            if np.linalg.det(basis[:3, :3]) < 0:
                f = f[:, ::-1].copy()
            mi = column(m.polygons, "material_index", 1, "i4")[
                column(m.loop_triangles, "polygon_index", 1, "i4")
            ]
            ids = np.zeros(len(m.materials), np.int32)
            for matid in np.unique(mi):
                mat = m.materials[matid].name
                assert mat in props, mat
                ids[matid] = palette.setdefault(mat, len(palette))
            mi = ids[mi]
            col = np.zeros(v.shape, np.float32)
            if (attr := m.color_attributes.get("紫金渐染")) is not None:
                assert attr.domain == "POINT"
                col = column(attr.data, "color", 4)[:, :3].copy()
            matlist = sorted(set(mi.tolist()))
            objects.append(
                dict(
                    name=obj.name,
                    kind=obj.type,
                    v0=nv,
                    nv=len(v),
                    f0=nf,
                    nf=len(f),
                    materials=matlist,
                    bbox=[v.min(axis=0).tolist(), v.max(axis=0).tolist()],
                    normals_domain=m.normals_domain,
                    smooth=int(column(m.polygons, "use_smooth", 1, "?").sum()),
                    polys=len(m.polygons),
                    gradient=bool(col.max()),
                )
            )
            assert np.isfinite(v).all() and np.isfinite(normal).all()
            allv.append(v)
            alln.append(normal)
            allf.append(f + nv)
            allmi.append(mi.astype("u1"))
            allcol.append(col)
            nv += len(v)
            nf += len(f)
        finally:
            eo.to_mesh_clear()
    v = np.concatenate(allv)
    assert len(objects) == sum(1 for i in materials[d["doll"]]["objects"] if i["vis"])
    data = dict(
        **d,
        file_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
        objects=objects,
        nv=nv,
        nf=nf,
        bbox=[v.min(0).tolist(), v.max(0).tolist()],
        materials=[props[m] for m in palette],
    )
    out = RAW / d["key"]
    payload = dict(v=v, n=np.concatenate(alln), f=np.concatenate(allf), mat=np.concatenate(allmi))
    if any(x["gradient"] for x in objects):
        payload["color"] = np.concatenate(allcol)
    np.savez(out, **payload)
    out.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf8")
    print(
        "EXTRACT",
        d["key"],
        d["doll"],
        nv,
        nf,
        len(objects),
        len(palette),
        np.round(v.max(0) - v.min(0), 2),
        round(time.monotonic() - start, 1),
        flush=True,
    )


check_sources()
for d in choose(sys.argv[sys.argv.index("--") + 1 :]):
    extract(d)
