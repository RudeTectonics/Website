"""
The museum (MASTER PROMPT "From Imagination to Reality" §04–§07), Blender Cycles on CPU.

    blender-python museum.py OUT_DIR TEX_DIR [--views hero,arch,...] [--res 1920 1080] [--samples 96] [--preview]

One building, metres, z up, y = north (forward):
  PAVILION  16 x 18 m, 9 m high (double height), board-formed concrete, warm limestone floor, a central linear
            skylight that throws a blade of sun across the floor, wall-washing slots along both side walls.
            Three portals: NORTH (forward) -> ARCHITECTURE, WEST (left) -> ART, EAST (right) -> VISION.
  ARCHITECTURE wing  24 x 13.2 m, 6 m high; one long gallery wall (north) with seven framed sketches, washed by a
            continuous skylight slot. The frames' picture areas are blank paper: the site multiplies the graphite
            sketches into them, so the gallery light falls on the drawings.
  ART and VISION wings  13 x 13 m rooms west and east, three frames each.

For every view it writes NAME.png (beauty, AgX), NAME_depth.png (16-bit, view-space z in metres / 64) and the
camera; museum.json gathers cameras, frames (picture rectangles in world space) and the architectural lines that
the site draws in space before the room materialises.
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


HX, HY, HZ, T = 7.2, 9.0, 9.0, 0.8          # pavilion half-width, half-depth, height, wall thickness
PN = (2.2, 6.2)                              # north portal half-width, height
PS = (0.7, 4.3, 5.2)                         # side portals y0, y1, height (centred on the side wings)
AW = (12.0, 9.8, 23.0, 6.0)                  # architecture wing half-width, y0, y1, height
SW = (-4.0, 9.0, 13.2, 6.0)                  # side wings y0, y1, depth (beyond the pavilion wall), height

# pavilion floor and walls
box("floor_pav", -HX, HX, -HY, HY, -0.3, 0.0, STONE)
box("wall_s", -HX - T, HX + T, -HY - T, -HY, 0, HZ, CONC)
box("wall_n_l", -HX - T, -PN[0], HY, HY + T, 0, HZ, CONC)
box("wall_n_r", PN[0], HX + T, HY, HY + T, 0, HZ, CONC)
box("wall_n_top", -PN[0], PN[0], HY, HY + T, PN[1], HZ, CONC)
for sx, nm in ((-1, "w"), (1, "e")):
    x0, x1 = (-HX - T, -HX) if sx < 0 else (HX, HX + T)
    box(f"wall_{nm}_s", x0, x1, -HY - T, PS[0], 0, HZ, CONC)
    box(f"wall_{nm}_n", x0, x1, PS[1], HY + T, 0, HZ, CONC)
    box(f"wall_{nm}_top", x0, x1, PS[0], PS[1], PS[2], HZ, CONC)

# roof with a central slot and two wall-washing slots
RT = 0.9
cs, ws = 0.35, 0.7                           # central slot half-width, side slot width
roof = [(-HX - T, -HX, -HY - T, HY + T), (-HX + ws, -cs, -HY - T, HY + T), (cs, HX - ws, -HY - T, HY + T),
        (HX, HX + T, -HY - T, HY + T)]
for i, (x0, x1, y0, y1) in enumerate(roof):
    box(f"roof_{i}", x0, x1, y0, y1, HZ, HZ + RT, CONC_D)
for sx in (-1, 1):
    xa, xb = (-HX, -HX + ws) if sx < 0 else (HX - ws, HX)
    box(f"roof_ws_s{sx}", xa, xb, -HY - T, -HY + 0.6, HZ, HZ + RT, CONC_D)
    box(f"roof_ws_n{sx}", xa, xb, HY - 0.6, HY + T, HZ, HZ + RT, CONC_D)
    plane(f"glow_ws{sx}", xa, xb, -HY + 0.6, HY - 0.6, HZ + RT + 0.05, GLOW)
box("roof_cs_s", -cs, cs, -HY - T, -6.5, HZ, HZ + RT, CONC_D)
box("roof_cs_n", -cs, cs, 6.5, HY + T, HZ, HZ + RT, CONC_D)
plane("glow_cs", -cs, cs, -6.5, 6.5, HZ + RT + 0.05, GLOW)

# structure: deep transverse beams every 3 m, split by the central light slot (they stripe the blade of sun)
BEAM_W, BEAM_D = 0.38, 1.9
BEAMS_Y = [-4.5, -1.0, 2.5, 6.0]
for i, by in enumerate(BEAMS_Y):
    for side, (x0, x1) in (("w", (-HX, -cs)), ("e", (cs, HX))):
        box(f"beam_{i}_{side}", x0, x1, by - BEAM_W / 2, by + BEAM_W / 2, HZ - BEAM_D, HZ, CONC_D)

# a shadow gap where the walls meet the floor: the walls stand on the stone rather than in it
def gap_strip(name, x0, x1, y0, y1):
    box(name, x0, x1, y0, y1, 0.0, 0.035, SHADOW)
GAPD = 0.004
gap_strip("gap_s", -HX, HX, -HY, -HY + GAPD)
gap_strip("gap_n_l", -HX, -PN[0], HY - GAPD, HY)
gap_strip("gap_n_r", PN[0], HX, HY - GAPD, HY)
for sx in (-1, 1):
    xx = (-HX, -HX + GAPD) if sx < 0 else (HX - GAPD, HX)
    gap_strip(f"gap_{sx}_s", xx[0], xx[1], -HY, PS[0])
    gap_strip(f"gap_{sx}_n", xx[0], xx[1], PS[1], HY)

# the portals lined in bronze: jambs and soffit, 2 cm proud of the concrete
L = 0.02
for sx in (-1, 1):
    x = sx * PN[0]
    box(f"lin_n_{sx}", min(x, x - sx * L), max(x, x - sx * L), HY, HY + T, 0, PN[1], BRONZE_LINING)
box("lin_n_top", -PN[0], PN[0], HY, HY + T, PN[1] - L, PN[1], BRONZE_LINING)
for sx in (-1, 1):
    x0, x1 = (-HX - T, -HX) if sx < 0 else (HX, HX + T)
    box(f"lin_{sx}_s", x0, x1, PS[0], PS[0] + L, 0, PS[2], BRONZE_LINING)
    box(f"lin_{sx}_n", x0, x1, PS[1] - L, PS[1], 0, PS[2], BRONZE_LINING)
    box(f"lin_{sx}_top", x0, x1, PS[0], PS[1], PS[2] - L, PS[2], BRONZE_LINING)

# bench: one long block of travertine on the axis
box("bench", -1.9, 1.9, -0.32, 0.32, 0, 0.44, TRAV)

# architecture wing
ax, ay0, ay1, ah = AW
box("floor_arch", -ax, ax, HY, ay1, -0.3, 0.0, STONE)
box("arch_wall_n", -ax - T, ax + T, ay1, ay1 + T, 0, ah, CONC)
box("arch_wall_w", -ax - T, -ax, ay0, ay1 + T, 0, ah, CONC)     # the side wings' north walls close the south side
box("arch_wall_e", ax, ax + T, ay0, ay1 + T, 0, ah, CONC)
wy = ay1 - 0.85                              # continuous wall-washing slot along the gallery wall
box("arch_roof_a", -ax - T, ax + T, HY + T, 15.2, ah, ah + 0.6, CONC_D)
box("arch_roof_b", -ax - T, ax + T, 16.6, wy, ah, ah + 0.6, CONC_D)
plane("glow_arch_c", -ax, ax, 15.2, 16.6, ah + 0.65, GLOW)
plane("glow_arch_w", -ax, ax, wy, ay1, ah + 0.65, SLOTGLOW)
for i, bx in enumerate([-10.5, -7.5, -4.5, -1.5, 1.5, 4.5, 7.5, 10.5]):
    for j, (y0b, y1b) in enumerate(((HY + T, 15.2), (16.6, wy))):
        box(f"arch_beam_{i}_{j}", bx - 0.18, bx + 0.18, y0b, y1b, ah - 0.75, ah, CONC_D)

# side wings (art = west, vision = east)
y0, y1, dpt, sh = SW
for sx, nm in ((-1, "art"), (1, "vision")):
    xa, xb = (-HX - T - dpt, -HX - T) if sx < 0 else (HX + T, HX + T + dpt)
    WALL = PLASTER if nm == "art" else CONC
    box(f"floor_{nm}", xa, xb, y0, y1, -0.3, 0.0, PCONC if nm == "art" else OAKFLOOR)
    far = (xa - T, xa) if sx < 0 else (xb, xb + T)
    box(f"{nm}_wall_far", far[0], far[1], y0 - T, y1 + T, 0, sh, WALL)
    ex0, ex1 = (xa - T, xb) if sx < 0 else (xa, xb + T)      # stop at the pavilion wall: no coincident faces
    box(f"{nm}_wall_s", ex0, ex1, y0 - T, y0, 0, sh, WALL)
    box(f"{nm}_wall_n", ex0, ex1, y1, y1 + 0.8, 0, sh, WALL)
    if nm == "art":       # the art room's side of the pavilion wall, in plaster too (a lining 2 cm thick)
        box("art_lining_s", xb - 0.02, xb, y0, PS[0], 0, sh, PLASTER)
        box("art_lining_n", xb - 0.02, xb, PS[1], y1, 0, sh, PLASTER)
    # roof with a slot washing the far wall
    mid = (xa + xb) / 2
    if sx < 0:
        box(f"{nm}_roof_a", xa + 0.9, mid - 0.7, y0 - T, y1 + 0.8, sh, sh + 0.6, CONC_D)
        box(f"{nm}_roof_b", mid + 0.7, xb, y0 - T, y1 + 0.8, sh, sh + 0.6, CONC_D)
        plane(f"glow_{nm}", xa, xa + 0.9, y0, y1, sh + 0.65, SLOTGLOW)
    else:
        box(f"{nm}_roof_a", xa, mid - 0.7, y0 - T, y1 + 0.8, sh, sh + 0.6, CONC_D)
        box(f"{nm}_roof_b", mid + 0.7, xb - 0.9, y0 - T, y1 + 0.8, sh, sh + 0.6, CONC_D)
        plane(f"glow_{nm}", xb - 0.9, xb, y0, y1, sh + 0.65, SLOTGLOW)
    mid = (xa + xb) / 2
    plane(f"glow_{nm}_c", mid - 0.7, mid + 0.7, y0, y1, sh + 0.65, GLOW)
    # a deep splayed well over the slot: the light arrives softened
    for side in (-1, 1):
        box(f"{nm}_well_{side}", mid + side * 0.7 - (0.12 if side < 0 else 0), mid + side * 0.7 + (0.12 if side > 0 else 0), y0, y1, sh, sh + 1.4, CONC_D)
    if nm == "art":
        # one bench of travertine facing the wall, nothing else: the art is the event
        box("art_bench", mid - 0.9, mid - 0.4, 1.1, 3.9, 0, 0.42, TRAV)
    else:
        # houses as white massing models on a long oak table
        tx0, tx1, ty0, ty1 = mid - 0.6, mid + 0.6, 2.2, 6.6
        box("model_table", tx0, tx1, ty0, ty1, 0.86, 0.9, OAKFLOOR)
        for k, (lx, ly) in enumerate(((tx0 + 0.15, ty0 + 0.2), (tx1 - 0.15, ty0 + 0.2), (tx0 + 0.15, ty1 - 0.2), (tx1 - 0.15, ty1 - 0.2))):
            box(f"model_leg_{k}", lx - 0.03, lx + 0.03, ly - 0.03, ly + 0.03, 0, 0.86, BRONZE)
        for k, (cy, w, d, h) in enumerate(((ty0 + 0.7, 0.55, 0.42, 0.22), (ty0 + 1.75, 0.38, 0.62, 0.34), (ty0 + 2.9, 0.62, 0.36, 0.16), (ty0 + 4.0, 0.44, 0.5, 0.28))):
            cx = (tx0 + tx1) / 2 + (0.1 if k % 2 else -0.1)
            box(f"model_{k}", cx - w / 2, cx + w / 2, cy - d / 2, cy + d / 2, 0.9, 0.9 + h, MODEL)
            box(f"model_{k}_b", cx - w / 2 + 0.05, cx + w / 2 - 0.2, cy - d / 2 - 0.12, cy - d / 2, 0.9, 0.9 + h * 0.55, MODEL)

# haze for the light: only in the pavilion
hz = box("haze", -HX + 0.05, HX - 0.05, -HY + 0.05, HY - 0.05, 0.02, HZ - 0.02, haze(0.0035))
hz.data.materials.clear()
hz.data.materials.append(bpy.data.materials["haze"])

# ------------------------------------------------------------------ frames

PROJECTS = json.load(open(os.path.join(os.path.dirname(__file__), "museum_frames.json")))
FRAMES = []


def frame(fid, cx, cz, w, h, wall, face, depth=0.045, border=0.035, mat_w=0.14, finish=OAK):
    """A frame on a wall. wall = coordinate of the wall face, face = +1/-1 along the wall normal axis ('y' or 'x')."""
    axis, sign, val = wall
    W, H = w + 2 * (mat_w + border), h + 2 * (mat_w + border)
    def put(name, a0, a1, z0, z1, d0, d1, m):
        if axis == "y":
            return box(name, cx + a0, cx + a1, val + sign * d0, val + sign * d1, cz + z0, cz + z1, m)
        return box(name, val + sign * d0, val + sign * d1, cx + a0, cx + a1, cz + z0, cz + z1, m)
    def lo(a, b):
        return (min(a, b), max(a, b))
    # outer frame (four bars), mat, picture area just proud of the mat
    for nm, (a0, a1, z0, z1) in {"t": (-W / 2, W / 2, H / 2 - border, H / 2), "b": (-W / 2, W / 2, -H / 2, -H / 2 + border),
                                 "l": (-W / 2, -W / 2 + border, -H / 2, H / 2), "r": (W / 2 - border, W / 2, -H / 2, H / 2)}.items():
        put(f"{fid}_frame_{nm}", a0, a1, z0, z1, 0.0, depth, finish)
    put(f"{fid}_mat", -W / 2 + border, W / 2 - border, -H / 2 + border, H / 2 - border, 0.0, depth * 0.5, MAT)
    put(f"{fid}_paper", -w / 2, w / 2, -h / 2, h / 2, 0.0, depth * 0.5 + 0.002, PAPER)
    d = depth * 0.5 + 0.003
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


def hang(items, wall, face, span, cz=1.72, area=2.1, gap_min=0.9):
    """Hang frames centred on the wall, sized by aspect (constant picture area), evenly spaced."""
    dims = []
    for it in items:
        a = it["aspect"]
        w, h = math.sqrt(area * a), math.sqrt(area / a)
        if h > 2.5:
            h, w = 2.5, 2.5 * a
        if w > 2.6:
            w, h = 2.6, 2.6 / a
        dims.append((w, h))
    outer = [w + 2 * 0.175 for w, _ in dims]
    gap = max(gap_min, (span - sum(outer)) / (len(items) + 1))
    total = sum(outer) + gap * (len(items) - 1)
    x = -total / 2
    centres = []
    for (w, h), ow, it in zip(dims, outer, items):
        centres.append(x + ow / 2)
        x += ow + gap
    return dims, centres


arch_items = PROJECTS["architecture"]
dims, cxs = hang(arch_items, None, None, 2 * AW[0] - 2.0, area=1.8)
for it, (w, h), cx in zip(arch_items, dims, cxs):
    frame(it["id"], cx, 1.75, w, h, ("y", -1, AW[2]), -1)
for wing, sx in (("art", -1), ("vision", 1)):
    items = PROJECTS[wing]
    dims, cys = hang(items, None, None, SW[1] - SW[0] - 2.0, area=2.6, gap_min=1.2)
    farx = (-HX - T - SW[2]) if sx < 0 else (HX + T + SW[2])
    yc = (SW[0] + SW[1]) / 2
    for it, (w, h), cy in zip(items, dims, cys):
        # on the west far wall the frame faces +x and runs along y; looking west, +y is to the right
        frame(it["id"], yc + (cy if sx < 0 else -cy), 1.75, w, h, ("x", -sx, farx), -sx)

# ------------------------------------------------------------------ architectural lines (the site draws these in space)
# order: 0 the first line (north wall base), 1 floor perimeter, 2 corners, 3 ceiling, 4 portals, 5 skylights/bench, 6 frames
seg((-HX, HY, 0), (HX, HY, 0), "first", 0)
rect_lines([(-HX, -HY, 0), (HX, -HY, 0), (HX, HY, 0), (-HX, HY, 0)], "floor", 1)
for x, y in ((-HX, -HY), (HX, -HY), (HX, HY), (-HX, HY)):
    seg((x, y, 0), (x, y, HZ), "corners", 2)
rect_lines([(-HX, -HY, HZ), (HX, -HY, HZ), (HX, HY, HZ), (-HX, HY, HZ)], "ceiling", 3)
for yy in (HY, HY + T):
    rect_lines([(-PN[0], yy, 0), (PN[0], yy, 0), (PN[0], yy, PN[1]), (-PN[0], yy, PN[1])], "portals", 4)
for x in (-PN[0], PN[0]):
    for z in (0, PN[1]):
        seg((x, HY, z), (x, HY + T, z), "portals", 4)
for sx in (-1, 1):
    for xx in ((-HX, -HX - T) if sx < 0 else (HX, HX + T)):
        rect_lines([(xx, PS[0], 0), (xx, PS[1], 0), (xx, PS[1], PS[2]), (xx, PS[0], PS[2])], "portals", 4)
rect_lines([(-cs, -6.5, HZ), (cs, -6.5, HZ), (cs, 6.5, HZ), (-cs, 6.5, HZ)], "skylights", 5)
for sx in (-1, 1):
    xa, xb = (-HX, -HX + ws) if sx < 0 else (HX - ws, HX)
    rect_lines([(xa, -HY + 0.6, HZ), (xb, -HY + 0.6, HZ), (xb, HY - 0.6, HZ), (xa, HY - 0.6, HZ)], "skylights", 5)
box_lines(-1.9, 1.9, -0.32, 0.32, 0, 0.44, "bench", 5)
for by in BEAMS_Y:                       # the beams' soffits
    for x0, x1 in ((-HX, -cs), (cs, HX)):
        rect_lines([(x0, by - BEAM_W / 2, HZ - BEAM_D), (x1, by - BEAM_W / 2, HZ - BEAM_D), (x1, by + BEAM_W / 2, HZ - BEAM_D), (x0, by + BEAM_W / 2, HZ - BEAM_D)], "beams", 3)
# the wing glimpsed through the north portal
rect_lines([(-ax, ay1, 0), (ax, ay1, 0), (ax, ay1, ah), (-ax, ay1, ah)], "wing", 5)
for x in (-ax, ax):
    seg((x, HY + T, 0), (x, ay1, 0), "wing", 5)
    seg((x, HY + T, ah), (x, ay1, ah), "wing", 5)

# ------------------------------------------------------------------ light

w = bpy.data.worlds.new("sky")
sc.world = w
w.use_nodes = True
bg = w.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (0.78, 0.86, 1.0, 1)
bg.inputs["Strength"].default_value = 1.4

sun_d = Vector((-0.50, 0.16, -0.85)).normalized()
bpy.ops.object.light_add(type="SUN")
sun = bpy.context.object
sun.data.energy = 9.0
sun.data.angle = math.radians(0.6)
sun.data.color = (1.0, 0.9, 0.76)
sun.rotation_euler = sun_d.to_track_quat("-Z", "Y").to_euler()

sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.view_settings.exposure = 0.75

# ------------------------------------------------------------------ cameras

def look(cam_loc, target):
    d = (Vector(target) - Vector(cam_loc)).normalized()
    return d.to_track_quat("-Z", "Y").to_euler()


EYE = 1.6
CAMS = {
    "hero": dict(loc=(0, -8.3, EYE), target=(0, 9.0, EYE + 1.25), vfov=52),
    "arch": dict(loc=(0, 10.3, EYE), target=(0, AW[2], EYE), vfov=50),
    "art": dict(loc=(-HX - T - 0.6, (SW[0] + SW[1]) / 2, EYE), target=(-HX - T - SW[2], (SW[0] + SW[1]) / 2, EYE), vfov=46),
    "vision": dict(loc=(HX + T + 0.6, (SW[0] + SW[1]) / 2, EYE), target=(HX + T + SW[2], (SW[0] + SW[1]) / 2, EYE), vfov=46),
}
for f in FRAMES:
    if any(f["id"] == it["id"] for it in arch_items):
        c = f["centre"]
        CAMS["close_" + f["id"]] = dict(loc=(c[0], AW[2] - 4.6, EYE), target=(c[0], AW[2], EYE), vfov=40)

bpy.ops.object.camera_add()
cam = bpy.context.object
sc.camera = cam
cam.data.sensor_fit = "VERTICAL"
cam.data.clip_start = 0.05
cam.data.clip_end = 200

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
        "rooms": {"pavilion": [-HX, HX, -HY, HY, HZ], "architecture": [-AW[0], AW[0], AW[1], AW[2], AW[3]]}}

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
    # beauty
    sc.view_layers[0].material_override = None
    hz.hide_render = False
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "AgX"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "8"
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("[render]", name, flush=True)
    if PREVIEW:
        continue
    # depth: view-space z / range, linear 16-bit
    sc.view_layers[0].material_override = depth_mat
    hz.hide_render = True
    for g in glows:
        g.hide_render = True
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
    sc.cycles.filter_width = 1.5
    sc.render.dither_intensity = 1.0
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = 0.75
    print("[depth]", name, flush=True)

json.dump(meta, open(os.path.join(OUT, "museum.json"), "w"), indent=1)
print("[done]", flush=True)
