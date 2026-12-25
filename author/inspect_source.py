import bpy, sys, json, mathutils, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parent
reports = {}
for p in sorted((ROOT / "source").glob("*.blend")):
    bpy.ops.wm.open_mainfile(filepath=str(p), load_ui=False, use_scripts=False)
    bpy.context.view_layer.update()
    s = bpy.context.scene
    objects = []
    for o in s.objects:
        if o.type != "MESH":
            continue
        vs = [o.matrix_world @ mathutils.Vector(v) for v in o.bound_box]
        d = dict(
            name=o.name,
            render=not o.hide_render,
            visible=o.visible_get(),
            min=[round(min(v[i] for v in vs), 5) for i in range(3)],
            max=[round(max(v[i] for v in vs), 5) for i in range(3)],
            verts=len(o.data.vertices),
            tris=sum(len(f.vertices) - 2 for f in o.data.polygons),
            mats=[m.name if m else None for m in o.data.materials],
            uv=[l.name for l in o.data.uv_layers],
            modifiers=[(m.name, m.type, m.show_render) for m in o.modifiers],
        )
        objects.append(d)
    mats = []
    for m in bpy.data.materials:
        if not m.users:
            continue
        nodes = []
        if m.node_tree:
            for nd in m.node_tree.nodes:
                nodes.append(
                    dict(
                        type=nd.type,
                        image=nd.image.name if nd.type == "TEX_IMAGE" and nd.image else None,
                        inputs={
                            inp.name: (
                                inp.links[0].from_node.name + "." + inp.links[0].from_socket.name
                                if inp.links
                                else str(getattr(inp, "default_value", ""))[:100]
                            )
                            for inp in nd.inputs
                            if inp.links
                            or inp.name
                            in ("Base Color", "Alpha", "Color", "Factor", "Roughness", "Metallic")
                        },
                    )
                )
        mats.append(dict(name=m.name, diffuse=list(m.diffuse_color), nodes=nodes))
    ims = [
        dict(
            name=im.name,
            path=im.filepath,
            packed=bool(im.packed_file),
            size=list(im.size),
            colorspace=im.colorspace_settings.name,
            channels=im.channels,
        )
        for im in bpy.data.images
        if im.type == "IMAGE"
    ]
    reports[p.stem] = dict(
        objects=objects,
        mats=mats,
        images=ims,
        types=dict(collections.Counter(o.type for o in s.objects)),
        version=list(bpy.data.version),
        engine=s.render.engine,
    )
    print(
        "MODEL",
        p.stem,
        len(objects),
        sum(o["tris"] for o in objects),
        len(mats),
        len(ims),
        sum(i["packed"] for i in ims),
        flush=True,
    )
(ROOT / "source_overview.json").write_text(
    json.dumps(reports, ensure_ascii=False, indent=1), "utf8"
)
