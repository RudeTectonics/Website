"""
Tower scene for sequence C (Blender / Cycles). Imported by tower_lines.py and render_tower.py.

Builds the dusk waterfront: T08 "Twisted Plates" (hero, from the decoded GLB), four context towers from the
same downtown set, a quay, a low-rise edge, promenade lamps, water and the Poly Haven "Industrial Sunset
(Pure Sky)" HDRI. The GLB materials are placeholders named PX_<role>; `make_materials` replaces each with a
Cycles material. Four looks share the geometry:

    geom      no materials (used for projection / visibility)
    clay      white clay massing, warm key from the left (matches the desk lamp of the paper shots)
    material  real materials in neutral daylight (the "material study")
    dusk      full dusk render; `interior` switches the lit interiors on/off

Every material writes two AOVs: `hz` (world height in metres) and `hero` (1 on T08), used by compose.py
for spatial reveal masks.
"""
from __future__ import annotations

import math
import os
import random

import bpy
from mathutils import Vector

import cine_common as cc

HERO = "T08"
# id, position (x, y) in metres, yaw (deg). All behind or beside the hero, so it stays the tallest in frame.
CONTEXT = [
    ("T07", (-205.0, 150.0), 12.0),
    ("T12", (175.0, 235.0), -8.0),
    ("T10", (360.0, 560.0), 30.0),
    ("T05", (-430.0, 520.0), -20.0),
]
QUAY_Y = -62.0  # quay edge (water to the south of it)
WATER_Z = -2.6


# ----------------------------------------------------------------------------- scene


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_glb(tid: str, loc=(0, 0), yaw_deg=0.0, hero=False):
    path = os.path.join(cc.GLB_DIR, f"{tid}.glb")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    objs = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    for o in objs:
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = tid
    o.rotation_euler = (0, 0, math.radians(yaw_deg))
    o.location = (loc[0], loc[1], 0)
    o["px_hero"] = 1.0 if hero else 0.0
    # rename the placeholder materials so each object keeps its own slots but roles stay readable
    for slot in o.material_slots:
        if slot.material and not slot.material.name.startswith("PX_"):
            slot.material.name = "PX_" + slot.material.name
    return o


def box(name, x0, y0, z0, x1, y1, z1, mat_name):
    import bmesh

    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]]
    for f in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
        bm.faces.new([vs[i] for i in f])
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(get_mat(mat_name))
    o["px_hero"] = 0.0
    return o


def get_mat(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def build(with_context=True):
    """Geometry only. Returns the hero object."""
    reset()
    hero = import_glb(HERO, hero=True)
    if not with_context:
        return hero
    for tid, loc, yaw in CONTEXT:
        import_glb(tid, loc, yaw)
    # land (z = 0) north of the quay, water south of it, quay wall between
    box("land", -6000, QUAY_Y, -0.5, 6000, 8000, 0.0, "PX_ground")
    box("quay", -6000, QUAY_Y - 0.6, WATER_Z - 1.0, 6000, QUAY_Y, 0.15, "PX_granite_dark")
    box("water", -6000, -6000, WATER_Z - 2.0, 6000, QUAY_Y - 0.6, WATER_Z, "PX_water")
    # low-rise waterfront edge (left and right of the hero's forecourt) and a band of mid-rise further back
    rnd = random.Random(8)
    x = -760.0
    while x < 760:
        w = rnd.uniform(28, 60)
        if not (-70 < x + w / 2 < 60):
            d = rnd.uniform(25, 45)
            h = rnd.uniform(12, 34)
            y0 = QUAY_Y + rnd.uniform(14, 26)
            box(f"low_{int(x)}", x, y0, 0, x + w * 0.92, y0 + d, h, "PX_lowrise")
        x += w
    for i in range(70):
        bx = rnd.uniform(-1500, 1500)
        by = rnd.uniform(250, 1400)
        if abs(bx) < 70 and by < 400:
            continue
        w = rnd.uniform(25, 55)
        box(f"mid_{i}", bx, by, 0, bx + w, by + rnd.uniform(25, 50), rnd.uniform(25, 85), "PX_lowrise")
    # promenade lamps along the quay (small warm emitters, they read as points and reflect in the water)
    import bmesh

    me = bpy.data.meshes.new("lamps")
    bm = bmesh.new()
    for i in range(-30, 31):
        lx = i * 24.0 + 6
        if -40 < lx < 40:
            continue
        bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=5, radius=0.45,
                                  matrix=__import__("mathutils").Matrix.Translation((lx, QUAY_Y + 2.5, 4.6)))
    bm.to_mesh(me)
    bm.free()
    lo = bpy.data.objects.new("lamps", me)
    bpy.context.scene.collection.objects.link(lo)
    me.materials.append(get_mat("PX_lamp"))
    lo["px_hero"] = 0.0
    return hero


