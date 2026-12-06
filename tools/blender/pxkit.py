"""
PARALLAX Blender toolkit (Blender 5.x, run headless with the `bpy` module or `blender -b -P`).

Shared conventions for every architectural and environmental asset:

- Units metres, Blender Z-up (exported as glTF Y-up). Origin at the centre of the footprint, at ground level.
  The principal (entrance) façade faces Blender -Y, which becomes glTF/three.js +Z.
- Materials are *roles*, named "PX_<role>" (see ROLES). The web app replaces each role with its own PBR
  material (shared textures, lit interiors, water), so GLBs carry geometry, UVs and baked occlusion only.
- UV0 is a world-scaled box projection: 1 UV unit = 1 metre, so textures tile at their physical size.
- Ambient occlusion is baked with Cycles into the colour attribute "AO" (exported as COLOR_0); the app
  multiplies it into indirect light. Large faces are subdivided first so the bake has resolution.
- Export: GLB, modifiers applied, then compressed with gltf-transform (meshopt) by `optimize_glb`.
"""
from __future__ import annotations

import math
import os
import subprocess
from typing import Iterable, Sequence

import bpy  # must precede bmesh/mathutils when running as the bpy module
import bmesh
from mathutils import Matrix, Vector

# role -> preview base colour (linear), roughness, metallic, alpha. Only used for previews; the app owns the look.
ROLES: dict[str, tuple[tuple[float, float, float], float, float, float]] = {
    "concrete_cast": ((0.48, 0.45, 0.41), 0.75, 0.0, 1.0),  # smooth cast-in-place, warm grey (Salk)
    "concrete_paving": ((0.42, 0.40, 0.37), 0.85, 0.0, 1.0),
    "travertine": ((0.62, 0.56, 0.47), 0.6, 0.0, 1.0),
    "granite_dark": ((0.07, 0.07, 0.075), 0.45, 0.0, 1.0),
    "stone_natural": ((0.35, 0.32, 0.28), 0.8, 0.0, 1.0),
    "plaster_white": ((0.78, 0.77, 0.74), 0.85, 0.0, 1.0),
    "timber": ((0.32, 0.19, 0.10), 0.6, 0.0, 1.0),
    "metal_alu": ((0.80, 0.81, 0.83), 0.35, 1.0, 1.0),  # brushed / anodised aluminium
    "metal_dark": ((0.05, 0.05, 0.055), 0.45, 1.0, 1.0),  # darkened steel
    "metal_bronze": ((0.30, 0.18, 0.09), 0.38, 1.0, 1.0),
    "metal_silver_panel": ((0.55, 0.57, 0.60), 0.4, 0.9, 1.0),
    "glass_clear": ((0.02, 0.025, 0.03), 0.04, 0.0, 0.25),  # see-through: real geometry behind it
    "glass_interior": ((0.03, 0.035, 0.04), 0.05, 0.0, 1.0),  # curtain wall: the app maps lit rooms behind it
    "glass_dark": ((0.015, 0.018, 0.02), 0.05, 0.0, 1.0),  # spandrel / opaque glass
    "light_warm": ((1.0, 0.75, 0.45), 0.5, 0.0, 1.0),  # emissive strips, 3000 K
    "water": ((0.01, 0.015, 0.02), 0.05, 0.0, 1.0),
    "planting_soil": ((0.08, 0.06, 0.045), 0.95, 0.0, 1.0),
    "lawn": ((0.09, 0.12, 0.05), 0.95, 0.0, 1.0),
    "asphalt": ((0.06, 0.06, 0.065), 0.9, 0.0, 1.0),
}


# ----------------------------------------------------------------------------- scene


def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)


def mat(role: str) -> bpy.types.Material:
    name = f"PX_{role}"
    m = bpy.data.materials.get(name)
    if m:
        return m
    col, rough, metal, alpha = ROLES[role]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Alpha"].default_value = alpha
    if role == "light_warm":
        bsdf.inputs["Emission Color"].default_value = (*col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 4.0
    m.diffuse_color = (*col, alpha)
    return m


def link(obj: bpy.types.Object, collection: bpy.types.Collection | None = None) -> bpy.types.Object:
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def mesh_object(name: str, bm: bmesh.types.BMesh, role: str) -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat(role))
    return link(bpy.data.objects.new(name, me))


def box(
    name: str,
    size: Sequence[float],
    loc: Sequence[float],
    role: str,
    bevel: float = 0.0,
    rot_z: float = 0.0,
    origin_bottom: bool = True,
) -> bpy.types.Object:
    """Axis-aligned box. `loc` is the centre of the base when origin_bottom, else the centre."""
    sx, sy, sz = size
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((sx, sy, sz)), verts=bm.verts)
    if origin_bottom:
        bmesh.ops.translate(bm, vec=Vector((0, 0, sz / 2)), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, min(sx, sy, sz) * 0.45), segments=2, profile=0.5, affect="EDGES")
    if rot_z:
        bmesh.ops.rotate(bm, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(rot_z, 3, "Z"), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(loc), verts=bm.verts)
    return mesh_object(name, bm, role)


def prism(name: str, outline: Sequence[Sequence[float]], z0: float, z1: float, role: str, bevel: float = 0.0) -> bpy.types.Object:
    """Vertical extrusion of a closed 2D outline (counter-clockwise, metres)."""
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, z0)) for x, y in outline]
    f = bm.faces.new(vs)
    bmesh.ops.recalc_face_normals(bm, faces=[f])
    if f.normal.z > 0:
        f.normal_flip()
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    top = [e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=Vector((0, 0, z1 - z0)), verts=top)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, profile=0.5, affect="EDGES")
    return mesh_object(name, bm, role)


# ----------------------------------------------------------------------------- uv, merge, ao


