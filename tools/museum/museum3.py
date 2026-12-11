"""
The museum, third design (owner's brief of 11 December 2026), Blender Cycles on CPU.

    blender-python museum3.py OUT_DIR TEX_DIR [--views hero,arch,...] [--res 1920 1080] [--samples 96] [--preview]

Monumental and white, four distinct places: the Atrium of Light (hall), the vaulted Architecture gallery, the curved
Concepts & Houses room, and the wabi-sabi sculpture courtyard (Art). Writes NAME.png, NAME_depth.png (16-bit
view-space z / 64 m) and museum.json (cameras, frames, lines, rooms, signs, routes for the site).
"""
import json
import math
import os
import sys

import bpy
from mathutils import Euler, Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
OUT, TEX = args[0], args[1]
opt = lambda k, d: args[args.index(k) + 1] if k in args else d
SAMPLES = int(opt("--samples", 96))
RES = (int(args[args.index("--res") + 1]), int(args[args.index("--res") + 2])) if "--res" in args else (1920, 1080)
VIEWS = opt("--views", "all").split(",")
PREVIEW = "--preview" in args
DEPTH_RANGE = 64.0
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 10
sc.cycles.diffuse_bounces = 5
sc.cycles.volume_bounces = 1
sc.cycles.volume_step_rate = 4.0
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.film_transparent = False

# ------------------------------------------------------------------ materials

def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    return m, nt, nt.nodes["Principled BSDF"]


def link(nt, a, b):
    nt.links.new(a, b)


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def math_n(nt, op, a=None, b=None):
    n = node(nt, "ShaderNodeMath", operation=op)
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            link(nt, v, n.inputs[i])
    return n.outputs[0]


def world_coords(nt, scale):
    """World position / scale (box projection with world-aligned objects)."""
    g = node(nt, "ShaderNodeNewGeometry")
    mp = node(nt, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / scale, 1 / scale, 1 / scale)
    link(nt, g.outputs["Position"], mp.inputs["Vector"])
    return mp.outputs[0]


def img(nt, path, coords, colour=True):
    t = node(nt, "ShaderNodeTexImage", projection="BOX", projection_blend=0.25)
    t.image = bpy.data.images.load(path, check_existing=True)
    if not colour:
        t.image.colorspace_settings.name = "Non-Color"
    link(nt, coords, t.inputs["Vector"])
    return t