# ----------------------------------------------------------------------------- camera


def camera_c(overscan=cc.OVERSCAN):
    cam = bpy.data.objects.get("CamC")
    if cam is None:
        cam = bpy.data.objects.new("CamC", bpy.data.cameras.new("CamC"))
        bpy.context.scene.collection.objects.link(cam)
    c = cc.CAM_C
    cam.location = Vector(c["location"])
    d = Vector((c["target_xy"][0], c["target_xy"][1], c["location"][2])) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = c["sensor"]
    cam.data.lens = c["lens"] / overscan
    cam.data.shift_x = c["shift_x"] / overscan
    cam.data.shift_y = c["shift_y"] / overscan
    cam.data.clip_start = 1.0
    cam.data.clip_end = 20000
    bpy.context.scene.camera = cam
    sc = bpy.context.scene
    sc.render.resolution_x = int(round(cc.W * overscan))
    sc.render.resolution_y = int(round(cc.H * overscan))
    return cam


# ----------------------------------------------------------------------------- materials


class N:
    """Tiny node-building helper."""

    def __init__(self, mat):
        mat.use_nodes = True
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        self.x = 0

    def __call__(self, kind, **inputs):
        n = self.nt.nodes.new(kind)
        n.location = (self.x, 0)
        self.x += 200
        for k, v in inputs.items():
            if k.startswith("_"):
                setattr(n, k[1:], v)
            else:
                self.set(n.inputs[k], v)
        return n

    def set(self, sock, v):
        if hasattr(v, "bl_idname") or isinstance(v, bpy.types.NodeSocket):
            self.link(v, sock)
        elif isinstance(v, tuple) and len(v) == 2 and isinstance(v[0], bpy.types.Node):
            self.link(v[0].outputs[v[1]], sock)
        else:
            if hasattr(sock, "default_value"):
                dv = sock.default_value
                if isinstance(v, (int, float)) and hasattr(dv, "__len__"):
                    v = (v, v, v, 1.0) if len(dv) == 4 else (v, v, v)
                elif isinstance(v, tuple) and hasattr(dv, "__len__") and len(dv) == 4 and len(v) == 3:
                    v = (*v, 1.0)
                sock.default_value = v

    def link(self, a, b):
        if isinstance(a, bpy.types.Node):
            a = a.outputs[0]
        self.nt.links.new(a, b)

    def math(self, op, a, b=0.0, clamp=False):
        n = self("ShaderNodeMath", _operation=op, _use_clamp=clamp)
        self.set(n.inputs[0], a)
        self.set(n.inputs[1], b)
        return n

    def out(self, shader):
        o = self("ShaderNodeOutputMaterial")
        self.link(shader, o.inputs["Surface"])
        # AOVs for compose.py
        geo = self("ShaderNodeNewGeometry")
        sep = self("ShaderNodeSeparateXYZ")
        self.link(geo.outputs["Position"], sep.inputs[0])
        a1 = self("ShaderNodeOutputAOV", _aov_name="hz")
        self.link(sep.outputs["Z"], a1.inputs["Value"])
        at = self("ShaderNodeAttribute", _attribute_type="OBJECT", _attribute_name="px_hero")
        a2 = self("ShaderNodeOutputAOV", _aov_name="hero")
        self.link(at.outputs["Fac"], a2.inputs["Value"])
        return o


