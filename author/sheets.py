from pathlib import Path
import bpy, numpy as np

W = Path(__file__).resolve().parent
for i, o in enumerate(
    o for o in bpy.context.scene.objects if o.type == "MESH" and "背景纸" not in o.name
):
    if i not in (4, 5, 6):
        continue
    for j, mod in enumerate(o.modifiers):
        mod.show_viewport = j == 0
    bpy.context.view_layer.update()
    view = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = view.to_mesh()
    me.calc_loop_triangles()

    def a(seq, field, n, dtype="f4"):
        r = np.empty(len(seq) * n, dtype=dtype)
        seq.foreach_get(field, r)
        return r.reshape(len(seq), n) if n > 1 else r

    v = a(me.vertices, "co", 3)
    n = a(me.vertices, "normal", 3)
    f = a(me.loop_triangles, "vertices", 3, "i4")
    uv = np.zeros((len(v), 2), "f4")
    uv[a(me.loops, "vertex_index", 1, "i4")] = a(me.uv_layers.active.uv, "vector", 2)
    T = np.array(view.matrix_world, np.float32)
    v = v @ T[:3, :3].T + T[:3, 3]
    n = n @ np.linalg.inv(T[:3, :3])
    n /= np.maximum(1.0e-10, np.linalg.norm(n, axis=1, keepdims=True))
    print(i, o.name, len(v), len(f), v.min(0), v.max(0))
    np.savez(W / "plush" / ("sheet%d.npz" % i), v=v, n=n, f=f, uv=uv)
    view.to_mesh_clear()
