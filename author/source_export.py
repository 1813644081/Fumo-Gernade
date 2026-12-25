from pathlib import Path
import bpy, numpy as np, json, hashlib

W = Path(__file__).resolve().parent
RR = W.parent / "reports"
D = bpy.context.evaluated_depsgraph_get()
src = Path(bpy.data.filepath)
isball = "红色小球" in src.name


def gather(o):
    view = o.evaluated_get(D)
    me = view.to_mesh()
    me.calc_loop_triangles()

    def a(seq, field, n, dtype="f4"):
        r = np.empty(len(seq) * n, dtype=dtype)
        seq.foreach_get(field, r)
        return r.reshape(len(seq), n) if n > 1 else r

    v = a(me.vertices, "co", 3)
    n = a(me.vertices, "normal", 3)
    f = a(me.loop_triangles, "vertices", 3, "i4")
    fm = a(me.loop_triangles, "material_index", 1, "i4")
    T = np.array(view.matrix_world, np.float32)
    v = v @ T[:3, :3].T + T[:3, 3]
    n = n @ np.linalg.inv(T[:3, :3])
    n /= np.maximum(1.0e-10, np.linalg.norm(n, axis=1, keepdims=True))
    uv = np.zeros((len(v), 2), "f4")
    if me.uv_layers.active:
        maps = a(me.uv_layers.active.uv, "vector", 2)
        uv[a(me.loops, "vertex_index", 1, "i4")] = maps
    materials = [m.name for m in me.materials]
    view.to_mesh_clear()
    return dict(v=v, n=n, f=f, fm=fm, uv=uv), materials


desc = dict(
    name=src.name,
    sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
    scale=bpy.context.scene.unit_settings.scale_length,
    parts=[],
)
dest = W / ("ball" if isball else "plush")
dest.mkdir(exist_ok=True)
for o in bpy.context.scene.objects:
    if o.type != "MESH" or "无缝背景纸" in o.name:
        continue
    key = "%02d" % len(desc["parts"])
    data, mats = gather(o)
    v = data["v"]
    f = data["f"]
    uv = data["uv"]
    print(key, o.name, len(v), len(f), uv.min(0).round(3), uv.max(0).round(3))
    np.savez(dest / (key + ".npz"), **data)
    desc["parts"].append(
        dict(
            key=key,
            name=o.name,
            nv=len(v),
            nf=len(f),
            materials=mats,
            bbox=[v.min(0).tolist(), v.max(0).tolist()],
        )
    )
if isball:
    c = next(m for m in bpy.data.materials if "朱红外壳" in m.name)
    desc["colors"] = [
        [e.position, list(e.color)]
        for e in c.node_tree.nodes["宝石红 · 暗环 · 亮边"].color_ramp.elements
    ]
    assert len(desc["parts"]) == 3 and len(desc["colors"]) == 18
else:
    assert len(desc["parts"]) == 21
(RR / (dest.name + "_source.json")).write_text(
    json.dumps(desc, ensure_ascii=False, indent=1), "utf8"
)