def principled(mat, color, rough, metal=0.0, spec=0.5, bump=None, **kw):
    n = N(mat)
    b = n("ShaderNodeBsdfPrincipled", **{"Base Color": color, "Roughness": rough, "Metallic": metal, "Specular IOR Level": spec}, **kw)
    if bump:
        tex = n("ShaderNodeTexNoise", Scale=bump[0], Detail=6.0)
        bm = n("ShaderNodeBump", Strength=bump[1], Distance=0.02)
        n.link(tex.outputs["Fac"], bm.inputs["Height"])
        n.link(bm.outputs["Normal"], b.inputs["Normal"])
    n.out(b)
    return n, b


def clay(mat, color=(0.72, 0.70, 0.66)):
    principled(mat, color, 0.85, spec=0.3)


def glass_interior(mat, hero: bool, interior: bool):
    """Curtain wall: reflective glass over a procedural office interior (per room random light level).

    For the hero the room grid follows the twisted floor plate: the point is rotated back by the twist angle
    th(z) = 45deg * clamp((z - 8) / 192) so bays run along the plate's long and short sides.
    """
    n = N(mat)
    geo = n("ShaderNodeNewGeometry")
    tc = n("ShaderNodeTexCoord")
    src = tc.outputs["Object"]
    sep = n("ShaderNodeSeparateXYZ")
    n.link(src, sep.inputs[0])
    if hero:
        tz = n.math("MULTIPLY", n.math("SUBTRACT", (sep, "Z"), 8.0), 1 / 192.0, clamp=True)
        ang = n.math("MULTIPLY", tz, -math.radians(45.0))
        rot = n("ShaderNodeVectorRotate", _rotation_type="Z_AXIS")
        n.link(src, rot.inputs["Vector"])
        n.link(ang, rot.inputs["Angle"])
        loc = n("ShaderNodeSeparateXYZ")
        n.link(rot.outputs[0], loc.inputs[0])
        lx, ly = (loc, "X"), (loc, "Y")
    else:
        lx, ly = (sep, "X"), (sep, "Y")
    # along-façade coordinate (x + y works on both pairs of sides), floor coordinate (4 m storeys)
    along = n.math("ADD", lx, ly)
    fl = n.math("DIVIDE", (sep, "Z"), 4.0)
    bay = n.math("DIVIDE", along, 3.0)
    cell = n("ShaderNodeCombineXYZ")
    n.link(n.math("FLOOR", bay), cell.inputs["X"])
    n.link(n.math("FLOOR", fl), cell.inputs["Y"])
    rnd = n("ShaderNodeTexWhiteNoise", _noise_dimensions="3D")
    n.link(cell.outputs[0], rnd.inputs["Vector"])
    # occupancy: whole floors tend to be lit or dark (tenancy), with per-room variation on top
    fcell = n("ShaderNodeCombineXYZ")
    n.link(n.math("FLOOR", fl), fcell.inputs["Y"])
    fcell.inputs["X"].default_value = 17.0
    rndf = n("ShaderNodeTexWhiteNoise", _noise_dimensions="3D")
    n.link(fcell.outputs[0], rndf.inputs["Vector"])
    occ = n.math("ADD", n.math("MULTIPLY", (rndf, "Value"), 0.6), n.math("MULTIPLY", (rnd, "Value"), 0.4))
    lit = n.math("GREATER_THAN", occ, 0.56)
    lvl = n.math("MULTIPLY", lit, n.math("ADD", n.math("MULTIPLY", n.math("POWER", (rnd, "Value"), 2.0), 0.9), 0.25))
    ffrac = n.math("FRACT", fl)
    # ceiling glow: bright just under the slab above, darker towards the floor, dark spandrel at the slab
    ceil = n("ShaderNodeMapRange", **{"From Min": 0.25, "From Max": 0.86, "To Min": 0.25, "To Max": 1.0})
    n.link(ffrac, ceil.inputs["Value"])
    spand = n.math("LESS_THAN", ffrac, 0.92)
    prof = n.math("MULTIPLY", (ceil, "Result"), spand)
    mull = n.math("PINGPONG", n.math("DIVIDE", along, 1.5), 0.5)  # 0..0.5 triangle
    mmask = n.math("GREATER_THAN", mull, 0.035)
    em = n.math("MULTIPLY", n.math("MULTIPLY", lvl, prof), mmask)
    tint = n("ShaderNodeMix", _data_type="RGBA", A=(1.0, 0.62, 0.32), B=(1.0, 0.80, 0.58))
    n.link(rnd.outputs["Color"], tint.inputs["Factor"])
    strength = 0.42 if interior else 0.0
    emis = n("ShaderNodeEmission", Strength=strength)
    sc = n("ShaderNodeMix", _data_type="RGBA", A=(0, 0, 0), B=(1, 1, 1))
    n.link(em, sc.inputs["Factor"])
    mixc = n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY", Factor=1.0)
    n.link(tint.outputs["Result"], mixc.inputs["A"])
    n.link(sc.outputs["Result"], mixc.inputs["B"])
    n.link(mixc.outputs["Result"], emis.inputs["Color"])
    # dark interior diffuse behind the glass
    dif = n("ShaderNodeBsdfDiffuse", Color=(0.012, 0.012, 0.013))
    inner = n("ShaderNodeAddShader")
    n.link(dif, inner.inputs[0])
    n.link(emis, inner.inputs[1])
    # glass: slightly varied per panel so reflections break up like real units
    pn = n("ShaderNodeTexWhiteNoise", _noise_dimensions="3D")
    pc = n("ShaderNodeCombineXYZ")
    n.link(n.math("FLOOR", n.math("DIVIDE", along, 1.5)), pc.inputs["X"])
    n.link(n.math("FLOOR", fl), pc.inputs["Y"])
    n.link(pc.outputs[0], pn.inputs["Vector"])
    rough = n.math("ADD", n.math("MULTIPLY", (pn, "Value"), 0.05), 0.015)
    gl = n("ShaderNodeBsdfGlossy", _distribution="GGX", Color=(0.92, 0.94, 0.95))
    n.link(rough, gl.inputs["Roughness"])
    pnv = n("ShaderNodeMix", _data_type="VECTOR", Factor=0.03)
    n.link(geo.outputs["Normal"], pnv.inputs["A"])
    n.link(pn.outputs["Color"], pnv.inputs["B"])
    n.link(pnv.outputs["Result"], gl.inputs["Normal"])
    fr = n("ShaderNodeFresnel", IOR=1.52)
    # spandrel band (opaque) reflects more
    frs = n.math("MAXIMUM", (fr, "Fac"), n.math("MULTIPLY", n.math("SUBTRACT", 1.0, spand), 0.35))
    frs2 = n.math("ADD", frs, 0.04)
    mix = n("ShaderNodeMixShader")
    n.link(frs2, mix.inputs["Fac"])
    n.link(inner, mix.inputs[1])
    n.link(gl, mix.inputs[2])
    n.out(mix)