def concrete(name="concrete", tone=1.0):
    """Board-formed concrete after Ando: pale warm grey, horizontal boards, a grid of tie holes."""
    m, nt, b = new_mat(name)
    d = os.path.join(TEX, "concrete_slab_wall")
    co = world_coords(nt, 2.4)
    diff = img(nt, os.path.join(d, "diff.jpg"), co)
    rough = img(nt, os.path.join(d, "rough.jpg"), co, False)
    nor = img(nt, os.path.join(d, "nor.jpg"), co, False)
    hsv = node(nt, "ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.28
    hsv.inputs["Value"].default_value = 1.32 * tone
    link(nt, diff.outputs["Color"], hsv.inputs["Color"])
    warm = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    warm.inputs[0].default_value = 1.0
    warm.inputs[7].default_value = (1.0, 0.98, 0.955, 1)
    link(nt, hsv.outputs["Color"], warm.inputs[6])
    # tie holes: 0.9 m x 0.6 m grid on the wall plane (u = x + y works for both wall orientations)
    g = node(nt, "ShaderNodeNewGeometry")
    sep = node(nt, "ShaderNodeSeparateXYZ")
    link(nt, g.outputs["Position"], sep.inputs[0])
    u = math_n(nt, "ADD", sep.outputs[0], sep.outputs[1])
    fu = math_n(nt, "SUBTRACT", math_n(nt, "FRACT", math_n(nt, "DIVIDE", u, 0.9)), 0.5)
    fv = math_n(nt, "SUBTRACT", math_n(nt, "FRACT", math_n(nt, "DIVIDE", math_n(nt, "ADD", sep.outputs[2], 0.3), 0.6)), 0.5)
    r = math_n(nt, "SQRT", math_n(nt, "ADD", math_n(nt, "MULTIPLY", math_n(nt, "MULTIPLY", fu, 0.9), math_n(nt, "MULTIPLY", fu, 0.9)),
                                   math_n(nt, "MULTIPLY", math_n(nt, "MULTIPLY", fv, 0.6), math_n(nt, "MULTIPLY", fv, 0.6))))
    hole = math_n(nt, "SUBTRACT", 1.0, math_n(nt, "SMOOTH_MIN", math_n(nt, "DIVIDE", r, 0.022), 1.0))
    hole = node(nt, "ShaderNodeMapRange")
    hole.inputs["From Min"].default_value = 0.016
    hole.inputs["From Max"].default_value = 0.026
    hole.inputs["To Min"].default_value = 0.55
    hole.inputs["To Max"].default_value = 1.0
    link(nt, r, hole.inputs["Value"])
    dark = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    link(nt, hole.outputs[0], dark.inputs[0])
    dark.inputs[0].default_value = 1.0
    link(nt, warm.outputs[2], dark.inputs[6])
    gray = node(nt, "ShaderNodeCombineColor")
    for i in range(3):
        link(nt, hole.outputs[0], gray.inputs[i])
    link(nt, gray.outputs[0], dark.inputs[7])
    link(nt, dark.outputs[2], b.inputs["Base Color"])
    rr = node(nt, "ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = 0.62
    rr.inputs["To Max"].default_value = 0.95
    link(nt, rough.outputs["Color"], rr.inputs["Value"])
    link(nt, rr.outputs[0], b.inputs["Roughness"])
    nm = node(nt, "ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.55
    link(nt, nor.outputs["Color"], nm.inputs["Color"])
    link(nt, nm.outputs[0], b.inputs["Normal"])
    return m


def limestone(name="limestone"):
    """Warm honed limestone slabs."""
    m, nt, b = new_mat(name)
    d = os.path.join(TEX, "marble_01")
    co = world_coords(nt, 3.2)
    diff = img(nt, os.path.join(d, "diff.jpg"), co)
    rough = img(nt, os.path.join(d, "rough.jpg"), co, False)
    nor = img(nt, os.path.join(d, "nor.jpg"), co, False)
    hsv = node(nt, "ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.62
    hsv.inputs["Value"].default_value = 1.05
    link(nt, diff.outputs["Color"], hsv.inputs["Color"])
    link(nt, hsv.outputs["Color"], b.inputs["Base Color"])
    rr = node(nt, "ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = 0.22
    rr.inputs["To Max"].default_value = 0.42
    link(nt, rough.outputs["Color"], rr.inputs["Value"])
    link(nt, rr.outputs[0], b.inputs["Roughness"])
    nm = node(nt, "ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.3
    link(nt, nor.outputs["Color"], nm.inputs["Color"])
    link(nt, nm.outputs[0], b.inputs["Normal"])
    return m


def plain(name, colour, rough=0.6, metal=0.0, emit=None, strength=0.0):
    m, nt, b = new_mat(name)
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def light_emitter(name, colour, strength):
    """Emission that lights the room but is never seen by the camera (the sky glow inside a skylight well)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    e = node(nt, "ShaderNodeEmission")
    e.inputs["Color"].default_value = (*colour, 1)
    e.inputs["Strength"].default_value = strength
    o = node(nt, "ShaderNodeOutputMaterial")
    link(nt, e.outputs[0], o.inputs["Surface"])
    return m


def haze(density):
    m = bpy.data.materials.new("haze")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    v = node(nt, "ShaderNodeVolumeScatter")
    v.inputs["Density"].default_value = density
    v.inputs["Anisotropy"].default_value = 0.55
    v.inputs["Color"].default_value = (1.0, 0.97, 0.92, 1)
    o = node(nt, "ShaderNodeOutputMaterial")
    link(nt, v.outputs[0], o.inputs["Volume"])
    return m


def plaster(name="lime_plaster"):
    """Warm lime plaster: almost white, a soft cloud of trowel marks."""
    m, nt, b = new_mat(name)
    co = world_coords(nt, 1.0)
    n = node(nt, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 1.6
    n.inputs["Detail"].default_value = 6
    n.inputs["Roughness"].default_value = 0.55
    link(nt, co, n.inputs["Vector"])
    ramp = node(nt, "ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value = 0.88
    ramp.inputs["To Max"].default_value = 1.0
    link(nt, n.outputs["Fac"], ramp.inputs["Value"])
    mix = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mix.inputs[0].default_value = 1.0
    mix.inputs[6].default_value = (0.86, 0.83, 0.78, 1)
    gray = node(nt, "ShaderNodeCombineColor")
    for i in range(3):
        link(nt, ramp.outputs[0], gray.inputs[i])
    link(nt, gray.outputs[0], mix.inputs[7])
    link(nt, mix.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.85
    bump = node(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    link(nt, n.outputs["Fac"], bump.inputs["Height"])
    link(nt, bump.outputs[0], b.inputs["Normal"])
    return m


def polished_concrete(name="polished_concrete"):
    m, nt, b = new_mat(name)
    d = os.path.join(TEX, "smooth_concrete_floor")
    co = world_coords(nt, 3.0)
    diff = img(nt, os.path.join(d, "diff.jpg"), co)
    hsv = node(nt, "ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.25
    hsv.inputs["Value"].default_value = 1.55
    link(nt, diff.outputs["Color"], hsv.inputs["Color"])
    link(nt, hsv.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.2
    b.inputs["Coat Weight"].default_value = 0.25
    return m


def oak(name="oak_floor"):
    """Wide white-oiled oak boards running along the room."""
    m, nt, b = new_mat(name)
    g = node(nt, "ShaderNodeNewGeometry")
    sep = node(nt, "ShaderNodeSeparateXYZ")
    link(nt, g.outputs["Position"], sep.inputs[0])
    board = math_n(nt, "FLOOR", math_n(nt, "DIVIDE", sep.outputs[1], 0.24))       # boards 24 cm wide, along x
    seam = math_n(nt, "SUBTRACT", 1.0, math_n(nt, "GREATER_THAN", math_n(nt, "FRACT", math_n(nt, "DIVIDE", sep.outputs[1], 0.24)), 0.985))
    w = node(nt, "ShaderNodeTexWave")
    w.wave_type = "BANDS"; w.bands_direction = "X"
    w.inputs["Scale"].default_value = 0.9; w.inputs["Distortion"].default_value = 6.0; w.inputs["Detail"].default_value = 4
    comb = node(nt, "ShaderNodeCombineXYZ")
    link(nt, sep.outputs[0], comb.inputs[0])
    link(nt, math_n(nt, "MULTIPLY", sep.outputs[1], 9.0), comb.inputs[1])
    link(nt, math_n(nt, "MULTIPLY", board, 3.7), comb.inputs[2])
    link(nt, comb.outputs[0], w.inputs["Vector"])
    tone = node(nt, "ShaderNodeMapRange")
    tone.inputs["To Min"].default_value = 0.86; tone.inputs["To Max"].default_value = 1.0
    link(nt, w.outputs["Fac"], tone.inputs["Value"])
    f = math_n(nt, "MULTIPLY", tone.outputs[0], math_n(nt, "ADD", math_n(nt, "MULTIPLY", seam, 0.35), 0.65))
    mix = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mix.inputs[0].default_value = 1.0
    mix.inputs[6].default_value = (0.62, 0.5, 0.37, 1)
    gray = node(nt, "ShaderNodeCombineColor")
    for i in range(3):
        link(nt, f, gray.inputs[i])
    link(nt, gray.outputs[0], mix.inputs[7])
    link(nt, mix.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.42
    return m


CONC = concrete()
CONC_D = concrete("concrete_ceiling", 0.92)
STONE = limestone()
TRAV = plain("travertine", (0.72, 0.64, 0.53), 0.45)
OAK = plain("frame_oak", (0.32, 0.22, 0.14), 0.5)
BRONZE = plain("frame_bronze", (0.16, 0.13, 0.10), 0.35, 0.8)
MAT = plain("mat_board", (0.86, 0.85, 0.82), 0.9)
PAPER = plain("paper", (0.83, 0.81, 0.76), 0.95)
PLASTER = plaster()
PCONC = polished_concrete()
OAKFLOOR = oak()
SHADOW = plain("shadow_gap", (0.02, 0.018, 0.016), 0.9)
BRONZE_LINING = plain("bronze_lining", (0.17, 0.13, 0.095), 0.46, 0.85)
MODEL = plain("model_white", (0.88, 0.87, 0.84), 0.75)
GLOW = light_emitter("sky_glow", (1.0, 0.97, 0.92), 9.0)
SLOTGLOW = light_emitter("slot_glow", (1.0, 0.93, 0.82), 14.0)

# ------------------------------------------------------------------ geometry

LINES = []          # [x0,y0,z0, x1,y1,z1, group, order]


def box(name, x0, x1, y0, y1, z0, z1, mat, lines=None, order=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    o = bpy.context.object
    o.name = name
    o.scale = (x1 - x0, y1 - y0, z1 - z0)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    if lines:
        box_lines(x0, x1, y0, y1, z0, z1, lines, order)
    return o


def seg(a, b, group, order):
    LINES.append([round(v, 4) for v in (*a, *b)] + [group, order])


def box_lines(x0, x1, y0, y1, z0, z1, group, order):
    for z in (z0, z1):
        seg((x0, y0, z), (x1, y0, z), group, order); seg((x1, y0, z), (x1, y1, z), group, order)
        seg((x1, y1, z), (x0, y1, z), group, order); seg((x0, y1, z), (x0, y0, z), group, order)
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        seg((x, y, z0), (x, y, z1), group, order)


def rect_lines(pts, group, order):
    for i in range(len(pts)):
        seg(pts[i], pts[(i + 1) % len(pts)], group, order)


def plane(name, x0, x1, y0, y1, z, mat, camera_visible=False):
    bpy.ops.mesh.primitive_plane_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, z))
    o = bpy.context.object
    o.name = name
    o.scale = (x1 - x0, y1 - y0, 1)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    o.visible_camera = camera_visible
    o.visible_shadow = False
    return o



# ======================================================================================================================
# PARALLAX museum, third design (owner's brief of 11 December 2026): monumental, white, four distinct places.
#   HALL         the Atrium of Light: 28 x 34 m, 18 m high; white lime plaster; a deep lantern of white baffles
#                over a 10 x 10 m opening; full-height light slits at the four corners; pale limestone floor.
#   ARCHITECTURE five parallel vaults (9.6 m span, crown 11.5 m) with light slits at their crowns, a light gap where
#                they stop short of the white gallery wall; 48 x 24 m; seven drawings in thin black frames.
#   CONCEPTS     a long white room whose north wall sweeps in one curve; a luminous ceiling of deep fins; oak floor.
#   ART          the wabi-sabi courtyard, open to the sky: white enclosure walls with a framed void, raked gravel,
#                moss, weathered stepping stones, monolithic masses rising from the ground, sculptures on cubic
#                plinths of varied heights, a shaded loggia holding the framed works.
# ======================================================================================================================
import random
random.seed(7)

def tint(m_fn, name, value, sat=None):
    m = m_fn(name)
    return m

def mesh_obj(name, verts, faces, mat, smooth=False, solidify=0.0):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    if solidify:
        md = o.modifiers.new("solid", "SOLIDIFY")
        md.thickness = solidify
        md.offset = 1.0
    return o


def white_plaster(name, value=1.0, dirt=0.0):
    """Refined white lime plaster: a soft cloud of trowel marks; optional weathering near the ground (outdoors)."""
    m, nt, b = new_mat(name)
    co = world_coords(nt, 1.0)
    n = node(nt, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 1.3
    n.inputs["Detail"].default_value = 7
    n.inputs["Roughness"].default_value = 0.55
    link(nt, co, n.inputs["Vector"])
    ramp = node(nt, "ShaderNodeMapRange")
    ramp.inputs["To Min"].default_value = 0.93
    ramp.inputs["To Max"].default_value = 1.0
    link(nt, n.outputs["Fac"], ramp.inputs["Value"])
    base = (0.86 * value, 0.85 * value, 0.82 * value)
    mix = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mix.inputs[0].default_value = 1.0
    mix.inputs[6].default_value = (*base, 1)
    gray = node(nt, "ShaderNodeCombineColor")
    for i in range(3):
        link(nt, ramp.outputs[0], gray.inputs[i])
    link(nt, gray.outputs[0], mix.inputs[7])
    out = mix.outputs[2]
    if dirt > 0:
        g = node(nt, "ShaderNodeNewGeometry")
        sep = node(nt, "ShaderNodeSeparateXYZ")
        link(nt, g.outputs["Position"], sep.inputs[0])
        streak = node(nt, "ShaderNodeTexNoise")
        streak.inputs["Scale"].default_value = 0.6
        streak.inputs["Detail"].default_value = 4
        mp = node(nt, "ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (2.5, 2.5, 0.25)      # vertical rain streaks
        link(nt, g.outputs["Position"], mp.inputs["Vector"])
        link(nt, mp.outputs[0], streak.inputs["Vector"])
        low = math_n(nt, "SUBTRACT", 1.0, math_n(nt, "MINIMUM", math_n(nt, "DIVIDE", sep.outputs[2], 1.6), 1.0))
        amt = math_n(nt, "MULTIPLY", math_n(nt, "ADD", math_n(nt, "MULTIPLY", low, 0.7), math_n(nt, "MULTIPLY", streak.outputs["Fac"], 0.5)), dirt)
        d = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
        link(nt, amt, d.inputs[0])
        link(nt, out, d.inputs[6])
        d.inputs[7].default_value = (0.72, 0.69, 0.63, 1)
        out = d.outputs[2]
    link(nt, out, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.88
    bump = node(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    link(nt, n.outputs["Fac"], bump.inputs["Height"])
    link(nt, bump.outputs[0], b.inputs["Normal"])
    return m


def textured_stone(name, tid, scale, value=1.0, sat=0.6, rough=(0.55, 0.9), bumpk=0.6):
    m, nt, b = new_mat(name)
    d = os.path.join(TEX, tid)
    co = world_coords(nt, scale)
    diff = img(nt, os.path.join(d, "diff.jpg"), co)
    hsv = node(nt, "ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = sat
    hsv.inputs["Value"].default_value = value
    link(nt, diff.outputs["Color"], hsv.inputs["Color"])
    link(nt, hsv.outputs["Color"], b.inputs["Base Color"])
    if os.path.exists(os.path.join(d, "rough.jpg")):
        r = img(nt, os.path.join(d, "rough.jpg"), co, False)
        rr = node(nt, "ShaderNodeMapRange")
        rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = rough
        link(nt, r.outputs["Color"], rr.inputs["Value"])
        link(nt, rr.outputs[0], b.inputs["Roughness"])
    if os.path.exists(os.path.join(d, "nor.jpg")):
        nimg = img(nt, os.path.join(d, "nor.jpg"), co, False)
        nm = node(nt, "ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = bumpk
        link(nt, nimg.outputs["Color"], nm.inputs["Color"])
        link(nt, nm.outputs[0], b.inputs["Normal"])
    return m


def gravel(name="raked_gravel"):
    """Fine pale granite gravel raked in long parallel lines (y), with grain."""
    m, nt, b = new_mat(name)
    g = node(nt, "ShaderNodeNewGeometry")
    w = node(nt, "ShaderNodeTexWave")
    w.wave_type = "BANDS"; w.bands_direction = "Y"
    w.inputs["Scale"].default_value = 9.0; w.inputs["Distortion"].default_value = 0.35; w.inputs["Detail"].default_value = 1
    link(nt, g.outputs["Position"], w.inputs["Vector"])
    v = node(nt, "ShaderNodeTexVoronoi")
    v.inputs["Scale"].default_value = 160.0
    link(nt, g.outputs["Position"], v.inputs["Vector"])
    grain = node(nt, "ShaderNodeMapRange")
    grain.inputs["To Min"].default_value = 0.82; grain.inputs["To Max"].default_value = 1.0
    link(nt, v.outputs["Distance"], grain.inputs["Value"])
    col = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    col.inputs[0].default_value = 1.0
    col.inputs[6].default_value = (0.66, 0.645, 0.61, 1)
    gray = node(nt, "ShaderNodeCombineColor")
    f = math_n(nt, "MULTIPLY", grain.outputs[0], math_n(nt, "ADD", math_n(nt, "MULTIPLY", w.outputs["Fac"], 0.12), 0.88))
    for i in range(3):
        link(nt, f, gray.inputs[i])
    link(nt, gray.outputs[0], col.inputs[7])
    link(nt, col.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.95
    bump = node(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.9
    bump.inputs["Distance"].default_value = 0.05
    hsum = math_n(nt, "ADD", math_n(nt, "MULTIPLY", w.outputs["Fac"], 0.7), math_n(nt, "MULTIPLY", v.outputs["Distance"], 0.6))
    link(nt, hsum, bump.inputs["Height"])
    link(nt, bump.outputs[0], b.inputs["Normal"])
    return m


def moss(name="moss"):
    m, nt, b = new_mat(name)
    g = node(nt, "ShaderNodeNewGeometry")
    n = node(nt, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 9.0; n.inputs["Detail"].default_value = 8
    link(nt, g.outputs["Position"], n.inputs["Vector"])
    cr = node(nt, "ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (0.03, 0.06, 0.015, 1)
    cr.color_ramp.elements[1].color = (0.10, 0.16, 0.04, 1)
    link(nt, n.outputs["Fac"], cr.inputs["Fac"])
    link(nt, cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.95
    try:
        b.inputs["Sheen Weight"].default_value = 0.15
    except KeyError:
        pass
    bump = node(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.8
    link(nt, n.outputs["Fac"], bump.inputs["Height"])
    link(nt, bump.outputs[0], b.inputs["Normal"])
    return m


def bronze_patina(name="bronze_patina"):
    m, nt, b = new_mat(name)
    g = node(nt, "ShaderNodeNewGeometry")
    n = node(nt, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 3.0; n.inputs["Detail"].default_value = 8
    link(nt, g.outputs["Position"], n.inputs["Vector"])
    cr = node(nt, "ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (0.16, 0.10, 0.06, 1)
    cr.color_ramp.elements[1].color = (0.24, 0.27, 0.20, 1)
    link(nt, n.outputs["Fac"], cr.inputs["Fac"])
    link(nt, cr.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Metallic"].default_value = 0.75
    b.inputs["Roughness"].default_value = 0.42
    return m


PLAST = white_plaster("hall_plaster", 1.0)
PLAST_OUT = white_plaster("court_plaster", 1.0, dirt=0.55)
STONE_L = textured_stone("pale_limestone", "marble_01", 3.4, value=1.18, sat=0.45, rough=(0.2, 0.42), bumpk=0.25)
WEATHERED = textured_stone("weathered_stone", "cliff_side", 1.6, value=1.25, sat=0.12, rough=(0.65, 0.95), bumpk=0.9)
MASS_STONE = textured_stone("mass_stone", "cliff_side", 3.2, value=1.15, sat=0.1, rough=(0.6, 0.95), bumpk=1.1)
MASS_CONC = textured_stone("mass_concrete", "concrete_slab_wall", 2.4, value=1.0, sat=0.25, rough=(0.6, 0.95), bumpk=0.6)
BASALT = plain("basalt", (0.035, 0.034, 0.033), 0.55)
GRAVEL = gravel()
MOSS = moss()
BRONZE_P = bronze_patina()
FRAME_BLACK = plain("frame_black", (0.012, 0.012, 0.013), 0.32)
MAT_WHITE = plain("mat_white", (0.88, 0.875, 0.86), 0.9)
LUMINOUS = light_emitter("luminous_ceiling", (1.0, 0.985, 0.96), 2.6)

T = 1.0                                     # wall thickness
HX, HY, HZ = 14.0, 17.0, 18.0               # hall half-width, half-depth, height
PN = (3.0, 11.0)                            # north portal half-width, height
PSY, PSH = (0.0, 6.0), 10.0                 # side portals: y0, y1, height
AX, AY0, AY1 = 24.0, 18.0, 42.0             # architecture gallery: half-width, south face, frame wall
SPR, RISE, NV = 7.0, 4.5, 5                 # vault springing, rise, count
CX0, CX1, CY0, CY1, CH = 15.0, 47.0, -8.0, 14.0, 9.0      # concepts room
KX0, KX1, KY0, KY1 = -61.0, -15.0, -14.0, 16.0            # courtyard
SLIT = 0.6                                  # corner light slits


def gap_strip(name, x0, x1, y0, y1):
    box(name, x0, x1, y0, y1, 0.0, 0.035, plain("shadow_gap", (0.02, 0.018, 0.016), 0.9) if "shadow_gap" not in bpy.data.materials else bpy.data.materials["shadow_gap"])

# ---------------------------------------------------------------- HALL
box("hall_floor", -HX - T, HX + T, -HY - T, HY + T, -0.3, 0.0, STONE_L)
# walls stop short of the corners: four full-height slits of sky
box("hall_wall_s", -HX + SLIT, HX - SLIT, -HY - T, -HY, 0, HZ, PLAST)
box("hall_wall_n_l", -HX + SLIT, -PN[0], HY, HY + T, 0, HZ, PLAST)
box("hall_wall_n_r", PN[0], HX - SLIT, HY, HY + T, 0, HZ, PLAST)
box("hall_wall_n_top", -PN[0], PN[0], HY, HY + T, PN[1], HZ, PLAST)
for sx, nm in ((-1, "w"), (1, "e")):
    x0, x1 = (-HX - T, -HX) if sx < 0 else (HX, HX + T)
    box(f"hall_wall_{nm}_s", x0, x1, -HY + SLIT, PSY[0], 0, HZ, PLAST)
    box(f"hall_wall_{nm}_n", x0, x1, PSY[1], HY - SLIT, 0, HZ, PLAST)
    box(f"hall_wall_{nm}_top", x0, x1, PSY[0], PSY[1], PSH, HZ, PLAST)
# ceiling with the lantern opening
LX, LY0, LY1 = 6.0, 6.5, 15.8                 # the lantern near the north wall: its striped sun paints the main wall
for nm, (x0, x1, y0, y1) in {"s": (-HX - T, HX + T, -HY - T, LY0), "n": (-HX - T, HX + T, LY1, HY + T),
                             "w": (-HX - T, -LX, LY0, LY1), "e": (LX, HX + T, LY0, LY1)}.items():
    box(f"hall_ceiling_{nm}", x0, x1, y0, y1, HZ, HZ + 0.9, PLAST)
for nm, (x0, x1, y0, y1) in {"s": (-LX - 0.4, LX + 0.4, LY0 - 0.4, LY0), "n": (-LX - 0.4, LX + 0.4, LY1, LY1 + 0.4),
                             "w": (-LX - 0.4, -LX, LY0, LY1), "e": (LX, LX + 0.4, LY0, LY1)}.items():
    box(f"lantern_wall_{nm}", x0, x1, y0, y1, HZ + 0.9, HZ + 4.6, PLAST)
FINS = [LY0 + 0.55 + 0.9 * i for i in range(12) if LY0 + 0.55 + 0.9 * i < LY1 - 0.3]
for i, fy in enumerate(FINS):
    box(f"lantern_fin_{i}", -LX, LX, fy - 0.05, fy + 0.05, HZ + 1.2, HZ + 4.2, PLAST)
plane("glow_lantern", -LX, LX, LY0, LY1, HZ + 5.0, GLOW)
# wall bases: shadow gaps
g = 0.004
gap_strip("gap_s", -HX + SLIT, HX - SLIT, -HY, -HY + g)
gap_strip("gap_n_l", -HX + SLIT, -PN[0], HY - g, HY)
gap_strip("gap_n_r", PN[0], HX - SLIT, HY - g, HY)
for sx in (-1, 1):
    xx = (-HX, -HX + g) if sx < 0 else (HX - g, HX)
    gap_strip(f"gap_{sx}_s", xx[0], xx[1], -HY + SLIT, PSY[0])
    gap_strip(f"gap_{sx}_n", xx[0], xx[1], PSY[1], HY - SLIT)
# one long travertine bench beneath the lantern
TRAV2 = plain("travertine_bench", (0.80, 0.74, 0.64), 0.5)
box("hall_bench", -3.2, 3.2, -1.4, -0.6, 0, 0.46, TRAV2)

# ---------------------------------------------------------------- ARCHITECTURE: five vaults
box("arch_floor", -AX - T, AX + T, AY0, AY1 + T, -0.3, 0.0, polished_concrete("arch_floor_pc"))
box("arch_wall_n", -AX - T, AX + T, AY1, AY1 + T, 0, SPR + RISE + 1.2, PLAST)
box("arch_wall_w", -AX - T, -AX, AY0, AY1 + T, 0, SPR + 0.6, PLAST)
box("arch_wall_e", AX, AX + T, AY0, AY1 + T, 0, SPR + 0.6, PLAST)
box("arch_wall_s_l", -AX - T, -HX - T, AY0 - T, AY0, 0, SPR + RISE + 1.2, PLAST)
box("arch_wall_s_r", HX + T, AX + T, AY0 - T, AY0, 0, SPR + RISE + 1.2, PLAST)
VW = 2 * AX / NV
VAULT_PROFILES = []
VY0, VY1 = AY0, AY1 - 0.8                   # a light gap where the vaults stop short of the gallery wall
for k in range(NV):
    x0 = -AX + k * VW
    pts = []
    N = 28
    slit = 0.45 / VW                        # half-width of the crown slit, as a fraction of the span
    for side in (0, 1):
        verts, faces = [], []
        ts = [i / N * (0.5 - slit) for i in range(N + 1)] if side == 0 else [0.5 + slit + i / N * (0.5 - slit) for i in range(N + 1)]
        prof = []
        for t in ts:
            u = 2 * t - 1
            z = SPR + RISE * (1 - u * u) ** 0.62          # a profile between ellipse and cycloid
            prof.append((x0 + t * VW, z))
        for (x, z) in prof:
            verts.append((x, VY0, z)); verts.append((x, VY1, z))
        for i in range(len(prof) - 1):
            a = 2 * i
            faces.append((a, a + 2, a + 3, a + 1))
        mesh_obj(f"vault_{k}_{side}", verts, faces, PLAST, smooth=True, solidify=0.22)
        VAULT_PROFILES.append(prof)
    # a concrete channel between vaults, where they spring
    if k > 0:
        box(f"vault_channel_{k}", x0 - 0.35, x0 + 0.35, VY0, VY1, SPR - 0.5, SPR, PLAST)
    plane(f"glow_vault_{k}", x0 + VW / 2 - 0.45, x0 + VW / 2 + 0.45, VY0, VY1, SPR + RISE + 1.0, GLOW)
plane("glow_arch_gap", -AX, AX, VY1, AY1, SPR + RISE + 1.0, light_emitter("gap_glow", (1.0, 0.97, 0.92), 12.0))
box("arch_roof", -AX - T, AX + T, AY0 - T, AY1 + T, SPR + RISE + 1.2, SPR + RISE + 1.5, PLAST) if False else None

# ---------------------------------------------------------------- CONCEPTS & HOUSES: the curved room
OAKF = oak("concepts_oak")
box("concepts_floor", CX0, CX1 + T, CY0 - T, CY1 + T, -0.3, 0.0, OAKF)
box("concepts_wall_s", CX0, CX1 + T, CY0 - T, CY0, 0, CH, PLAST)
box("concepts_wall_e", CX1, CX1 + T, CY0 - T, CY1 + T, 0, CH, PLAST)
curve = []
NC = 64
for i in range(NC + 1):
    x = CX0 + (CX1 - CX0) * i / NC
    y = CY1 - 3.8 * math.sin(math.pi * (x - CX0) / (CX1 - CX0))
    curve.append((x, y))
verts, faces = [], []
for (x, y) in curve:
    verts += [(x, y, 0), (x, y, CH)]
for i in range(NC):
    a = 2 * i
    faces.append((a, a + 2, a + 3, a + 1))
cw = mesh_obj("concepts_curved_wall", verts, faces, PLAST, smooth=True, solidify=-0.6)
# luminous ceiling: deep white fins over a lit diffuser
FINZ = (CH - 1.25, CH)
xx = CX0 + 0.8
i = 0
while xx < CX1:
    box(f"cfin_x_{i}", xx - 0.04, xx + 0.04, CY0, CY1, FINZ[0], FINZ[1], PLAST); xx += 1.6; i += 1
yy = CY0 + 0.8
i = 0
while yy < CY1:
    box(f"cfin_y_{i}", CX0, CX1, yy - 0.04, yy + 0.04, FINZ[0], FINZ[1], PLAST); yy += 1.6; i += 1
lum = plane("concepts_luminous", CX0, CX1, CY0, CY1, CH + 0.05, LUMINOUS, camera_visible=True)
lum.visible_shadow = False
box("concepts_roof", CX0, CX1 + T, CY0 - T, CY1 + T, CH + 0.3, CH + 0.6, PLAST)
# houses as white massing models on a long oak table
tx0, tx1, ty0, ty1 = 32.0, 33.4, -5.0, 1.8
box("model_table", tx0, tx1, ty0, ty1, 0.86, 0.9, OAKF)
for k, (lx, ly) in enumerate(((tx0 + 0.15, ty0 + 0.2), (tx1 - 0.15, ty0 + 0.2), (tx0 + 0.15, ty1 - 0.2), (tx1 - 0.15, ty1 - 0.2))):
    box(f"model_leg_{k}", lx - 0.03, lx + 0.03, ly - 0.03, ly + 0.03, 0, 0.86, FRAME_BLACK)
MODELW = plain("model_white", (0.88, 0.87, 0.84), 0.75)
for k, (cy, w, d, h) in enumerate(((ty0 + 0.8, 0.6, 0.42, 0.2), (ty0 + 2.0, 0.42, 0.66, 0.34), (ty0 + 3.3, 0.7, 0.38, 0.15), (ty0 + 4.6, 0.5, 0.55, 0.28), (ty0 + 5.9, 0.62, 0.4, 0.22))):
    cx = (tx0 + tx1) / 2 + (0.08 if k % 2 else -0.08)
    box(f"model_{k}", cx - w / 2, cx + w / 2, cy - d / 2, cy + d / 2, 0.9, 0.9 + h, MODELW)
    box(f"model_{k}_b", cx - w / 2 + 0.06, cx + w / 2 - 0.22, cy - d / 2 - 0.14, cy - d / 2, 0.9, 0.9 + h * 0.5, MODELW)

# ---------------------------------------------------------------- ART: the wabi-sabi courtyard (open to the sky)
box("court_ground", KX0 - T, KX1, KY0 - T, KY1 + T, -0.3, 0.0, GRAVEL)
VOID = (-0.5, 7.5, 6.6, 10.2)               # the framed void in the far wall: y0, y1, z0, z1
box("court_wall_w_s", KX0 - T, KX0, KY0 - T, VOID[0], 0, 12.5, PLAST_OUT)
box("court_wall_w_n", KX0 - T, KX0, VOID[1], KY1 + T, 0, 12.5, PLAST_OUT)
box("court_wall_w_lo", KX0 - T, KX0, VOID[0], VOID[1], 0, VOID[2], PLAST_OUT)
box("court_wall_w_hi", KX0 - T, KX0, VOID[0], VOID[1], VOID[3], 12.5, PLAST_OUT)
box("court_wall_n", KX0 - T, KX1, KY1, KY1 + T, 0, 12.5, PLAST_OUT)
box("court_wall_s", KX0 - T, KX1, KY0 - T, KY0, 0, 3.6, PLAST_OUT)          # low: the sun reaches the gravel
# the courtyard side of the hall's west wall, weathered too
box("court_lining_s", KX1 - 0.02, KX1, KY0, PSY[0], 0, HZ, PLAST_OUT)
box("court_lining_n", KX1 - 0.02, KX1, PSY[1], KY1, 0, HZ, PLAST_OUT)
# the loggia: a deep white canopy on slender columns along the far wall, sheltering the framed works
LG = (KX0, KX0 + 4.6, -12.0, 14.0, 4.6)     # x0, x1, y0, y1, height
box("loggia_roof", LG[0], LG[1], LG[2], LG[3], LG[4], LG[4] + 0.42, PLAST_OUT)
yc = LG[2] + 1.0
while yc < LG[3] - 0.5:
    box(f"loggia_col_{int(yc * 10)}", LG[1] - 0.42, LG[1] - 0.12, yc - 0.15, yc + 0.15, 0, LG[4], PLAST_OUT)
    yc += 3.25
box("loggia_floor", LG[0], LG[1], LG[2], LG[3], -0.02, 0.12, WEATHERED)
# stepping stones from the portal toward the loggia
x = KX1 - 1.2
k = 0
while x > LG[1] + 0.6:
    w, d = 0.72 + random.uniform(-0.08, 0.1), 1.25 + random.uniform(-0.12, 0.15)
    y = 3.0 + 0.45 * math.sin(k * 0.9) + random.uniform(-0.12, 0.12)
    o = box(f"step_{k}", x - w / 2, x + w / 2, y - d / 2, y + d / 2, -0.05, 0.05, WEATHERED)
    o.rotation_euler[2] = random.uniform(-0.06, 0.06)
    x -= w + 0.42 + random.uniform(-0.05, 0.08)
    k += 1
# monolithic masses rising from the ground (a composed field, varied heights)
MASSES = [(-33.0, -8.0, 2.6, 2.6, 6.4, MASS_CONC), (-28.0, -5.4, 1.4, 1.4, 3.0, MASS_STONE), (-41.5, 10.2, 3.8, 1.9, 1.5, MASS_STONE),
          (-48.0, -6.0, 1.2, 1.2, 4.8, BASALT), (-37.5, -1.6, 2.2, 2.2, 0.55, MASS_STONE), (-53.0, 9.8, 1.9, 3.2, 2.7, MASS_CONC),
          (-22.5, 12.2, 1.1, 1.1, 2.3, MASS_CONC)]
for i, (cx, cy, w, d, h, m) in enumerate(MASSES):
    box(f"mass_{i}", cx - w / 2, cx + w / 2, cy - d / 2, cy + d / 2, -0.1, h, m)
# sculptures on cubic plinths of varied heights
PLINTH = white_plaster("plinth_plaster", 0.97, dirt=0.3)
SCULPT = []
def plinth(i, cx, cy, s, h):
    box(f"plinth_{i}", cx - s / 2, cx + s / 2, cy - s / 2, cy + s / 2, 0, h, PLINTH)
    SCULPT.append((cx, cy, s, h))
    return h
h = plinth(0, -23.5, 7.2, 1.4, 0.45)
bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.55, location=(-23.5, 7.2, h + 0.48))
o = bpy.context.object; o.scale = (1.0, 0.82, 0.86); o.name = "sculpt_ovoid"
tex = bpy.data.textures.new("ovoid_noise", "CLOUDS"); tex.noise_scale = 0.35
md = o.modifiers.new("disp", "DISPLACE"); md.texture = tex; md.strength = 0.06
md2 = o.modifiers.new("sub", "SUBSURF"); md2.levels = 1; md2.render_levels = 2
o.data.materials.append(WEATHERED)
for p in o.data.polygons: p.use_smooth = True
h = plinth(1, -28.5, -0.8, 1.0, 1.15)
bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.42, location=(-28.5, -0.8, h + 0.42))
o = bpy.context.object; o.name = "sculpt_sphere"; o.data.materials.append(BRONZE_P)
for p in o.data.polygons: p.use_smooth = True
h = plinth(2, -43.5, 4.6, 1.25, 0.85)
for j, (sw, sh, rot) in enumerate(((0.95, 0.16, 0.0), (0.8, 0.14, 0.35), (0.62, 0.15, -0.2), (0.46, 0.13, 0.6))):
    o = box(f"sculpt_stack_{j}", -43.5 - sw / 2, -43.5 + sw / 2, 4.6 - sw * 0.35, 4.6 + sw * 0.35, h, h + sh, MASS_STONE)
    o.rotation_euler[2] = rot
    h += sh
h = plinth(3, -50.0, -7.8, 1.6, 1.45)
bpy.ops.mesh.primitive_cube_add(size=0.8, location=(-50.0, -7.8, h + 0.8 * 0.866))
o = bpy.context.object; o.name = "sculpt_cube_on_corner"
o.rotation_euler = (math.radians(45), math.radians(35.264), 0)
o.data.materials.append(BASALT)
# moss islands around the masses and stones
for i, (cx, cy, rx, ry) in enumerate(((-31.5, -6.0, 2.8, 1.6), (-41.5, 8.5, 2.2, 1.3), (-25.0, 9.0, 1.6, 1.1), (-48.0, -4.6, 1.8, 1.4), (-55.0, 7.6, 1.6, 1.8), (-34.0, 1.2, 1.1, 0.8))):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=16, radius=1.0, location=(cx, cy, -0.02))
    o = bpy.context.object; o.name = f"moss_{i}"; o.scale = (rx, ry, 0.32)
    o.modifiers.new("sub", "SUBSURF").levels = 1
    o.data.materials.append(MOSS)
    for p in o.data.polygons: p.use_smooth = True
# cloud-pruned shrubs (niwaki): clustered clouds of dense foliage on short dark stems
FOLIAGE = moss("niwaki_foliage")
for i, (cx, cy, sz) in enumerate(((-26.0, 13.0, 1.0), (-45.5, 13.2, 1.25), (-57.5, -10.5, 1.1))):
    box(f"niwaki_stem_{i}", cx - 0.06, cx + 0.06, cy - 0.06, cy + 0.06, 0, 1.0 * sz, BASALT)
    for j, (ox, oy, oz, r) in enumerate(((0, 0, 1.25, 0.62), (0.55, 0.2, 0.95, 0.42), (-0.5, -0.25, 1.0, 0.45), (0.1, -0.45, 1.6, 0.36), (-0.2, 0.5, 1.55, 0.34))):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=r * sz, location=(cx + ox * sz, cy + oy * sz, oz * sz))
        o = bpy.context.object; o.name = f"niwaki_{i}_{j}"; o.scale = (1.0, 1.0, 0.72)
        tx = bpy.data.textures.new(f"leafnoise_{i}_{j}", "CLOUDS"); tx.noise_scale = 0.12
        md = o.modifiers.new("disp", "DISPLACE"); md.texture = tx; md.strength = 0.07 * sz
        o.data.materials.append(FOLIAGE)
        for p in o.data.polygons: p.use_smooth = True

# a restrained strip of grasses along the low south wall
GRASS = plain("grass_blade", (0.32, 0.36, 0.16), 0.7)
try:
    bpy.ops.mesh.primitive_plane_add(size=1, location=((KX0 + KX1) / 2, KY0 + 0.9, 0.0))
    gp = bpy.context.object; gp.name = "grass_bed"; gp.scale = ((KX1 - KX0) * 0.7, 1.2, 1)
    bpy.ops.object.transform_apply(scale=True)
    gp.data.materials.append(MOSS)
    ps = gp.modifiers.new("grass", "PARTICLE_SYSTEM").particle_system
    st = ps.settings
    st.type = "HAIR"; st.count = 9000; st.hair_length = 0.42; st.use_advanced_hair = True
    st.child_type = "INTERPOLATED"
    for k_, v_ in (("child_nbr", 3), ("child_percent", 3), ("rendered_child_count", 6)):
        if hasattr(st, k_): setattr(st, k_, v_)
    st.root_radius = 0.004; st.tip_radius = 0.0005
    st.brownian_factor = 0.08; st.factor_random = 0.25
    gp.data.materials.append(GRASS); st.material = 2
except Exception as e:
    print("[grass skipped]", e)

# ---------------------------------------------------------------- frames (thin black, white mat, the drawing's own proportions)
PROJECTS = json.load(open(os.path.join(os.path.dirname(__file__), "museum_frames.json")))
FRAMES = []


def frame(fid, cx, cz, w, h, wall, depth=0.034, border=0.022, mat_frac=0.075):
    axis, sign, val = wall
    mat_w = max(0.08, mat_frac * max(w, h))
    W, H = w + 2 * (mat_w + border), h + 2 * (mat_w + border)
    def put(name, a0, a1, z0, z1, d0, d1, m):
        n0, n1 = sorted((val + sign * d0, val + sign * d1))
        if axis == "y":
            return box(name, cx + a0, cx + a1, n0, n1, cz + z0, cz + z1, m)
        return box(name, n0, n1, cx + a0, cx + a1, cz + z0, cz + z1, m)
    for nm, (a0, a1, z0, z1) in {"t": (-W / 2, W / 2, H / 2 - border, H / 2), "b": (-W / 2, W / 2, -H / 2, -H / 2 + border),
                                 "l": (-W / 2, -W / 2 + border, -H / 2, H / 2), "r": (W / 2 - border, W / 2, -H / 2, H / 2)}.items():
        put(f"{fid}_frame_{nm}", a0, a1, z0, z1, 0.0, depth, FRAME_BLACK)
    put(f"{fid}_mat", -W / 2 + border, W / 2 - border, -H / 2 + border, H / 2 - border, 0.0, depth * 0.45, MAT_WHITE)
    put(f"{fid}_paper", -w / 2, w / 2, -h / 2, h / 2, 0.0, depth * 0.45 + 0.002, plain("paper", (0.83, 0.81, 0.76), 0.95) if "paper" not in bpy.data.materials else bpy.data.materials["paper"])
    d = depth * 0.45 + 0.003
    if axis == "y":
        q = [(cx - w / 2, val + sign * d, cz - h / 2), (cx + w / 2, val + sign * d, cz - h / 2),
             (cx + w / 2, val + sign * d, cz + h / 2), (cx - w / 2, val + sign * d, cz + h / 2)]
        o = [(cx - W / 2, val + sign * depth, cz - H / 2), (cx + W / 2, val + sign * depth, cz - H / 2),
             (cx + W / 2, val + sign * depth, cz + H / 2), (cx - W / 2, val + sign * depth, cz + H / 2)]
    else:
        q = [(val + sign * d, cx - w / 2, cz - h / 2), (val + sign * d, cx + w / 2, cz - h / 2),
             (val + sign * d, cx + w / 2, cz + h / 2), (val + sign * d, cx - w / 2, cz + h / 2)]
        o = [(val + sign * depth, cx - W / 2, cz - H / 2), (val + sign * depth, cx + W / 2, cz - H / 2),
             (val + sign * depth, cx + W / 2, cz + H / 2), (val + sign * depth, cx - W / 2, cz + H / 2)]
    FRAMES.append({"id": fid, "picture": [[round(c, 4) for c in p] for p in q], "outer": [[round(c, 4) for c in p] for p in o],
                   "w": w, "h": h, "centre": [round(c, 4) for c in ((q[0][0] + q[2][0]) / 2, (q[0][1] + q[2][1]) / 2, cz)]})
    rect_lines(o, "frames", 6)


def hang(items, span, area, hmax, wmax, gap_min):
    dims = []
    for it in items:
        a = it["aspect"]
        w, h = math.sqrt(area * a), math.sqrt(area / a)
        if h > hmax:
            h, w = hmax, hmax * a
        if w > wmax:
            w, h = wmax, wmax / a
        dims.append((w, h))
    outer = [w + 2 * (max(0.08, 0.075 * max(w, h)) + 0.022) for w, h in dims]
    gap = max(gap_min, (span - sum(outer)) / (len(items) + 1))
    total = sum(outer) + gap * (len(items) - 1)
    x = -total / 2
    centres = []
    for ow in outer:
        centres.append(x + ow / 2)
        x += ow + gap
    return dims, centres


arch_items = PROJECTS["architecture"]
dims, cxs = hang(arch_items, 2 * AX - 5.0, 6.0, 4.2, 5.0, 1.4)
CENTRE_Z = 2.45
for it, (w, h), cx in zip(arch_items, dims, cxs):
    frame(it["id"], cx, max(CENTRE_Z, h / 2 + 0.75), w, h, ("y", -1, AY1))
# Art: under the loggia, on the far wall (facing +x)
items = PROJECTS["art"]
dims, cys = hang(items, LG[3] - LG[2] - 4.0, 2.4, 2.2, 3.0, 2.0)
for it, (w, h), cy in zip(items, dims, cys):
    frame(it["id"], 3.0 + cy, 2.15, w, h, ("x", 1, KX0))
# Concepts & Houses: on the far east wall (facing -x); +y is to the visitor's left looking east
items = PROJECTS["vision"]
dims, cys = hang(items, CY1 - CY0 - 5.0, 3.0, 2.4, 3.4, 2.0)
for it, (w, h), cy in zip(items, dims, cys):
    frame(it["id"], (CY0 + CY1) / 2 - cy, 2.3, w, h, ("x", -1, CX1))

# ---------------------------------------------------------------- architectural lines (the site draws these in space)
seg((-HX + SLIT, HY, 0), (HX - SLIT, HY, 0), "first", 0)
rect_lines([(-HX, -HY, 0), (HX, -HY, 0), (HX, HY, 0), (-HX, HY, 0)], "floor", 1)
for xs, ys in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
    for dx, dy in ((xs * (HX - SLIT), ys * HY), (xs * HX, ys * (HY - SLIT))):
        seg((dx, dy, 0), (dx, dy, HZ), "corners", 2)
rect_lines([(-HX, -HY, HZ), (HX, -HY, HZ), (HX, HY, HZ), (-HX, HY, HZ)], "ceiling", 3)
rect_lines([(-LX, LY0, HZ), (LX, LY0, HZ), (LX, LY1, HZ), (-LX, LY1, HZ)], "lantern", 3)
for fy in FINS[::2]:
    seg((-LX, fy, HZ + 1.2), (LX, fy, HZ + 1.2), "lantern", 5)
for yy in (HY, HY + T):
    rect_lines([(-PN[0], yy, 0), (PN[0], yy, 0), (PN[0], yy, PN[1]), (-PN[0], yy, PN[1])], "portals", 4)
for x in (-PN[0], PN[0]):
    for z in (0, PN[1]):
        seg((x, HY, z), (x, HY + T, z), "portals", 4)
for sx in (-1, 1):
    for xx in ((-HX, -HX - T) if sx < 0 else (HX, HX + T)):
        rect_lines([(xx, PSY[0], 0), (xx, PSY[1], 0), (xx, PSY[1], PSH), (xx, PSY[0], PSH)], "portals", 4)
box_lines(-3.2, 3.2, -1.4, -0.6, 0, 0.46, "bench", 5)
for prof in VAULT_PROFILES:                 # the vaults' profiles where they meet the gallery wall
    for (x0, z0), (x1, z1) in zip(prof[::4], prof[4::4]):
        seg((x0, VY1, z0), (x1, VY1, z1), "vaults", 5)
seg((-AX, AY1, 0), (AX, AY1, 0), "wing", 5)

# ---------------------------------------------------------------- light
w = bpy.data.worlds.new("sky")
sc.world = w
w.use_nodes = True
wn = w.node_tree
bg = wn.nodes["Background"]
tc = node(wn, "ShaderNodeTexCoord")
sep = node(wn, "ShaderNodeSeparateXYZ")
link(wn, tc.outputs["Generated"], sep.inputs[0])
ramp = node(wn, "ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.5
ramp.color_ramp.elements[0].color = (0.95, 0.94, 0.92, 1)
ramp.color_ramp.elements[1].position = 1.0
ramp.color_ramp.elements[1].color = (0.26, 0.47, 0.90, 1)
mapz = node(wn, "ShaderNodeMapRange")
mapz.inputs["From Min"].default_value = -1.0
link(wn, sep.outputs[2], mapz.inputs["Value"])
link(wn, mapz.outputs[0], ramp.inputs["Fac"])
link(wn, ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.35

sun_d = Vector((-0.36, 0.72, -0.60)).normalized()      # from the south-south-east, about 37 degrees high
bpy.ops.object.light_add(type="SUN")
sun = bpy.context.object
sun.data.energy = 8.0
sun.data.angle = math.radians(0.55)
sun.data.color = (1.0, 0.93, 0.83)
sun.rotation_euler = sun_d.to_track_quat("-Z", "Y").to_euler()

sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"

# ---------------------------------------------------------------- cameras
def look(cam_loc, target):
    d = (Vector(target) - Vector(cam_loc)).normalized()
    return d.to_track_quat("-Z", "Y").to_euler()


EYE = 1.65
CAMS = {
    "hero": dict(loc=(0, -HY + 1.6, EYE), target=(0, HY, 6.6), vfov=54, exposure=0.7),
    "arch": dict(loc=(0, AY0 + 1.2, EYE), target=(0, AY1, 3.7), vfov=54, exposure=0.3),
    "art": dict(loc=(KX1 - 1.2, 3.0, EYE), target=(KX0, 3.0, 3.6), vfov=54, exposure=-0.3),
    "vision": dict(loc=(CX0 + 1.2, 3.0, EYE), target=(CX1, 3.0, 3.1), vfov=54, exposure=0.25),
}
for f in FRAMES:
    if any(f["id"] == it["id"] for it in arch_items):
        c = f["centre"]
        fw, fh = abs(f["outer"][1][0] - f["outer"][0][0]), abs(f["outer"][2][2] - f["outer"][1][2])
        dist = max(fh / 0.62, fw / (0.62 * 16 / 9)) / (2 * math.tan(math.radians(40) / 2))
        CAMS["close_" + f["id"]] = dict(loc=(c[0], AY1 - max(4.0, dist), EYE), target=(c[0], AY1, EYE + (c[2] - EYE) * 0.85), vfov=40, exposure=0.3)

# routes for the site: waypoints between the places (Blender coordinates)
def wp(loc, target, vfov):
    return {"loc": list(loc), "target": list(target), "vfov": vfov}
ROUTES = {
    "pavilion>architecture": [wp((0, 2.0, EYE), (0, AY1, 4.2), 54), wp((0, HY + 0.5, EYE), (0, AY1, 3.8), 54)],
    "architecture>pavilion": [wp((0, HY + 0.5, EYE), (0, AY1, 3.8), 54), wp((0, 2.0, EYE), (0, AY1, 6.0), 54)],
    "pavilion>art": [wp((-3.0, -5.0, EYE), (-45, 4.0, 3.4), 54), wp((-HX + 1.5, 3.0, EYE), (KX0, 3.0, 3.6), 54)],
    "art>pavilion": [wp((-HX + 1.5, 3.0, EYE), (KX0, 3.0, 3.6), 54), wp((-3.0, -6.0, EYE), (0, HY, 6.0), 54)],
    "pavilion>vision": [wp((3.0, -5.0, EYE), (45, 4.0, 3.2), 54), wp((HX - 1.5, 3.0, EYE), (CX1, 3.0, 3.1), 54)],
    "vision>pavilion": [wp((HX - 1.5, 3.0, EYE), (CX1, 3.0, 3.1), 54), wp((3.0, -6.0, EYE), (0, HY, 6.0), 54)],
}

bpy.ops.object.camera_add()
cam = bpy.context.object
sc.camera = cam
cam.data.sensor_fit = "VERTICAL"
cam.data.clip_start = 0.05
cam.data.clip_end = 400

depth_mat = bpy.data.materials.new("depth")
depth_mat.use_nodes = True
nt = depth_mat.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
cd = node(nt, "ShaderNodeCameraData")
em = node(nt, "ShaderNodeEmission")
link(nt, math_n(nt, "DIVIDE", cd.outputs["View Z Depth"], DEPTH_RANGE), em.inputs["Strength"])
em.inputs["Color"].default_value = (1, 1, 1, 1)
mo = node(nt, "ShaderNodeOutputMaterial")
link(nt, em.outputs[0], mo.inputs["Surface"])

glows = [o for o in bpy.data.objects if o.name.startswith("glow")]
meta = {"cameras": {}, "frames": FRAMES, "lines": LINES, "depth_range": DEPTH_RANGE, "res": list(RES),
        "sun_dir": list(sun_d), "units": "metres, z up, y north (Blender); three.js = (x, z, -y)",
        "rooms": {"pavilion": [-HX, HX, -HY, HY, HZ], "architecture": [-AX, AX, AY0, AY1, SPR + RISE],
                  "vision": [CX0, CX1, CY0, CY1, CH], "art": [KX0, KX1, KY0, KY1, 12.5]},
        "signs": {"architecture": [0, HY, PN[1] + 1.1], "art": [-HX, (PSY[0] + PSY[1]) / 2, PSH + 1.0], "vision": [HX, (PSY[0] + PSY[1]) / 2, PSH + 1.0]},
        "line_cams": {"c0": wp((0, HY - 2.6, 0.62), (0, HY, 0.02), 52), "c1": wp((3.2, 1.0, 3.4), (0, HY, 5.0), 54)},
        "routes": ROUTES, "sculptures": SCULPT}

todo = list(CAMS) if VIEWS == ["all"] else VIEWS
for name in CAMS:
    c = CAMS[name]
    cam.location = c["loc"]
    cam.rotation_euler = look(c["loc"], c["target"])
    cam.data.angle = math.radians(c["vfov"])
    meta["cameras"][name] = {"loc": list(c["loc"]), "target": list(c["target"]), "vfov": c["vfov"],
                             "aspect": RES[0] / RES[1], "rot_euler_xyz": list(cam.rotation_euler)}
    if name not in todo:
        continue
    sc.view_layers[0].material_override = None
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = c["exposure"]
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "8"
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("[render]", name, flush=True)
    if PREVIEW:
        continue
    sc.view_layers[0].material_override = depth_mat
    for g in glows:
        g.hide_render = True
    lum.hide_render = True
    sc.cycles.samples = 1
    sc.cycles.use_denoising = False
    sc.cycles.filter_width = 0.01
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0
    sc.render.dither_intensity = 0.0
    sc.render.image_settings.color_depth = "16"
    sc.render.image_settings.color_management = "OVERRIDE"
    sc.render.image_settings.view_settings.view_transform = "Raw"
    sc.render.filepath = os.path.join(OUT, name + "_depth.png")
    bpy.ops.render.render(write_still=True)
    sc.render.image_settings.color_management = "FOLLOW_SCENE"
    for g in glows:
        g.hide_render = False
    lum.hide_render = False
    sc.cycles.filter_width = 1.5
    sc.render.dither_intensity = 1.0
    print("[depth]", name, flush=True)

json.dump(meta, open(os.path.join(OUT, "museum.json"), "w"), indent=1)
print("[done]", flush=True)
