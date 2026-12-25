from pathlib import Path
import bpy, json, sys, collections

root = Path(__file__).resolve().parent
overview = {}
for p in sorted((root / "source").glob("*.blend")):
    bpy.ops.wm.open_mainfile(filepath=str(p), load_ui=False, use_scripts=False)
    bpy.context.view_layer.update()
    oo = []
    mats = []
    for o in bpy.context.scene.objects:
        if o.type not in ["MESH", "CURVE", "CURVES"]:
            continue
        data = o.data
        v = dict(
            name=o.name,
            type=o.type,
            vis=o.visible_get(),
            hide=o.hide_render,
            collection=[c.name for c in o.users_collection],
            mats=[m.name if m else "" for m in data.materials],
            dims=[round(x, 3) for x in o.dimensions],
        )
        if o.type == "CURVE":
            v.update(
                bevel_depth=data.bevel_depth,
                resolution=data.resolution_u,
                bevel_resolution=data.bevel_resolution,
                splines=len(data.splines),
                num=sum(len(s.points) + len(s.bezier_points) for s in data.splines),
            )
        if o.type == "MESH":
            v.update(
                colors=[(a.name, a.domain, a.data_type) for a in data.color_attributes],
                subdiv=[(m.levels, m.render_levels) for m in o.modifiers if m.type == "SUBSURF"],
                polys=len(data.polygons),
            )
        if o.type == "CURVES":
            v.update(curves=len(data.curves))
        oo.append(v)
    for m in bpy.data.materials:
        if m.users == 0 or not m.node_tree:
            continue
        row = dict(name=m.name, base=list(m.diffuse_color), ramp=[], unlit=None, extra=[])
        for n in m.node_tree.nodes:
            if n.type == "VALTORGB":
                row["ramp"] = [(e.position, list(e.color)) for e in n.color_ramp.elements]
            if n.type == "BSDF_PRINCIPLED":
                row["rough"] = n.inputs["Roughness"].default_value
            if n.type == "BSDF_DIFFUSE":
                row["unlit"] = list(n.inputs["Color"].default_value)
            if n.type == "MIX_RGB":
                row["extra"].append((n.blend_type, n.inputs[0].default_value))
            if n.type == "VERTEX_COLOR":
                row["attr"] = n.layer_name
            if n.type == "MIX_SHADER":
                row["alpha_mix"] = n.inputs[0].default_value
        mats.append(row)
    overview[p.stem] = dict(objects=oo, mats=mats)
(root / "blend_components.json").write_text(
    json.dumps(overview, indent=1, ensure_ascii=False), "utf8"
)