def water(mat):
    n = N(mat)
    tc = n("ShaderNodeTexCoord")
    mp = n("ShaderNodeMapping", Scale=(0.035, 0.22, 1.0))
    n.link(tc.outputs["Object"], mp.inputs["Vector"])
    w1 = n("ShaderNodeTexNoise", Scale=6.0, Detail=8.0, Roughness=0.62)
    n.link(mp, w1.inputs["Vector"])
    bm = n("ShaderNodeBump", Strength=0.32, Distance=0.05)
    n.link(w1.outputs["Fac"], bm.inputs["Height"])
    b = n("ShaderNodeBsdfPrincipled", **{"Base Color": (0.006, 0.009, 0.011), "Roughness": 0.035, "IOR": 1.33,
                                          "Specular IOR Level": 0.5})
    n.link(bm.outputs["Normal"], b.inputs["Normal"])
    n.out(b)


def emissive(mat, color, strength):
    n = N(mat)
    e = n("ShaderNodeEmission", Color=color, Strength=strength)
    n.out(e)


def lowrise(mat, interior: bool):
    """Simple masonry blocks with a window grid; a fraction of windows lit at dusk."""
    n = N(mat)
    tc = n("ShaderNodeTexCoord")
    sep = n("ShaderNodeSeparateXYZ")
    n.link(tc.outputs["Object"], sep.inputs[0])
    along = n.math("ADD", (sep, "X"), (sep, "Y"))
    fl = n.math("DIVIDE", (sep, "Z"), 3.4)
    cell = n("ShaderNodeCombineXYZ")
    n.link(n.math("FLOOR", n.math("DIVIDE", along, 2.6)), cell.inputs["X"])
    n.link(n.math("FLOOR", fl), cell.inputs["Y"])
    rnd = n("ShaderNodeTexWhiteNoise", _noise_dimensions="3D")
    n.link(cell.outputs[0], rnd.inputs["Vector"])
    win = n.math("MULTIPLY", n.math("GREATER_THAN", n.math("FRACT", fl), 0.3),
                 n.math("GREATER_THAN", n.math("PINGPONG", n.math("DIVIDE", along, 2.6), 0.5), 0.12))
    lit = n.math("MULTIPLY", win, n.math("GREATER_THAN", (rnd, "Value"), 0.86))
    b = n("ShaderNodeBsdfPrincipled", **{"Base Color": (0.16, 0.145, 0.13), "Roughness": 0.8})
    col = n("ShaderNodeMix", _data_type="RGBA", A=(0.16, 0.145, 0.13), B=(0.02, 0.022, 0.025))
    n.link(win, col.inputs["Factor"])
    n.link(col.outputs["Result"], b.inputs["Base Color"])
    rg = n("ShaderNodeMapRange", **{"To Min": 0.8, "To Max": 0.15})
    n.link(win, rg.inputs["Value"])
    n.link(rg.outputs["Result"], b.inputs["Roughness"])
    b.inputs["Emission Color"].default_value = (1.0, 0.66, 0.36, 1)
    st = n.math("MULTIPLY", lit, 0.3 if interior else 0.0)
    n.link(st, b.inputs["Emission Strength"])
    n.out(b)