def uv_world_box(obj: bpy.types.Object, scale: float = 1.0) -> None:
    """Box-project UV0 from world coordinates: 1 UV unit = `scale` metres."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    uv = bm.loops.layers.uv.verify()
    mw = obj.matrix_world
    nm = mw.to_3x3().inverted().transposed()
    for f in bm.faces:
        n = (nm @ f.normal).normalized()
        ax = max(range(3), key=lambda i: abs(n[i]))
        for lp in f.loops:
            p = mw @ lp.vert.co
            if ax == 2:
                u, v = p.x, p.y
            elif ax == 0:
                u, v = p.y * (1 if n.x > 0 else -1), p.z
            else:
                u, v = p.x * (-1 if n.y > 0 else 1), p.z
            lp[uv].uv = (u / scale, v / scale)
    bm.to_mesh(me)
    bm.free()


def join(objs: Iterable[bpy.types.Object], name: str) -> bpy.types.Object:
    objs = [o for o in objs if o and o.type == "MESH"]
    if not objs:
        raise ValueError("nothing to join")
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    o.data.name = name
    return o


def apply_all(obj: bpy.types.Object) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for m in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)


def subdivide_long_edges(obj: bpy.types.Object, max_len: float) -> None:
    """Split faces so no edge is longer than max_len (gives vertex-baked AO enough resolution)."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    for _ in range(8):
        long = [e for e in bm.edges if e.calc_length() > max_len]
        if not long:
            break
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(me)
    bm.free()


def bake_ao(objs: Sequence[bpy.types.Object], samples: int = 64, distance: float = 6.0, max_edge: float | None = 2.0, domain: str = "POINT") -> None:
    """Bake ambient occlusion with Cycles into the colour attribute 'AO' of each object.

    domain "CORNER" stores one value per face corner: faces that meet at an edge (a wall and the slab it
    stands in) no longer share, and smear, one value. Follow it with clean_ao()."""
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = samples
    scn.world = scn.world or bpy.data.worlds.new("World")
    scn.world.light_settings.distance = distance
    for o in objs:
        if max_edge:
            subdivide_long_edges(o, max_edge)
        me = o.data
        if "AO" not in me.color_attributes:
            me.color_attributes.new("AO", "BYTE_COLOR", domain)
        me.color_attributes.active_color = me.color_attributes["AO"]
        me.color_attributes.render_color_index = me.color_attributes.active_color_index
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    scn.render.bake.target = "VERTEX_COLORS"
    bpy.ops.object.bake(type="AO")


def clean_ao(objs: Sequence[bpy.types.Object], thr: float = 0.18, floor: float = 1.0) -> None:
    """Corners that sit inside another member bake (near) black and smear darkness over the visible face.
    Give each such corner the mean of its face's good corners, slightly darkened (a contact shadow).
    A face with no good corner is either enclosed (invisible, so its value does not matter) or the victim of
    spurious self-occlusion from an embedded member (visible, and wrongly black): it takes `floor` = 1."""
    for o in objs:
        me = o.data
        attr = me.color_attributes.get("AO")
        if attr is None or attr.domain != "CORNER":
            continue
        for p in me.polygons:
            vals = [attr.data[li].color[0] for li in p.loop_indices]
            good = [v for v in vals if v >= thr]
            fill = (sum(good) / len(good)) * 0.82 if good else floor
            for li, v in zip(p.loop_indices, vals):
                if v < thr:
                    c = fill if good else floor
                    attr.data[li].color = (c, c, c, 1.0)
        me.update()


# ----------------------------------------------------------------------------- export


def export_glb(path: str, objs: Sequence[bpy.types.Object], vertex_colors: bool = True) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    kw = dict(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_materials="EXPORT",
        export_image_format="NONE",
        export_normals=True,
        export_texcoords=True,
    )
    try:
        bpy.ops.export_scene.gltf(**kw, export_vertex_color="ACTIVE" if vertex_colors else "NONE")
    except TypeError:
        bpy.ops.export_scene.gltf(**kw, export_colors=vertex_colors)
    return path


GLTF_TRANSFORM = os.environ.get("GLTF_TRANSFORM", "npx --yes @gltf-transform/cli@4")


def optimize_glb(src: str, dst: str | None = None) -> str:
    """Weld, dedupe and meshopt-compress a GLB (geometry only; materials are roles)."""
    dst = dst or src
    tmp = src + ".tmp.glb"
    subprocess.run(f"{GLTF_TRANSFORM} weld {src} {tmp}", shell=True, check=True, capture_output=True)
    subprocess.run(f"{GLTF_TRANSFORM} meshopt {tmp} {dst} --level medium", shell=True, check=True, capture_output=True)
    os.remove(tmp)
    return dst


# ----------------------------------------------------------------------------- preview


def preview(path: str, cam_loc: Sequence[float], target: Sequence[float], hdri: str | None = None, lens: float = 28, res=(1280, 720), samples: int = 48, strength: float = 1.0) -> str:
    """Cycles preview render for review (not shipped)."""
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = samples
    scn.cycles.use_denoising = True
    scn.render.resolution_x, scn.render.resolution_y = res
    scn.render.film_transparent = False
    scn.view_settings.view_transform = "AgX"
    world = scn.world or bpy.data.worlds.new("World")
    scn.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    if hdri and os.path.exists(hdri):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(hdri, check_existing=True)
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = (0.45, 0.5, 0.6, 1)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    cam = bpy.data.objects.get("PX_preview_cam")
    if not cam:
        cam = link(bpy.data.objects.new("PX_preview_cam", bpy.data.cameras.new("PX_preview_cam")))
    cam.data.lens = lens
    cam.data.clip_end = 20000
    cam.location = Vector(cam_loc)
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scn.camera = cam
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path