def make_materials(look: str, interior: bool = True):
    """Assign Cycles materials to every PX_<role> slot for the given look."""
    mats = {m.name: m for m in bpy.data.materials}
    for name, m in mats.items():
        role = name[3:] if name.startswith("PX_") else name
        role = role.split(".")[0]
        if look == "clay":
            if role in ("water",):
                principled(m, (0.05, 0.05, 0.05), 0.2)
            elif role in ("ground",):
                clay(m, (0.6, 0.58, 0.55))
            elif role == "lamp":
                clay(m)
            elif role.startswith("glass"):
                clay(m, (0.62, 0.62, 0.62))
            else:
                clay(m)
            continue
        if role == "glass_interior":
            glass_interior(m, hero=True, interior=interior and look == "dusk")
        elif role == "glass_clear":
            n = N(m)
            g = n("ShaderNodeBsdfGlass", Roughness=0.02, IOR=1.5, Color=(0.9, 0.93, 0.94))
            n.out(g)
        elif role == "glass_dark":
            principled(m, (0.01, 0.012, 0.014), 0.04, spec=0.7)
        elif role == "metal_alu":
            principled(m, (0.78, 0.79, 0.80), 0.28, metal=1.0, bump=(80.0, 0.04))
        elif role == "metal_silver_panel":
            principled(m, (0.6, 0.62, 0.64), 0.32, metal=0.9)
        elif role == "metal_dark":
            principled(m, (0.05, 0.05, 0.055), 0.4, metal=1.0)
        elif role == "metal_bronze":
            principled(m, (0.34, 0.2, 0.1), 0.35, metal=1.0)
        elif role in ("concrete_cast", "concrete_paving"):
            principled(m, (0.42, 0.40, 0.37), 0.8, bump=(40.0, 0.1))
        elif role == "travertine":
            principled(m, (0.58, 0.52, 0.44), 0.6, bump=(30.0, 0.1))
        elif role == "granite_dark":
            principled(m, (0.05, 0.05, 0.052), 0.45)
        elif role == "stone_natural":
            principled(m, (0.32, 0.29, 0.25), 0.8)
        elif role == "plaster_white":
            principled(m, (0.72, 0.71, 0.68), 0.85)
        elif role == "timber":
            principled(m, (0.30, 0.18, 0.09), 0.6)
        elif role == "light_warm":
            emissive(m, (1.0, 0.68, 0.38), 12.0 if (look == "dusk" and interior) else (2.0 if look == "dusk" else 0.0))
        elif role == "light_cool":
            emissive(m, (0.8, 0.88, 1.0), 6.0 if look == "dusk" else 0.0)
        elif role == "water":
            water(m)
        elif role == "ground":
            principled(m, (0.035, 0.034, 0.032), 0.8)
        elif role == "lowrise":
            lowrise(m, interior=interior and look == "dusk")
        elif role == "lamp":
            emissive(m, (1.0, 0.7, 0.42), 30.0 if look == "dusk" else 0.0)
        elif role in ("lawn",):
            principled(m, (0.05, 0.07, 0.03), 0.95)
        elif role in ("planting_soil", "planting"):
            principled(m, (0.05, 0.045, 0.035), 0.95)
        elif role == "asphalt":
            principled(m, (0.05, 0.05, 0.055), 0.9)
        else:
            principled(m, (0.4, 0.4, 0.4), 0.6)


# ----------------------------------------------------------------------------- world and render


def world_hdri(rot_deg=-8.0, strength=1.0):
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(rot_deg))
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(cc.HDRI, check_existing=True)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])


def world_flat(color=(0.5, 0.5, 0.5), strength=1.0):
    sc = bpy.context.scene
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (*color, 1)
    bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs[0], out.inputs["Surface"])


def sun(direction_az_deg, elev_deg, strength, color=(1, 1, 1), angle_deg=1.0, name="Sun"):
    ld = bpy.data.lights.new(name, "SUN")
    ld.energy = strength
    ld.color = color
    ld.angle = math.radians(angle_deg)
    o = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(o)
    az, el = math.radians(direction_az_deg), math.radians(elev_deg)
    d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
    o.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return o


def render_settings(samples=128, threads=3, transparent=False):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 8
    sc.cycles.glossy_bounces = 4
    sc.cycles.transmission_bounces = 6
    sc.cycles.transparent_max_bounces = 8
    sc.render.threads_mode = "FIXED"
    sc.render.threads = int(os.environ.get("PX_THREADS", threads))
    sc.render.film_transparent = transparent
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "None"
    ims = sc.render.image_settings
    if hasattr(ims, "media_type"):  # Blender 5: multilayer EXR is a media type
        ims.media_type = "MULTI_LAYER_IMAGE"
    ims.file_format = "OPEN_EXR_MULTILAYER"
    ims.color_depth = "16"
    vl = sc.view_layers[0]
    vl.use_pass_z = True
    for name in ("hz", "hero"):
        if name not in [a.name for a in vl.aovs]:
            a = vl.aovs.add()
            a.name = name
            a.type = "VALUE"
