"""
The museum, fourth design (owner's brief "Architectural Refinement and Cinematic Integration", 11 December 2026).

    blender-python museum4.py OUT_DIR TEX_DIR VEG_DIR [--stations hero,a0,...] [--face 2048] [--samples 128] [--preview]
                              [--gpu] [--no-depth]

One light, almost white polished concrete floor throughout. Five places:
  ATRIUM        the hall of light from the third design (28 x 34 m, 18 m, lantern, corner slits), kept.
  ARCHITECTURE  a long vaulted hall, 16 x 64 m, 11 m at the crown, a light slit along the crown; twenty frames on
                the two long walls, the featured project (Javits) large on the end wall; five sculptural tables with
                white models along the axis.
  ART           the garden gallery: a long gallery whose south wall carries ten framed works, glazed floor to ceiling
                on the north onto a linear garden courtyard (shallow reflecting pools, moss, ferns, rocks, trees)
                under a concrete canopy with rectangular openings, landscape beyond; at its end a concrete drum with
                a circular oculus over a monumental rock, moss and a tree (the two reference images).
  CONCEPTS      the long white room with one curved wall, twelve houses on three walls, a table of models.
Each viewing station is rendered as six 92-degree faces (a cube with overlap) with view-space depth, so the site can
rebuild the room in every direction: NAME_FACE.png, NAME_FACE_depth.png (16-bit z / DEPTH_RANGE), museum.json.
"""
import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Euler, Vector

import glob
import random

import numpy as np
from mathutils import Matrix

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
OUT, TEX, VEG = args[0], args[1], args[2]
opt = lambda k, d: args[args.index(k) + 1] if k in args else d
SAMPLES = int(opt("--samples", 128))
FACE = int(opt("--face", 1024))
FACE_TB = int(opt("--face-tb", FACE))
STATIONS_ONLY = opt("--stations", "all").split(",")
PREVIEW = "--preview" in args
NO_DEPTH = "--no-depth" in args
GPU = "--gpu" in args
DEPTH_RANGE = 120.0
FOV_FACE = 92.0
os.makedirs(OUT, exist_ok=True)
random.seed(11)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
if GPU:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                sc.cycles.device = "GPU"
                print("[gpu]", kind, flush=True)
                break
        except Exception as e:
            print("[gpu] no", kind, e)
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 10
sc.cycles.diffuse_bounces = 5
sc.cycles.glossy_bounces = 4
sc.cycles.transmission_bounces = 8
sc.cycles.volume_bounces = 1
sc.cycles.volume_step_rate = 4.0
sc.cycles.sample_clamp_indirect = 8.0
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.015
sc.render.resolution_x = sc.render.resolution_y = FACE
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



def tint(m_fn, name, value, sat=None):
    m = m_fn(name)
    return m

def mesh_obj(name, verts, faces, mat, smooth=False, solidify=0.0, recalc=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if recalc:                                      # a closed solid: every face outward (1 January 2027: the stair)
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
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


# ======================================================================================================================
# materials of the fourth design
# ======================================================================================================================

def light_polished_concrete(name="light_polished_concrete"):
    """One floor throughout (25 December 2026): white polished concrete with a matte-satin finish, as in a contemporary
    museum rather than a showroom: a faint cloud of aggregate and trowel tone, roughness ~0.42, no clear coat."""
    m, nt, b = new_mat(name)
    d = os.path.join(TEX, "smooth_concrete_floor")
    co = world_coords(nt, 3.6)
    diff = img(nt, os.path.join(d, "diff.jpg"), co)
    hsv = node(nt, "ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.12
    hsv.inputs["Value"].default_value = 1.0
    link(nt, diff.outputs["Color"], hsv.inputs["Color"])
    # lift toward white but keep a quarter of the texture's variation
    lift = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    lift.inputs[0].default_value = 0.9
    link(nt, hsv.outputs["Color"], lift.inputs[6])
    lift.inputs[7].default_value = (0.905, 0.9, 0.885, 1)
    cloud = node(nt, "ShaderNodeTexNoise")
    cloud.inputs["Scale"].default_value = 0.35
    cloud.inputs["Detail"].default_value = 6
    link(nt, co, cloud.inputs["Vector"])
    cr = node(nt, "ShaderNodeMapRange")
    cr.inputs["To Min"].default_value = 0.95
    cr.inputs["To Max"].default_value = 1.03
    link(nt, cloud.outputs["Fac"], cr.inputs["Value"])
    mul = node(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mul.inputs[0].default_value = 1.0
    link(nt, lift.outputs[2], mul.inputs[6])
    gray = node(nt, "ShaderNodeCombineColor")
    for i in range(3):
        link(nt, cr.outputs[0], gray.inputs[i])
    link(nt, gray.outputs[0], mul.inputs[7])
    link(nt, mul.outputs[2], b.inputs["Base Color"])
    rr = node(nt, "ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = 0.36
    rr.inputs["To Max"].default_value = 0.48
    link(nt, cloud.outputs["Fac"], rr.inputs["Value"])
    link(nt, rr.outputs[0], b.inputs["Roughness"])
    b.inputs["Coat Weight"].default_value = 0.0
    nor = os.path.join(d, "nor.jpg")
    if os.path.exists(nor):
        nimg = img(nt, nor, co, False)
        nm = node(nt, "ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.08
        link(nt, nimg.outputs["Color"], nm.inputs["Color"])
        link(nt, nm.outputs[0], b.inputs["Normal"])
    return m


def glass(name="clear_glass"):
    m, nt, b = new_mat(name)
    b.inputs["Base Color"].default_value = (0.96, 0.98, 0.97, 1)
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["Roughness"].default_value = 0.0
    b.inputs["IOR"].default_value = 1.5
    return m


def water(name="pool_water"):
    """Still, shallow water over dark stone: almost all reflection."""
    m, nt, b = new_mat(name)
    b.inputs["Base Color"].default_value = (0.012, 0.014, 0.013, 1)
    b.inputs["Roughness"].default_value = 0.015
    b.inputs["IOR"].default_value = 1.33
    b.inputs["Specular IOR Level"].default_value = 0.5
    g = node(nt, "ShaderNodeNewGeometry")
    n = node(nt, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 1.2
    n.inputs["Detail"].default_value = 3
    link(nt, g.outputs["Position"], n.inputs["Vector"])
    bump = node(nt, "ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.02
    link(nt, n.outputs["Fac"], bump.inputs["Height"])
    link(nt, bump.outputs[0], b.inputs["Normal"])
    return m


FLOOR = light_polished_concrete()
PLAST = white_plaster("hall_plaster", 1.0)
PLAST_CEIL = white_plaster("ceiling_plaster", 0.96)
CONC = concrete("board_concrete", 1.22)
CONC_LIGHT = textured_stone("light_concrete", "concrete_slab_wall", 2.4, value=1.45, sat=0.15, rough=(0.55, 0.85), bumpk=0.35)
MASS_STONE = textured_stone("mass_stone", "cliff_side", 3.2, value=1.0, sat=0.15, rough=(0.6, 0.95), bumpk=1.1)
DARK_STONE = textured_stone("dark_basin_stone", "granite_tile", 1.2, value=0.28, sat=0.1, rough=(0.3, 0.5), bumpk=0.2)
PAVER = textured_stone("pale_granite", "granite_tile", 1.6, value=1.15, sat=0.2, rough=(0.5, 0.8), bumpk=0.3)
SOIL = textured_stone("garden_soil", "dry_ground_rocks", 2.0, value=0.55, sat=0.5, rough=(0.8, 1.0), bumpk=0.8)
GRAVEL = textured_stone("raked_gravel", "dry_ground_rocks", 1.2, value=1.35, sat=0.12, rough=(0.85, 1.0), bumpk=0.6)
LAWN = textured_stone("lawn", "sparse_grass", 3.0, value=0.8, sat=0.9, rough=(0.8, 1.0), bumpk=0.6)
GRAVEL = gravel()
MOSS = moss()
BRONZE_P = bronze_patina()
GLASS = glass()
WATER = water()
FRAME_BLACK = plain("frame_black", (0.012, 0.012, 0.013), 0.32)
MAT_WHITE = plain("mat_white", (0.88, 0.875, 0.86), 0.9)
PAPER = plain("paper", (0.83, 0.81, 0.76), 0.95)
MULLION = plain("mullion_black", (0.02, 0.02, 0.021), 0.4, 0.6)
MODELW = plain("model_white", (0.90, 0.895, 0.88), 0.7)
GLOW = light_emitter("sky_glow", (1.0, 0.97, 0.92), 9.0)
# the Architecture hall's palette: warm ivory walls, a honed limestone floor, a graphite end wall behind the featured
# project, terracotta on the entrance wall, graphite tables, oak and sage benches
IVORY = white_plaster("ivory_plaster", 0.97)
IVORY.node_tree.nodes["Mix"].inputs[6].default_value = (0.86, 0.815, 0.74, 1)
GRAPHITE_WALL = plain("graphite_plaster", (0.055, 0.053, 0.050), 0.82)
TERRACOTTA = plain("terracotta_plaster", (0.46, 0.215, 0.135), 0.85)
GRAPHITE = plain("graphite", (0.045, 0.044, 0.043), 0.45)
LIMESTONE = limestone("hall_limestone")
OAK_B = plain("oiled_oak", (0.42, 0.29, 0.18), 0.5)
SAGE = plain("sage_felt", (0.20, 0.235, 0.17), 0.95)
LUMINOUS = light_emitter("luminous_ceiling", (1.0, 0.985, 0.96), 2.6)
# 26 December 2026: pristine white walls and ceilings throughout, as in a museum: one smooth matte white (a hint of
# warmth, albedo ~0.88), no board-formed concrete, no trowel texture, no terracotta and no graphite wall
MUSEUM_WHITE = plain("museum_white", (0.885, 0.88, 0.865), 0.92)
CEIL_WHITE = plain("museum_white_ceiling", (0.87, 0.865, 0.85), 0.95)
PLAST = IVORY = GRAPHITE_WALL = TERRACOTTA = CONC = CONC_LIGHT = MUSEUM_WHITE
PLAST_CEIL = CEIL_WHITE
STAINLESS = plain("stainless", (0.62, 0.62, 0.6), 0.28, 1.0)              # (1 January 2027) rails
DARK_BRONZE = plain("dark_bronze", (0.11, 0.085, 0.06), 0.38, 1.0)        # (2 January 2027) the handrails
LINE_LIGHT = light_emitter("line_light", (1.0, 0.92, 0.8), 3.2)             # concealed lines of light
GLASS_OBJ = []          # hidden in the depth pass: depth is what lies behind the glass
HAZE_OBJ = []

T = 1.0


def obox(name, cx, cy, cz, sx, sy, sz, ang, mat):
    """A box of size (sx along its local x, sy, sz) centred at (cx, cy, cz), turned ang radians about z."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    o = bpy.context.object
    o.name = name
    o.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(scale=True)
    o.rotation_euler = (0, 0, ang)
    o.location = (cx, cy, cz)
    o.data.materials.append(mat)
    return o


def cyl(name, cx, cy, z0, z1, r, mat, verts=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=z1 - z0, location=(cx, cy, (z0 + z1) / 2))
    o = bpy.context.object
    o.name = name
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def ring(name, cx, cy, r0, r1, z0, z1, mat, a0=0.0, a1=2 * math.pi, n=128, smooth=True):
    """An annular solid (or a sector of one) from angle a0 to a1."""
    verts, faces = [], []
    k = max(2, int(n * (a1 - a0) / (2 * math.pi)))
    for i in range(k + 1):
        a = a0 + (a1 - a0) * i / k
        c, s = math.cos(a), math.sin(a)
        for r in (r0, r1):
            for z in (z0, z1):
                verts.append((cx + r * c, cy + r * s, z))
    for i in range(k):
        b0, b1 = 4 * i, 4 * (i + 1)
        faces += [(b0 + 0, b1 + 0, b1 + 1, b0 + 1),      # inner face
                  (b0 + 2, b0 + 3, b1 + 3, b1 + 2),      # outer
                  (b0 + 1, b1 + 1, b1 + 3, b0 + 3),      # top
                  (b0 + 0, b0 + 2, b1 + 2, b1 + 0)]      # bottom
    if a1 - a0 < 2 * math.pi - 1e-6:
        e = 4 * k
        faces += [(0, 1, 3, 2), (e + 0, e + 2, e + 3, e + 1)]
    o = mesh_obj(name, verts, faces, mat, smooth=smooth)
    return o


# ======================================================================================================================
# ATRIUM (the third design's hall of light, kept; floor now the one polished concrete)
# ======================================================================================================================
HX, HY, HZ = 14.0, 17.0, 18.0
PN = (3.0, 10.4)                            # north portal: half-width, height (meets the Architecture vault)
PSY = (0.0, 6.0)                            # side portals: y0, y1
PSH_W, PSH_E = 6.0, 8.0                     # west (Art) and east (Concepts) portal heights
SLIT = 0.6


def gap_strip(name, x0, x1, y0, y1):
    box(name, x0, x1, y0, y1, 0.0, 0.004, plain("shadow_gap", (0.02, 0.018, 0.016), 0.9) if "shadow_gap" not in bpy.data.materials else bpy.data.materials["shadow_gap"])


box("outside_all", -150.0, 150.0, -90.0, 150.0, -0.34, -0.06, LAWN)   # the land around the museum
box("floor_atrium", -15.0, 15.0, -18.0, 18.0, -0.3, 0.0, FLOOR)
box("hall_wall_s", -HX + SLIT, HX - SLIT, -HY - T, -HY, 0, HZ, PLAST)
box("hall_wall_n_l", -HX + SLIT, -PN[0], HY, HY + T, 0, HZ, PLAST)
box("hall_wall_n_r", PN[0], HX - SLIT, HY, HY + T, 0, HZ, PLAST)
box("hall_wall_n_top", -PN[0], PN[0], HY, HY + T, PN[1], HZ, PLAST)
for sx, nm, psh in ((-1, "w", PSH_W), (1, "e", PSH_E)):
    x0, x1 = (-HX - T, -HX) if sx < 0 else (HX, HX + T)
    box(f"hall_wall_{nm}_s", x0, x1, -HY + SLIT, PSY[0], 0, HZ, PLAST)
    box(f"hall_wall_{nm}_n", x0, x1, PSY[1], HY - SLIT, 0, HZ, PLAST)
    box(f"hall_wall_{nm}_top", x0, x1, PSY[0], PSY[1], psh, HZ, PLAST)
LX, LY0, LY1 = 6.0, 6.5, 15.8
for nm, (x0, x1, y0, y1) in {"s": (-HX - T, HX + T, -HY - T, LY0), "n": (-HX - T, HX + T, LY1, HY + T),
                             "w": (-HX - T, -LX, LY0, LY1), "e": (LX, HX + T, LY0, LY1)}.items():
    box(f"hall_ceiling_{nm}", x0, x1, y0, y1, HZ, HZ + 0.9, PLAST)
for nm, (x0, x1, y0, y1) in {"s": (-LX - 0.4, LX + 0.4, LY0 - 0.4, LY0), "n": (-LX - 0.4, LX + 0.4, LY1, LY1 + 0.4),
                             "w": (-LX - 0.4, -LX, LY0, LY1), "e": (LX, LX + 0.4, LY0, LY1)}.items():
    box(f"lantern_wall_{nm}", x0, x1, y0, y1, HZ + 0.9, HZ + 4.6, PLAST)
FINS = [LY0 + 0.55 + 0.9 * i for i in range(12) if LY0 + 0.55 + 0.9 * i < LY1 - 0.3]
for i, fy in enumerate(FINS):
    box(f"lantern_fin_{i}", -LX, LX, fy - 0.05, fy + 0.05, HZ + 1.2, HZ + 4.2, PLAST)
# 30 December 2026 (the inspiration images): the lantern's sky held back to under a quarter, so the hall is quieter and the shaft
# of sun that falls through it (beam_atrium, in the light section) is what one sees
plane("glow_lantern", -LX, LX, LY0, LY1, HZ + 5.0, light_emitter("lantern_glow", (1.0, 0.97, 0.92), 2.0))
g = 0.004
gap_strip("gap_s", -HX + SLIT, HX - SLIT, -HY, -HY + g)
gap_strip("gap_n_l", -HX + SLIT, -PN[0], HY - g, HY)
gap_strip("gap_n_r", PN[0], HX - SLIT, HY - g, HY)
for sx in (-1, 1):
    xx = (-HX, -HX + g) if sx < 0 else (HX - g, HX)
    gap_strip(f"gap_{sx}_s", xx[0], xx[1], -HY + SLIT, PSY[0])
    gap_strip(f"gap_{sx}_n", xx[0], xx[1], PSY[1], HY - SLIT)
# (31 December 2026: the bench at the atrium's centre removed, so the crossing is open; the owner's pre-launch brief)
# the outside beyond the corner slits: a ground plane and the sky, so the slits never open onto nothing
box("outside_ground", -140.0, 120.0, -90.0, -18.0, -0.32, -0.02, LAWN)
# the corner slits are glazed (light passes, visitors do not)
for xs in (-1, 1):
    for ys in (-1, 1):
        GLASS_OBJ.append(box(f"slit_glass_x_{xs}_{ys}", min(xs * HX, xs * (HX - SLIT)), max(xs * HX, xs * (HX - SLIT)),
                             ys * (HY + T / 2) - 0.012, ys * (HY + T / 2) + 0.012, 0, HZ, GLASS))
        GLASS_OBJ.append(box(f"slit_glass_y_{xs}_{ys}", xs * (HX + T / 2) - 0.012, xs * (HX + T / 2) + 0.012,
                             min(ys * HY, ys * (HY - SLIT)), max(ys * HY, ys * (HY - SLIT)), 0, HZ, GLASS))

# ======================================================================================================================
# ARCHITECTURE: the long vaulted hall
# ======================================================================================================================
AW, AY0, AY1 = 8.0, HY + T, 82.0            # half-width, south face (the atrium's north wall), end wall
ASPR, ARISE, ACROWN = 7.0, 4.0, 0.6         # springing, rise, half-width of the crown slit
AH = ASPR + ARISE
box("floor_arch", -AW - T, AW + T, HY + T, AY1 + T, -0.3, 0.0, FLOOR)
box("arch_wall_w", -AW - T, -AW, AY0, AY1 + T, 0, ASPR + 0.4, IVORY)
box("arch_wall_e", AW, AW + T, AY0, AY1 + T, 0, ASPR + 0.4, IVORY)
box("arch_wall_n", -AW - T, AW + T, AY1, AY1 + T, 0, AH + 1.0, GRAPHITE_WALL)
for sx in (-1, 1):                                   # the entrance wall, inside the hall: terracotta either side of the portal
    box(f"arch_entry_{sx}", min(sx * PN[0], sx * AW), max(sx * PN[0], sx * AW), AY0, AY0 + 0.02, 0, ASPR + 0.4, TERRACOTTA)
box("arch_entry_top", -PN[0], PN[0], AY0, AY0 + 0.02, PN[1], ASPR + 0.4, TERRACOTTA) if PN[1] < ASPR + 0.4 else None
VAULT = []
for side in (0, 1):
    N = 40
    prof = []
    for i in range(N + 1):
        t = i / N
        x = -AW + t * (AW - ACROWN) if side == 0 else ACROWN + t * (AW - ACROWN)
        u = x / AW
        prof.append((x, ASPR + ARISE * max(0.0, 1 - u * u) ** 0.62))
    verts, faces = [], []
    for (x, z) in prof:
        verts += [(x, AY0, z), (x, AY1, z)]
    for i in range(N):
        a = 2 * i
        faces.append((a, a + 2, a + 3, a + 1))
    mesh_obj(f"arch_vault_{side}", verts, faces, PLAST_CEIL, smooth=True, solidify=0.25)
    VAULT.append(prof)
# the crown slit: a deep well, light falling along the whole hall; cross fins every 2 m soften the sun
for sx in (-1, 1):
    box(f"crown_well_{sx}", sx * ACROWN - (0.12 if sx > 0 else 0), sx * ACROWN + (0.12 if sx < 0 else 0), AY0, AY1, AH - 0.2, AH + 1.6, PLAST)
yy, i = AY0 + 1.0, 0
while yy < AY1 - 0.5:
    box(f"crown_fin_{i}", -ACROWN, ACROWN, yy - 0.04, yy + 0.04, AH + 0.2, AH + 1.4, PLAST)
    yy += 2.0; i += 1
plane("glow_crown", -ACROWN, ACROWN, AY0, AY1 - 7.0, AH + 1.8, light_emitter("crown_glow", (1.0, 0.97, 0.92), 6.0))   # 30 December 2026: under a quarter, the vault dimmer; sun down the slit
# the last 7 m of the crown slit open wider to the sky (26 December 2026): the vault's even top light gathers into a
# bright wash down the white end wall, so the hall draws the eye to the work at its end
plane("glow_crown_end", -ACROWN, ACROWN, AY1 - 7.0, AY1, AH + 1.8, light_emitter("crown_glow_end", (1.0, 0.975, 0.95), 52.0))
box("arch_roof", -AW - T, AW + T, AY0, AY1 + T, AH + 1.62, AH + 1.9, PLAST) if False else None
# shadow gaps at the wall bases
gap_strip("agap_w", -AW, -AW + g, AY0, AY1)
gap_strip("agap_e", AW - g, AW, AY0, AY1)
gap_strip("agap_n", -AW, AW, AY1 - g, AY1)

# sculptural tables, white models (abstractions of the projects; the models are interpretive, not survey models)
# (3 January 2027, the owner: the models reflect the project on the wall) each table stands in front of its own project's
# image (exhibits.json: e2 Mercedes-Benz Stadium, w4 Longgang, e6 Zhumadian, w8 Guangzhou), the Javits plinth before
# the end wall where the Javits hangs. The models themselves are drawn by the site (models.ts: fine detail, lit from
# inside), so the bake holds only the tables and the plinth.
TABLES = [("mbs", 33.0), ("longgang", 45.1), ("zmd", 55.5), ("gz", 67.6), ("javits", 74.5)]
SCULPT = []


def table(i, cy, L=3.4, W=1.25):
    obox(f"table_{i}_top", 0, cy, 0.84, W, L, 0.12, 0, GRAPHITE)
    obox(f"table_{i}_base", 0, cy, 0.39, W * 0.42, L * 0.62, 0.78, 0, GRAPHITE)
    SCULPT.append((0, cy, W, L))
    return 0.90


def model(kind, cy, z):
    M = MODELW
    if kind == "javits":
        # (1 January 2027) a massing model of the Javits Center expansion at about 1:200, read from the project's aerial and
        # street photographs (interpretive: not a survey model). North is up the hall. The existing building to the south is
        # context, kept low and plain; the expansion carries the detail: the grey hall with its horizontal fins, the upper
        # level of ballroom and meeting rooms with its band of glass, the rooftop terrace with farm plots and the glass
        # pavilion with its folded roof, and the tall glass corner on 11th Avenue (the model's east, +x)
        K = 1 / 200.0
        GL = GLASS

        def mb(nm, u0, u1, v0, v1, z0, z1, m=M):
            o = box(f"m_jav_{nm}", u0 * K, u1 * K, cy + v0 * K, cy + v1 * K, z + z0 * K, z + z1 * K, m)
            if m is GL:
                GLASS_OBJ.append(o)
            return o
        # ground: the city block lines (the avenues and streets scored into the base)
        mb("ground", -150, 150, -250, 250, -0.6, 0.0)
        for v in (-205, -125, 45):                                              # 34th, 36th, 38th Streets (shallow scores)
            mb(f"street_{v}", -150, 150, v - 4, v + 4, -0.6, 0.1, PAPER)
        mb("avenue_11", 108, 126, -250, 250, -0.6, 0.1, PAPER)
        # the existing building (context): one long low volume, a grid of roof lights, the glass entrance on the avenue
        mb("existing", -100, 100, -240, 40, 0.0, 22.0)
        for k in range(9):
            mb(f"existing_rl_{k}", -90, 70, -230 + k * 30, -222 + k * 30, 22.0, 23.5)
        mb("crystal_a", 76, 104, -150, -96, 0.0, 34.0, GL)
        mb("crystal_b", 84, 104, -96, -66, 0.0, 26.0, GL)
        # the expansion: the hall (fins every 3 m of height on its avenue and street faces)
        mb("hall", -100, 96, 40, 228, 0.0, 30.0)
        for k in range(8):
            zf = 3.0 + 3.4 * k
            mb(f"fin_e_{k}", 96, 97.5, 44, 190, zf, zf + 0.5)
            mb(f"fin_n_{k}", -96, 64, 228, 229.5, zf, zf + 0.5)
        # the upper level: ballroom and meeting rooms, a band of glass to the avenue and the river
        mb("upper", -4, 92, 104, 222, 30.0, 42.0)
        mb("upper_glass", 92, 95, 108, 218, 31.0, 41.0, GL)
        # the glass corner at 11th Avenue: a tall volume of glass, a fine grid of mullions
        mb("corner_glass", 64, 100, 188, 230, 0.0, 46.0, GL)
        for k in range(6):
            mb(f"corner_mul_v_{k}", 64 + k * 7.2, 64.6 + k * 7.2, 229.6, 230.4, 0.0, 46.0)
            mb(f"corner_mul_h_{k}", 64, 100, 229.6, 230.4, 6 + k * 7.6, 6.5 + k * 7.6)
        # the roof: terrace, farm plots, the glass pavilion with its folded roof
        mb("terrace", -96, -8, 108, 222, 30.0, 30.8)
        for i in range(6):
            for j in range(3):
                mb(f"farm_{i}_{j}", -90 + j * 26, -70 + j * 26, 150 + i * 11, 158 + i * 11, 30.8, 31.6)
        mb("pavilion", -84, -36, 116, 140, 30.8, 38.0, GL)
        for k in range(4):                                                     # the folds: ridges and valleys
            obox(f"m_jav_fold_{k}", (-78 + k * 12) * K, cy + 128 * K, z + 39.2 * K, 7.0 * K, 25 * K, 0.5 * K, 0, M).rotation_euler[1] = 0.5
            obox(f"m_jav_fold_b_{k}", (-72 + k * 12) * K, cy + 128 * K, z + 39.2 * K, 7.0 * K, 25 * K, 0.5 * K, 0, M).rotation_euler[1] = -0.5
    elif kind == "mbs":             # the stadium bowl and its roof of leaves around an aperture
        ring("m_mbs_bowl", 0, cy, 0.26, 0.55, z, z + 0.16, M, n=8, smooth=False)
        for k in range(8):
            a = k * math.pi / 4 + 0.2
            o = obox(f"m_mbs_leaf_{k}", 0.38 * math.cos(a), cy + 0.38 * math.sin(a), z + 0.2 + 0.02 * (k % 2), 0.36, 0.2, 0.015, a + 0.5, M)
            o.rotation_euler[1] = 0.12
    elif kind == "longgang":        # terraced volumes under one floating roof
        for k, (w, d, h) in enumerate(((1.0, 1.6, 0.12), (0.8, 1.2, 0.22), (0.55, 0.8, 0.3))):
            obox(f"m_lg_{k}", 0.05 * k, cy - 0.1 * k, z + h / 2, w, d, h, 0, M)
        obox("m_lg_roof", 0, cy, z + 0.38, 1.12, 1.9, 0.02, 0.05, M)
        for (px, py) in ((-0.45, -0.8), (0.45, -0.8), (-0.45, 0.8), (0.45, 0.8)):
            cyl(f"m_lg_col_{px}_{py}", px, cy + py, z, z + 0.37, 0.012, M, 12)
    elif kind == "zmd":             # the exhibition halls and the great entrance canopy
        for k in range(4):
            obox(f"m_zmd_hall_{k}", -0.2, cy - 1.1 + k * 0.55, z + 0.07, 0.62, 0.46, 0.14, 0, M)
        verts, faces = [], []
        for i in range(21):
            t = i / 20
            yv = cy - 1.3 + 2.6 * t
            zz = z + 0.26 + 0.05 * math.sin(t * math.pi * 2)
            verts += [(0.18, yv, zz), (0.52, yv, zz + 0.03)]
        for i in range(20):
            a = 2 * i
            faces.append((a, a + 2, a + 3, a + 1))
        mesh_obj("m_zmd_canopy", verts, faces, M, smooth=True, solidify=0.012)
    elif kind == "gz":              # the long folded canopy
        verts, faces = [], []
        for i in range(25):
            t = i / 24
            yv = cy - 1.45 + 2.9 * t
            zz = z + 0.2 + (0.04 if i % 2 else 0.0)
            verts += [(-0.45, yv, zz), (0.45, yv, zz + 0.02)]
        for i in range(24):
            a = 2 * i
            faces.append((a, a + 2, a + 3, a + 1))
        mesh_obj("m_gz_canopy", verts, faces, M, solidify=0.01)
        obox("m_gz_hall", 0, cy, z + 0.08, 0.7, 2.6, 0.16, 0, M)


def plinth(i, cy, L=2.7, W=1.75, H=0.86):
    """A museum plinth (1 January 2027): white, its body set back over a dark recessed base (a shadow line at the floor), a
    line of light let in under the top's overhang that grazes the body"""
    box(f"plinth_{i}_base", -W / 2 + 0.06, W / 2 - 0.06, cy - L / 2 + 0.06, cy + L / 2 - 0.06, 0.0, 0.06, bpy.data.materials["shadow_gap"])
    box(f"plinth_{i}_body", -W / 2 + 0.03, W / 2 - 0.03, cy - L / 2 + 0.03, cy + L / 2 - 0.03, 0.06, H - 0.05, MUSEUM_WHITE)
    box(f"plinth_{i}_top", -W / 2, W / 2, cy - L / 2, cy + L / 2, H - 0.05, H, MUSEUM_WHITE)
    for nm, (a0, a1, b0, b1) in {"w": (-W / 2 + 0.035, -W / 2 + 0.05, cy - L / 2 + 0.05, cy + L / 2 - 0.05),
                                 "e": (W / 2 - 0.05, W / 2 - 0.035, cy - L / 2 + 0.05, cy + L / 2 - 0.05)}.items():
        box(f"plinth_{i}_light_{nm}", a0, a1, b0, b1, H - 0.075, H - 0.05, light_emitter("plinth_light", (1.0, 0.94, 0.84), 9.0) if "plinth_light" not in bpy.data.materials else bpy.data.materials["plinth_light"])
    SCULPT.append((0, cy, W, L))
    return H


for i, (kind, cy) in enumerate(TABLES):
    plinth(i, cy) if kind == "javits" else table(i, cy)          # (3 January 2027) the models are the site's
# two benches on the axis between the tables: oiled oak on graphite, a sage felt seat
for k, by in enumerate((39.5, 61.0)):                # (3 January 2027) between the re-spaced tables
    obox(f"bench_{k}_leg_a", -1.05, by, 0.2, 0.08, 0.42, 0.4, 0, GRAPHITE)
    obox(f"bench_{k}_leg_b", 1.05, by, 0.2, 0.08, 0.42, 0.4, 0, GRAPHITE)
    obox(f"bench_{k}_top", 0, by, 0.42, 2.4, 0.48, 0.05, 0, OAK_B)
    obox(f"bench_{k}_seat", 0, by, 0.455, 2.3, 0.44, 0.02, 0, SAGE)
    SCULPT.append((0, by, 2.4, 0.48))

# ======================================================================================================================
# ART: the garden gallery, the linear garden courtyard, the oculus drum (reference images 1 and 2)
# ======================================================================================================================
GX0, GX1 = -HX - T, -58.0                   # gallery from the atrium's west wall to its end wall
GY0, GY1, GH = -4.0, 6.6, 6.5               # art wall (south), glazing (north), ceiling
KY1 = 17.4                                  # the courtyard's north edge (the canopy on columns), beyond: landscape
DC, DR, DH, OC = (-75.0, 2.5), 8.0, 11.0, 2.7  # drum centre, radius, height (11 m since 1 January 2027), (former) oculus radius
# 1 January 2027 (the owner's brief): the gallery rises to a double height with a mezzanine at its west end; a slender
# bridge leaves the mezzanine, crosses a tall antechamber and lands on a balcony inside the installation chamber
GH2 = 10.5                                  # the gallery's new height (the courtyard canopy keeps GH)
MZ, MZT, MZX0 = 4.8, 0.36, -50.0            # the mezzanine: floor level, slab depth, east edge (it runs west to the end wall)
AH2 = 8.6                                   # the antechamber's new height
BW = 0.9                                    # the bridge's half-width
SX0 = -40.5                                 # the stair's foot (it rises west along the glazing to the mezzanine)
STAIR_Y = (4.75, 6.45)                      # the stair's width, against the glass
BTIP = DC[0] + 4.2                          # the balcony's tip inside the chamber, 4.2 m from the sculpture's axis
# 31 December 2026 (pre-launch brief): the moss garden under the oculus becomes SYNAPTIC CONVERGENCE, a dark chamber
# for one suspended sculpture (drawn by the site). The drum moved 7 m west: between the gallery and the chamber an
# antechamber now holds the four drawings that hung on the drum's wall, and the light falls away as one walks in
OPY = (DC[1] - 2.45, DC[1] + 2.45)          # the opening from the gallery into the drum
OPH = 4.1                                   # under the mezzanine (its soffit is at 4.44)
box("floor_gallery", GX1 - T, GX0, GY0 - T, GY1 + 0.07, -0.3, 0.0, FLOOR)
CHAMBER = plain("chamber_charcoal", (0.034, 0.035, 0.037), 0.88)          # walls, roof: matte charcoal
CHAMBER_FLOOR = plain("chamber_floor", (0.028, 0.029, 0.031), 0.55)       # floor: charcoal, a faint satin
XO = DC[0] + math.sqrt(DR * DR - 2.45 * 2.45)                              # where the drum's inner face meets the opening
box("floor_chamber", DC[0] - DR - 1.0, XO, DC[1] - DR - 1.0, DC[1] + DR + 1.0, -0.3, 0.0, CHAMBER_FLOOR)
box("gal_wall_s", GX1 - T, GX0, GY0 - T, GY0, 0, GH2 + 0.6, CONC)
box("gal_wall_end_s", GX1 - T, GX1, GY0, OPY[0], 0, GH2, CONC)
box("gal_wall_end_n", GX1 - T, GX1, OPY[1], GY1, 0, GH2, CONC)
# the end wall between its two openings: the way into the antechamber below the mezzanine, the bridge above it
BO = (DC[1] - BW - 0.3, DC[1] + BW + 0.3, MZ + 3.0)
box("gal_wall_end_mid", GX1 - T, GX1, OPY[0], OPY[1], OPH, MZ, CONC)
box("gal_wall_end_bs", GX1 - T, GX1, OPY[0], BO[0], MZ, GH2, CONC)
box("gal_wall_end_bn", GX1 - T, GX1, BO[1], OPY[1], MZ, GH2, CONC)
box("gal_wall_end_bt", GX1 - T, GX1, BO[0], BO[1], BO[2], GH2, CONC)
# the ceiling, with a light slot washing the art wall
SL = (GY0 + 0.1, GY0 + 0.75)
box("gal_ceiling_a", GX1 - T, GX0, SL[1], GY1, GH2, GH2 + 0.6, CONC)
box("gal_ceiling_b", GX1 - T, GX0, GY0, SL[0], GH2, GH2 + 0.6, CONC)
box("gal_slot_well", GX1 - T, GX0, SL[1], SL[1] + 0.15, GH2 + 0.6, GH2 + 1.8, CONC)
# a reveal where the ceiling meets the glazing's head: the ceiling stops short, a dark line between
box("gal_ceiling_reveal", GX1, GX0, GY1 - 0.09, GY1 - 0.05, GH2 - 0.04, GH2, bpy.data.materials["shadow_gap"])
plane("glow_gal_slot", GX1, GX0, SL[0], SL[1], GH2 + 1.9, light_emitter("slot_glow", (1.0, 0.975, 0.94), 16.0))   # 30 December 2026: less sky, the low sun reads
gap_strip("ggap_s", GX1, GX0, GY0, GY0 + g)
# the glazing (25 December 2026): one continuous wall of glass, floor to ceiling, panes of 3.5 m between slender
# fins; the frame is let into the floor and the ceiling (a fine shadow line, no sill), so the garden meets the floor
# (1 January 2027) the glass rises the full double height, a slim transom where the courtyard canopy meets it; in one
# pane a door of 2.4 m opens onto the garden (a frame let into the floor, glass above its head)
DOOR = (-31.95, -29.55, 3.0)
gx = GX0
k = 0
while gx > GX1 + 0.1:
    nx = max(GX1, gx - 3.5)
    if nx < DOOR[0] and gx > DOOR[1]:
        for j, (a0, a1, z0, z1) in enumerate(((nx + 0.02, DOOR[0] - 0.03, -0.02, GH), (DOOR[1] + 0.03, gx - 0.02, -0.02, GH),
                                             (DOOR[0] + 0.03, DOOR[1] - 0.03, DOOR[2] + 0.04, GH))):
            GLASS_OBJ.append(box(f"glazing_{k}_{j}", a0, a1, GY1 - 0.012, GY1 + 0.012, z0, z1, GLASS))
        for x_ in DOOR[:2]:
            box(f"door_jamb_{x_}", x_ - 0.03, x_ + 0.03, GY1 - 0.08, GY1 + 0.06, 0.0, DOOR[2] + 0.04, MULLION)
        box("door_head", DOOR[0] - 0.03, DOOR[1] + 0.03, GY1 - 0.08, GY1 + 0.06, DOOR[2], DOOR[2] + 0.05, MULLION)
    else:
        GLASS_OBJ.append(box(f"glazing_{k}", nx + 0.02, gx - 0.02, GY1 - 0.012, GY1 + 0.012, -0.02, GH, GLASS))
    GLASS_OBJ.append(box(f"glazing_up_{k}", nx + 0.02, gx - 0.02, GY1 - 0.012, GY1 + 0.012, GH, GH2, GLASS))
    box(f"mullion_{k}", gx - 0.022, gx + 0.022, GY1 - 0.09, GY1 + 0.05, 0.0, GH2, MULLION)
    gx = nx
    k += 1
box("glazing_transom", GX1, GX0, GY1 - 0.07, GY1 + 0.03, GH - 0.03, GH + 0.03, MULLION)
box("glazing_head", GX1, GX0, GY1 - 0.05, GY1 + 0.05, GH2 - 0.03, GH2, MULLION)
box("glazing_floor_channel", GX1, GX0, GY1 - 0.03, GY1 + 0.03, -0.012, 0.002, MULLION)
# the courtyard canopy, with its rectangular openings to the sky
OPENINGS = [(-18.5, -26.5, 8.6, 15.4), (-30.5, -35.5, 9.4, 14.6), (-39.5, -47.5, 8.2, 15.8), (-50.5, -54.5, 9.6, 14.2)]
CX_A, CX_B = GX1 + 2.0, GX0
cuts = sorted(OPENINGS, key=lambda o: -o[0])
xa = CX_B
for (x0, x1, y0, y1) in cuts:
    box(f"canopy_full_{x0}", x0, xa, GY1, KY1, GH, GH + 0.55, CONC)
    box(f"canopy_s_{x0}", x1, x0, GY1, y0, GH, GH + 0.55, CONC)
    box(f"canopy_n_{x0}", x1, x0, y1, KY1, GH, GH + 0.55, CONC)
    xa = x1
box("canopy_end", CX_A, xa, GY1, KY1, GH, GH + 0.55, CONC)
for x in (-17.0, -28.5, -38.0, -49.0, -55.5):
    cyl(f"canopy_col_{x}", x, KY1 - 0.4, 0.0, GH, 0.16, CONC_LIGHT, 32)
box("court_wall_w", GX1 - T + 2.0, GX1 + 2.0, GY1, KY1 + 4.0, 0, GH + 0.55, CONC)
box("court_wall_w2", GX1 - T + 2.0, GX1 + 2.0, KY1 + 4.0, 37.0, 0, 3.1, CONC)       # (2 January 2027) out to the green wall
# (1 January 2027, the owner's brief) the courtyard becomes a still garden: one long rectangular reflecting pond of dark
# (Ando and Zumthor as a sensibility, not a model: water, concrete, olive trees, light; little else.)
PLANTER_GLOW = light_emitter("planter_glow", (1.0, 0.8, 0.56), 1.6)            # (2 January 2027) shared by the 36 planters
UPLIGHT_GLOW = light_emitter("olive_uplight_glow", (1.0, 0.8, 0.55), 0.6)
GW_UP_GLOW = light_emitter("gw_up_glow", (1.0, 0.82, 0.56), 0.8)
GARDEN_CONC = textured_stone("garden_concrete", "concrete_slab_wall", 2.2, value=1.32, sat=0.12, rough=(0.62, 0.9), bumpk=0.3)
# (2 January 2027, second pass, the owner: the water reaches farther out; a 6 x 6 grid of planters in it, gravel at
# each tree's foot, thin delicate olive trees uplit; the water blue with lights in it) The pond now runs from the terrace
# along the glazing out past the canopy, 38 m by 26 m; thirty-six warm-white concrete planters stand in it on a regular
# grid (6.6 m by 4.5 m), each with a shadow gap at the waterline, a concealed line of warm light at its base, gravel at
# the trunk's foot and two uplights; an aisle of the grid carries a floating walkway from the gallery's door to a
# platform in the middle of the water; a continuous green wall, 3.05 m (10 ft), closes the garden to the north and east.
TERR = GY1 + 1.75                                  # the terrace along the glass: from the glazing to here
GRID_X = [-20.55 - 6.6 * k for k in range(6)]      # the planters' columns (the door's aisle falls between the 2nd and 3rd)
GRID_Y = [10.6 + 4.5 * k for k in range(6)]        # their rows (the canopy's columns at y 17.0 fall between the 2nd and 3rd)
PHB = 1.0                                          # a planter's half width
POND = (GRID_X[0] + PHB + 0.85, GRID_X[-1] - PHB - 0.85, TERR + 0.3, GRID_Y[-1] + PHB + 0.9)
COPE = 0.3
GW_Y = (POND[3] + COPE + 0.35, POND[3] + COPE + 0.65)          # the green wall across the back
GW_X = (GX0 - 0.6, GX0 - 0.3)                                  # and down the east side
for nm, (a0, a1, b0, b1) in {"terrace": (GX1 + 2.0, GX0, GY1 + 0.06, POND[2] - COPE),
                             "w": (GX1 + 2.0, POND[1] - COPE, POND[2] - COPE, GW_Y[0]), "e": (POND[0] + COPE, GW_X[0], POND[2] - COPE, GW_Y[0]),
                             "n": (POND[1] - COPE, POND[0] + COPE, POND[3] + COPE, GW_Y[0])}.items():
    box(f"court_paving_{nm}", a0, a1, b0, b1, -0.02, 0.03, GARDEN_CONC)
JOINT = plain("paving_joint", (0.16, 0.155, 0.15), 0.9)
for xj in [GX0 - 3.5 * k for k in range(1, 12) if GX0 - 3.5 * k > GX1 + 2.2]:
    box(f"court_joint_{round(xj, 1)}", xj - 0.008, xj + 0.008, GY1 + 0.06, POND[2] - COPE, 0.03, 0.033, JOINT)
x0_, x1_, y0_, y1_ = POND
for nm, (a0, a1, b0, b1) in {"s": (x1_ - COPE, x0_ + COPE, y0_ - COPE, y0_), "n": (x1_ - COPE, x0_ + COPE, y1_, y1_ + COPE),
                             "e": (x0_, x0_ + COPE, y0_, y1_), "w": (x1_ - COPE, x1_, y0_, y1_)}.items():
    box(f"pond_edge_{nm}", a0, a1, b0, b1, -0.05, 0.05, GARDEN_CONC)
box("pond_bed", x1_, x0_, y0_, y1_, -0.5, -0.42, DARK_STONE)
for nm, (a0, a1, b0, b1) in {"s": (x1_, x0_, y0_, y0_ + 0.06), "n": (x1_, x0_, y1_ - 0.06, y1_),
                             "e": (x0_ - 0.06, x0_, y0_, y1_), "w": (x1_, x1_ + 0.06, y0_, y1_)}.items():
    box(f"pond_wall_{nm}", a0, a1, b0, b1, -0.45, -0.05, DARK_STONE)
plane("pond_water", x1_, x0_, y0_, y1_, -0.02, WATER, camera_visible=True).visible_shadow = True
for nm, (a0, a1, b0, b1) in {"s": (x1_ + 0.3, x0_ - 0.3, y0_ + 0.05, y0_ + 0.09), "n": (x1_ + 0.3, x0_ - 0.3, y1_ - 0.09, y1_ - 0.05),
                             "e": (x0_ - 0.09, x0_ - 0.05, y0_ + 0.3, y1_ - 0.3), "w": (x1_ + 0.05, x1_ + 0.09, y0_ + 0.3, y1_ - 0.3)}.items():
    box(f"xl_pondline_{nm}", a0, a1, b0, b1, -0.16, -0.13, light_emitter(f"pond_glow_{nm}", (1.0, 0.78, 0.5), 0.15))
# the floating walkway up the door's aisle to a platform in the middle of the water, a shadow gap beneath each
AISLE = (GRID_X[2] + PHB + 0.2, GRID_X[1] - PHB - 0.2)        # x, west to east
PLAT = (AISLE[0], AISLE[1], 23.9, 27.9)
SLABS = [("slab_cross", DOOR[0] + 0.05, DOOR[1] - 0.05, y0_ - COPE - 0.15, PLAT[2] + 0.1), ("slab_platform", PLAT[0], PLAT[1], PLAT[2], PLAT[3])]
for nm, a0, a1, b0, b1 in SLABS:
    box(nm, a0, a1, b0, b1, -0.08, 0.12, GARDEN_CONC)
    box(nm + "_shadow", a0 + 0.12, a1 - 0.12, b0 + 0.12, b1 - 0.12, -0.3, -0.08, DARK_STONE)
box("platform_bench", PLAT[0] + 0.45, PLAT[0] + 0.95, PLAT[2] + 0.6, PLAT[3] - 0.6, 0.3, 0.58, GARDEN_CONC)        # along its west side
box("platform_bench_plinth", PLAT[0] + 0.55, PLAT[0] + 0.85, PLAT[2] + 0.8, PLAT[3] - 0.8, 0.12, 0.3, DARK_STONE)
# the thirty-six planters
# (3 January 2027, the owner: the planters 6 in above the water) the rim stands 0.15 m above the water's surface (-0.02)
TREE_Z = 0.085
TRUNKS = [(gx, gy) for gy in GRID_Y for gx in GRID_X]
RIM = 0.1
PL_TOP, PL_BED = 0.13, 0.085
for i, (tx, ty) in enumerate(TRUNKS):
    # a concrete planter, its rim standing 8 cm above a bed of gravel at the tree's foot
    box(f"planter_{i}", tx - PHB, tx + PHB, ty - PHB, ty + PHB, 0.0, PL_BED, GARDEN_CONC)
    for nm, (a0, a1, b0, b1) in {"s": (tx - PHB, tx + PHB, ty - PHB, ty - PHB + RIM), "n": (tx - PHB, tx + PHB, ty + PHB - RIM, ty + PHB),
                                 "e": (tx + PHB - RIM, tx + PHB, ty - PHB + RIM, ty + PHB - RIM), "w": (tx - PHB, tx - PHB + RIM, ty - PHB + RIM, ty + PHB - RIM)}.items():
        box(f"planter_{i}_rim_{nm}", a0, a1, b0, b1, PL_BED, PL_TOP, GARDEN_CONC)
    box(f"planter_{i}_gap", tx - PHB + 0.03, tx + PHB - 0.03, ty - PHB + 0.03, ty + PHB - 0.03, -0.42, 0.0, DARK_STONE)
    box(f"planter_{i}_gravel", tx - PHB + RIM, tx + PHB - RIM, ty - PHB + RIM, ty + PHB - RIM, PL_BED, PL_BED + 0.025, GRAVEL)
    for nm, (a0, a1, b0, b1) in {"s": (tx - PHB, tx + PHB, ty - PHB - 0.04, ty - PHB - 0.01), "n": (tx - PHB, tx + PHB, ty + PHB + 0.01, ty + PHB + 0.04),
                                 "e": (tx + PHB + 0.01, tx + PHB + 0.04, ty - PHB, ty + PHB), "w": (tx - PHB - 0.04, tx - PHB - 0.01, ty - PHB, ty + PHB)}.items():
        box(f"xl_planterline_{i}_{nm}", a0, a1, b0, b1, 0.0, 0.012, PLANTER_GLOW)
    for j, (dx, dy) in enumerate(((0.42, -0.42), (-0.45, 0.38))):
        cyl(f"olive_uplight_{i}_{j}", tx + dx, ty + dy, PL_BED + 0.025, PL_BED + 0.04, 0.05, UPLIGHT_GLOW, 12)
# the green wall, across the back and down the east side
def _green_wall_mat():
    m = bpy.data.materials.new("green_wall")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 9.0; nz.inputs["Detail"].default_value = 6.0
    vo = nt.nodes.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 26.0
    mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MULTIPLY"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.010, 0.028, 0.010, 1.0)
    ramp.color_ramp.elements[1].color = (0.11, 0.2, 0.07, 1.0)
    ramp.color_ramp.elements.new(0.55).color = (0.045, 0.095, 0.032, 1.0)
    cl = nt.nodes.new("ShaderNodeTexNoise"); cl.inputs["Scale"].default_value = 1.6; cl.inputs["Detail"].default_value = 3.0
    mc = nt.nodes.new("ShaderNodeMath"); mc.operation = "MULTIPLY_ADD"; mc.inputs[1].default_value = 0.9; mc.inputs[2].default_value = 0.2
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"]); nt.links.new(tc.outputs["Object"], vo.inputs["Vector"]); nt.links.new(tc.outputs["Object"], cl.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], mx.inputs[0]); nt.links.new(vo.outputs["Distance"], mx.inputs[1])
    mm = nt.nodes.new("ShaderNodeMath"); mm.operation = "MULTIPLY"
    nt.links.new(cl.outputs["Fac"], mc.inputs[0]); nt.links.new(mx.outputs[0], mm.inputs[0]); nt.links.new(mc.outputs[0], mm.inputs[1])
    nt.links.new(mm.outputs[0], ramp.inputs["Fac"]); nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.78
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.6
    nt.links.new(vo.outputs["Distance"], bump.inputs["Height"]); nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m
GREEN_WALL = _green_wall_mat()
# (3 January 2027, the owner: the green wall becomes board-formed concrete, at its real scale, with minimal planting at
# its foot and uplighting) the walls are baked as their own group (bake4: "bfwall") in a plain mid-grey; the site lays
# the boards over them at their true size (150 mm boards, staggered 2.4 m lengths, tie holes on a 600 x 450 mm grid)
BF_CONC = plain("board_formed", (0.50, 0.49, 0.47), 0.86)
box("bf_wall_n", GX1 + 2.0, GW_X[1], GW_Y[0], GW_Y[1], 0.0, 3.05, BF_CONC)
box("bf_wall_e", GW_X[0], GW_X[1], KY1, GW_Y[0], 0.0, 3.05, BF_CONC)
box("bf_wall_w", GX1 + 2.0, GX1 + 2.06, TERR, GW_Y[0], 0.0, 3.05, BF_CONC)           # a board-formed face on the court's west wall
# a narrow bed of gravel at the foot of each wall, with a few low grasses between the uplights
box("bf_bed_n", GX1 + 2.3, GW_X[0] - 0.05, GW_Y[0] - 0.3, GW_Y[0], 0.0, 0.035, GRAVEL)
box("bf_bed_e", GW_X[0] - 0.3, GW_X[0], KY1 + 0.3, GW_Y[0] - 0.3, 0.0, 0.035, GRAVEL)
box("bf_bed_w", GX1 + 2.06, GX1 + 2.34, TERR + 0.2, GW_Y[0] - 0.3, 0.0, 0.035, GRAVEL)
BF_GRASS = [(GX0 - 2.75 - 2.3 * k, GW_Y[0] - 0.15) for k in range(40) if GX0 - 2.75 - 2.3 * k > GX1 + 2.8]
BF_GRASS += [(GW_X[0] - 0.15, KY1 + 2.35 + 2.3 * k) for k in range(20) if KY1 + 2.35 + 2.3 * k < GW_Y[0] - 0.8]
BF_GRASS += [(GX1 + 2.2, TERR + 2.15 + 2.3 * k) for k in range(20) if TERR + 2.15 + 2.3 * k < GW_Y[0] - 0.8]
box("court_paving_back", GX1 + 2.0, GW_X[1], GW_Y[1], GW_Y[1] + 1.2, -0.02, 0.03, GARDEN_CONC)
GW_LIGHTS = [(GX0 - 1.6 - 2.3 * k, GW_Y[0] - 0.22, 0) for k in range(40) if GX0 - 1.6 - 2.3 * k > GX1 + 2.6]
GW_LIGHTS += [(GW_X[0] - 0.22, KY1 + 1.2 + 2.3 * k, 1) for k in range(20) if KY1 + 1.2 + 2.3 * k < GW_Y[0] - 0.6]
GW_LIGHTS += [(GX1 + 2.3, TERR + 1.0 + 2.3 * k, 2) for k in range(20) if TERR + 1.0 + 2.3 * k < GW_Y[0] - 0.6]
for k, (xg, yg, side) in enumerate(GW_LIGHTS):
    cyl(f"gw_uplight_{k}", xg, yg, 0.03, 0.045, 0.05, GW_UP_GLOW, 12)

# ---------------------------------------------------------------- the drum with its oculus
DA = math.asin(2.45 / DR)                    # half-angle of the opening, seen from the drum's centre
ring("drum_wall", DC[0], DC[1], DR, DR + 0.9, 0.0, DH, CHAMBER, a0=DA, a1=2 * math.pi - DA, n=160)
ring("drum_lintel", DC[0], DC[1], DR, DR + 0.9, AH2, DH, CHAMBER, a0=-DA - 0.002, a1=DA + 0.002, n=24)
cyl("drum_roof", DC[0], DC[1], DH, DH + 0.7, DR + 0.9, CHAMBER, verts=160)       # closed: no oculus, no daylight
# (3 January 2027, the owner: a red glow, hidden light at the floor washing up the walls, as a James Turrell room) a slot
# of red light runs round the foot of the wall behind a low dark lip: the source is never seen, the wall rises out of
# a red glow that fades upward and the floor's edge takes a little of it
ring("drum_cove_lip", DC[0], DC[1], DR - 0.42, DR - 0.34, 0.0, 0.16, bpy.data.materials["shadow_gap"], a0=DA + 0.03, a1=2 * math.pi - DA - 0.03, n=160)
ring("drum_cove_light", DC[0], DC[1], DR - 0.33, DR - 0.02, -0.02, 0.005, light_emitter("drum_cove", (1.0, 0.09, 0.04), 30.0), a0=DA + 0.03, a1=2 * math.pi - DA - 0.03, n=160)
# the short passage from the gallery's end wall to the drum
PX0, PX1 = GX1 - T, DC[0] + DR * math.cos(DA) - 0.4
# (1 January 2027) the antechamber rises to 8.6 m: the bridge crosses it on the axis, and two slots of sky along its walls
# let daylight run down the drawings and past the bridge
box("passage_wall_s", PX1, PX0, OPY[0] - 0.5, OPY[0], 0, AH2 + 0.5, CONC)
box("passage_wall_n", PX1, PX0, OPY[1], OPY[1] + 0.5, 0, AH2 + 0.5, CONC)
box("passage_ceiling", PX1, PX0, OPY[0] + 0.7, OPY[1] - 0.7, AH2, AH2 + 0.5, CONC)
for nm, (a0, a1) in {"s": (OPY[0], OPY[0] + 0.7), "n": (OPY[1] - 0.7, OPY[1])}.items():
    box(f"ante_well_{nm}_a", PX1, PX0, a0 - 0.12 if nm == "s" else a1, a0 if nm == "s" else a1 + 0.12, AH2, AH2 + 1.4, CONC)
    box(f"ante_well_{nm}_b", PX1, PX0, a1 if nm == "s" else a0 - 0.12, a1 + 0.12 if nm == "s" else a0, AH2 + 0.5, AH2 + 1.4, CONC)
    plane(f"glow_ante_{nm}", PX1, PX0, a0, a1, AH2 + 1.5, light_emitter(f"ante_glow_{nm}", (1.0, 0.97, 0.92), 7.0))
box("floor_passage", XO, PX0, OPY[0] - 0.5, OPY[1] + 0.5, -0.3, 0.0, FLOOR)
gap_strip("pgap_s", XO, PX0, OPY[0], OPY[0] + g)
gap_strip("pgap_n", XO, PX0, OPY[1] - g, OPY[1])

# ---------------------------------------------------------------- the mezzanine, its stair, the bridge (1 January 2027)
MZ_Y = (GY0, GY1 - 0.06)
box("mezz_floor", GX1, MZX0, MZ_Y[0], MZ_Y[1], MZ - 0.03, MZ, FLOOR)
box("mezz_slab", GX1, MZX0, MZ_Y[0], MZ_Y[1], MZ - MZT, MZ - 0.03, CEIL_WHITE)
# the slab's edge: a crisp white face with a fine dark reveal along it, a line of light let into the soffit behind it
box("mezz_reveal", MZX0 - 0.004, MZX0 + 0.03, MZ_Y[0], MZ_Y[1], MZ - 0.19, MZ - 0.15, bpy.data.materials["shadow_gap"])
box("mezz_linelight", MZX0 + 0.18, MZX0 + 0.24, MZ_Y[0] + 0.3, MZ_Y[1] - 0.3, MZ - MZT - 0.006, MZ - MZT, LINE_LIGHT)
# the floor meets the walls on the mezzanine as below: a fine shadow gap at their foot
box("mgap_s", GX1, MZX0, GY0, GY0 + g, MZ, MZ + 0.004, bpy.data.materials["shadow_gap"])
box("mgap_w", GX1, GX1 + g, GY0, BO[0], MZ, MZ + 0.004, bpy.data.materials["shadow_gap"])
box("mgap_wn", GX1, GX1 + g, BO[1], MZ_Y[1], MZ, MZ + 0.004, bpy.data.materials["shadow_gap"])
# two slender columns carry the slab's free edge
for cy_ in (0.4, 4.3):
    cyl(f"mezz_col_{cy_}", MZX0 + 0.55, cy_, 0.0, MZ - MZT, 0.12, MUSEUM_WHITE, 32)
# the guard: frameless glass in a channel let into the slab's edge, a slim stainless rail on top; open where the stair arrives
GZ = 1.07


def guard(name, a, b, z0a, z0b, h=GZ, rail=True):
    """A glass guard from a to b (plan points), its foot rising from z0a to z0b (for a stair), with a stainless cap rail"""
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    nx_, ny_ = -dy / L * 0.01, dx / L * 0.01
    verts = [(ax - nx_, ay - ny_, z0a), (bx - nx_, by - ny_, z0b), (bx - nx_, by - ny_, z0b + h), (ax - nx_, ay - ny_, z0a + h),
             (ax + nx_, ay + ny_, z0a), (bx + nx_, by + ny_, z0b), (bx + nx_, by + ny_, z0b + h), (ax + nx_, ay + ny_, z0a + h)]
    faces = [(0, 1, 2, 3), (5, 4, 7, 6), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    GLASS_OBJ.append(mesh_obj(name, verts, faces, GLASS, recalc=True))
    if rail:
        r_ = 0.016                                       # (2 January 2027) a slender dark bronze rail
        verts = [(ax - nx_ * 2.2, ay - ny_ * 2.2, z0a + h), (bx - nx_ * 2.2, by - ny_ * 2.2, z0b + h),
                 (bx - nx_ * 2.2, by - ny_ * 2.2, z0b + h + 2 * r_), (ax - nx_ * 2.2, ay - ny_ * 2.2, z0a + h + 2 * r_),
                 (ax + nx_ * 2.2, ay + ny_ * 2.2, z0a + h), (bx + nx_ * 2.2, by + ny_ * 2.2, z0b + h),
                 (bx + nx_ * 2.2, by + ny_ * 2.2, z0b + h + 2 * r_), (ax + nx_ * 2.2, ay + ny_ * 2.2, z0a + h + 2 * r_)]
        mesh_obj(name + "_rail", verts, faces, DARK_BRONZE, recalc=True)


guard("mezz_guard", (MZX0 + 0.07, MZ_Y[0] + 0.02), (MZX0 + 0.07, STAIR_Y[0] - 0.08), MZ, MZ)
box("mezz_guard_shoe", MZX0 + 0.03, MZX0 + 0.11, MZ_Y[0], STAIR_Y[0] - 0.06, MZ - 0.005, MZ + 0.02, MULLION)
# the stair: a folded plate of white concrete, two flights of fourteen risers with a landing, against the glazing;
# a glass guard on its open side
NR, RISE, GOING = 14, MZ / 28, 0.3
FL = (NR - 1) * GOING                                   # a flight's run
LAND = STAIR_Y[1] - STAIR_Y[0]                          # a square landing
X_L0, X_L1 = SX0 - FL, SX0 - FL - LAND                  # the landing's east and west edges
X_TOP = X_L1 - FL                                       # where the stair arrives (the mezzanine's edge)
assert abs(X_TOP - MZX0) < 0.05, (X_TOP, MZX0)
prof = [(SX0 + 0.0, 0.0)]
x_, z_ = SX0, 0.0
for k in range(NR):                                     # flight one
    z_ += RISE; prof.append((x_, z_))
    if k < NR - 1:
        x_ -= GOING; prof.append((x_, z_))
prof.append((X_L1, z_))                                  # the landing
x_ = X_L1
for k in range(NR):                                     # flight two
    z_ += RISE; prof.append((x_, z_))
    if k < NR - 1:
        x_ -= GOING; prof.append((x_, z_))
# the soffit: a smooth slab under each flight and the landing, 0.2 m below the nosings, back down to the foot
TH = 0.2
pitch = RISE / GOING
prof += [(X_TOP, MZ - MZT), (X_L1, MZ / 2 - TH * 1.15), (X_L0, MZ / 2 - TH * 1.15), (SX0 - 0.35, 0.0)]
yv0, yv1 = STAIR_Y
verts = [(x, yv0, z) for (x, z) in prof] + [(x, yv1, z) for (x, z) in prof]
n_ = len(prof)
# every face outward, from the profile's winding: anticlockwise in (x, z) (positive area) gives the y0 face, listed in
# order, a normal toward -y; the sides then run each shared edge the other way, and the y1 face is the y0 face reversed
area = 0.5 * sum(prof[i][0] * prof[(i + 1) % n_][1] - prof[(i + 1) % n_][0] * prof[i][1] for i in range(n_))
f0 = list(range(n_)) if area > 0 else list(range(n_))[::-1]
faces = [tuple(f0), tuple(n_ + i for i in f0[::-1])]
for k in range(n_):
    i, j = f0[k], f0[(k + 1) % n_]
    faces.append((j, i, n_ + i, n_ + j))
# (2 January 2027) no longer a folded plate: thin treads floating on two slender dark steel stringers set in from the
# edges, a fine shadow gap at each nosing, a landing slab, warm light concealed under every third tread's nosing
STRINGER = plain("stringer_steel", (0.03, 0.03, 0.032), 0.45, 0.7)
TT = 0.05                                               # tread thickness
def flight(name, x_start, z0):
    for k in range(NR - 1):
        xa, xb = x_start - (k + 1) * GOING - 0.02, x_start - k * GOING + 0.015
        zt = z0 + (k + 1) * RISE
        box(f"{name}_tread_{k}", xa, xb, yv0 + 0.02, yv1 - 0.02, zt - TT, zt, MUSEUM_WHITE)
        if k % 3 == 1:
            box(f"xl_{name}_treadlight_{k}", xb - 0.06, xb - 0.03, yv0 + 0.12, yv1 - 0.12, zt - TT - 0.012, zt - TT - 0.004, LINE_LIGHT)
    for yy in (yv0 + 0.28, yv1 - 0.28):                 # the stringers: 15 mm plates, 0.2 m deep, along the pitch line
        x0s, x1s = x_start, x_start - (NR - 1) * GOING
        za, zb = z0 + RISE - TT - 0.01, z0 + NR * RISE - TT - 0.01
        verts_ = [(x0s, yy - 0.0075, za), (x1s, yy - 0.0075, zb), (x1s, yy - 0.0075, zb - 0.2), (x0s, yy - 0.0075, za - 0.2),
                  (x0s, yy + 0.0075, za), (x1s, yy + 0.0075, zb), (x1s, yy + 0.0075, zb - 0.2), (x0s, yy + 0.0075, za - 0.2)]
        fc = [(0, 1, 2, 3), (5, 4, 7, 6), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
        mesh_obj(f"{name}_stringer_{yy:.2f}", verts_, fc, STRINGER, recalc=True)
flight("stair_f1", SX0, 0.0)
box("stair_landing", X_L1, X_L0 + 0.015, yv0 + 0.02, yv1 - 0.02, MZ / 2 - 0.08, MZ / 2, MUSEUM_WHITE)
flight("stair_f2", X_L1, MZ / 2)
box("stair_foot_post", SX0 - 0.05, SX0 + 0.02, yv0 + 0.25, yv1 - 0.25, 0.0, RISE - TT, STRINGER)   # the first stringers' seat
# the guard along the open side: one glass panel per flight (raked) and one at the landing; a stainless rail atop
nos = lambda x: RISE * (1 + (SX0 - x) / GOING)          # nosing line of flight one
guard("stair_guard_1", (SX0 - 0.15, yv0 + 0.03), (X_L0, yv0 + 0.03), 0.17, MZ / 2)
guard("stair_guard_l", (X_L0, yv0 + 0.03), (X_L1, yv0 + 0.03), MZ / 2, MZ / 2)
guard("stair_guard_2", (X_L1, yv0 + 0.03), (X_TOP + 0.05, yv0 + 0.03), MZ / 2, MZ)
# a line of light at the foot of the glazing beside the stair, washing the treads (concealed in the floor channel)
# the bridge: a steel box 0.22 m deep, frameless glass guards in channels with a line of light in each, a fine shadow
# gap between the deck and its edge
BX0, BX1 = BTIP, GX1                                    # west (the balcony's tip) to east (the mezzanine)
box("bridge_floor", BX0, BX1, DC[1] - BW, DC[1] + BW, MZ - 0.03, MZ, FLOOR)
box("bridge_box", BX0, BX1, DC[1] - BW + 0.02, DC[1] + BW - 0.02, MZ - 0.22, MZ - 0.03, CEIL_WHITE)
for sgn in (-1, 1):
    yb = DC[1] + sgn * (BW - 0.06)
    guard(f"bridge_guard_{sgn}", (BX0 + 0.04, yb), (BX1, yb), MZ, MZ)
    box(f"bridge_shoe_{sgn}", BX0, BX1, yb - 0.04, yb + 0.04, MZ - 0.25, MZ + 0.025, MULLION)
    box(f"bridge_linelight_{sgn}", BX0 + 0.05, BX1, yb - 0.055 * sgn - 0.01, yb - 0.055 * sgn + 0.01, MZ, MZ + 0.012, LINE_LIGHT)
guard("bridge_guard_tip", (BX0 + 0.06, DC[1] - BW + 0.06), (BX0 + 0.06, DC[1] + BW - 0.06), MZ, MZ)
box("bridge_shoe_tip", BX0, BX0 + 0.1, DC[1] - BW, DC[1] + BW, MZ - 0.25, MZ + 0.025, MULLION)
# the bridge's ends rest on the end wall and on the chamber's wall; between, a shadow gap where it meets each
# the upper level for the site's collision grid (bake4.py makes a second layer from it): (name, x0, x1, y0, y1, z at x0,
# z at x1, room). Ramps are the stairs' flights; "foot" is floor at the stair's foot, on both levels, where one level
# hands over to the other
UPPER = [("mezz", GX1, MZX0, MZ_Y[0] + 0.02, MZ_Y[1], MZ, MZ, 3),
         ("stair2", MZX0, X_L1, STAIR_Y[0] + 0.05, STAIR_Y[1], MZ, MZ / 2, 3),
         ("landing", X_L1, X_L0, STAIR_Y[0] + 0.05, STAIR_Y[1], MZ / 2, MZ / 2, 3),
         ("stair1", X_L0, SX0 + 0.15, STAIR_Y[0] + 0.05, STAIR_Y[1], MZ / 2, 0.0, 3),
         ("foot", SX0 + 0.15, SX0 + 1.9, STAIR_Y[0] - 0.6, STAIR_Y[1], 0.0, 0.0, 3),
         ("bridge", BTIP + 0.08, GX1, DC[1] - BW + 0.1, DC[1] + BW - 0.1, MZ, MZ, 4)]
# on the ground, the stair's footprint is closed (no headroom beneath it) but for its first treads, which belong to both
STAIR_BLOCK0 = (MZX0, SX0 - 0.75, STAIR_Y[0], STAIR_Y[1] + 0.12)
STAIR_FOOT0 = (SX0 - 0.75, SX0 + 0.15, STAIR_Y[0] + 0.05, STAIR_Y[1])


# the outside of everything west and north: a landscape, so no window and no opening looks onto nothing
box("land_north", -150.0, -12.0, KY1, 150.0, -0.3, -0.04, GRAVEL)          # (1 January 2027) pale gravel under the olives
# the garden's edge beyond the canopy: a low seat wall in pale concrete, the landscape open beyond it
box("garden_seat_wall", GX1 + 1.5, -AW - T, 21.6, 22.1, -0.04, 0.46, CONC_LIGHT)
box("land_west", -150.0, -86.0, -60.0, KY1, -0.3, -0.04, GRAVEL)

# ---------------------------------------------------------------- plants and rocks (CC0 Poly Haven models)
PROTOS = {}
TRI_BUDGET = {"island_tree_01": 260000, "island_tree_02": 220000, "island_tree_03": 240000, "tree_small_02": 200000,
              "jacaranda_tree": 200000, "searsia_lucida": 80000}


def proto(asset):
    if asset in PROTOS:
        return PROTOS[asset]
    cands = glob.glob(os.path.join(VEG, asset, "**", "*.gltf"), recursive=True)
    if not cands:
        print("[veg] missing", asset, flush=True)
        PROTOS[asset] = None
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=sorted(cands)[-1])
    new = [o for o in bpy.data.objects if o not in before]
    new_names = [o.name for o in new]
    meshes = [o for o in new if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    budget = TRI_BUDGET.get(asset, 120000)
    if len(ob.data.polygons) > budget:
        md = ob.modifiers.new("dec", "DECIMATE")
        md.ratio = budget / len(ob.data.polygons)
        bpy.ops.object.modifier_apply(modifier="dec")
    keep = ob.name
    for nm in new_names:
        o = bpy.data.objects.get(nm)
        if o is not None and nm != keep:
            bpy.data.objects.remove(o, do_unlink=True)
    vs = np.array([v.co[:] for v in ob.data.vertices])
    lo, hi = vs.min(0), vs.max(0)
    ob.data.transform(Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))
    ob.name = "proto_" + asset
    ob["h"] = float(hi[2] - lo[2])
    ob.hide_render = True
    ob.hide_viewport = True
    PROTOS[asset] = ob
    return ob


def put(asset, x, y, height, rot_deg=None, z=0.0, squash=1.0):
    p = proto(asset)
    if p is None:
        return None
    o = p.copy()                     # a linked duplicate: shares the mesh
    bpy.context.collection.objects.link(o)
    o.hide_render = False
    o.hide_viewport = False
    s = height / max(0.01, p["h"])
    o.scale = (s, s, s * squash)
    o.rotation_euler = (0, 0, math.radians(rot_deg if rot_deg is not None else random.uniform(0, 360)))
    o.location = (x, y, z)
    return o


# (1 January 2027) olive trees, generated (tools/museum/olive.py: Poly Haven has no olive tree), in place of every
# tree in the courtyard and the landscape beyond it; in the beds only gravel beneath them. The landscape keeps a few
# low shrubs and two stones, and nothing else
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olive  # noqa: E402
for k, (seed, hh) in enumerate(((3, 6.0), (8, 6.8), (21, 5.4))):
    o_ = olive.make_olive(seed, f"proto_olive_{k}", height=hh)
    o_.hide_render = True
    o_.hide_viewport = True
    PROTOS[f"olive_{k}"] = o_
# (2 January 2027) the garden's trees: thin, delicate young olives (one or two slender stems, an airy crown)
for k, (seed, hh, st) in enumerate(((41, 4.8, 1), (57, 5.2, 2), (73, 4.5, 1))):
    o_ = olive.make_olive(seed, f"proto_olive_thin_{k}", height=hh, leafiness=1.05, girth=0.4, stems=st, leaf=0.55, spread=0.72)
    o_.hide_render = True
    o_.hide_viewport = True
    PROTOS[f"olive_thin_{k}"] = o_
for i, (tx, ty) in enumerate(TRUNKS):
    put(f"olive_thin_{i % 3}", tx, ty, 4.4 + 0.9 * ((i * 7) % 5) / 4, (i * 53) % 360, z=TREE_Z)
for k, (gx_, gy_) in enumerate(BF_GRASS):                 # (3 January 2027) the minimal planting at the walls' foot
    put("grass_medium_01" if k % 2 else "grass_medium_02", gx_, gy_, 0.45 + 0.12 * ((k * 5) % 3) / 2, (k * 67) % 360, z=0.03)
# (2 January 2027) the landscape's olives beyond the garden (those that stood where the pond now runs are gone)
for (x, y, h, a) in ((-61.0, 25.0, 6.6, 0), (-26.0, 41.0, 8.2, 1), (-38.0, 43.0, 7.2, 2), (-57.0, 44.0, 8.4, 0),
                     (-66.0, 46.0, 6.0, 2), (-68.0, 34.0, 7.4, 1), (-46.0, 52.0, 8.6, 0), (-72.0, 22.0, 6.2, 2)):
    put(f"olive_{a}", x, y, h)
for (x, y, h) in ((-64.0, 19.5, 1.0),):
    put(random.choice(["shrub_02", "shrub_03", "shrub_04"]), x, y, h)
m = put("mountainside", -40.0, 140.0, 38.0, 0, z=-2.0)
if m is not None:
    m.scale = (m.scale[0] * 2.2, m.scale[1] * 1.2, m.scale[2])
    m.data.materials.clear() if False else None

# the chamber: no garden (31 December 2026). The sculpture is drawn by the site; for the bake its own light is stood in for
# by two soft emitters where it hangs (never seen by the camera, never casting shadow): a teal core and a little
# amber, so the floor and the curved wall carry its glow
SC_Z = 5.0                                                   # the sculpture's centre height (5.0 since 1 January 2027: it rises with the chamber)
SCULPT_GLOW = []
for nm, (dx, dy, dz, r, col, st) in {"glow_sculpt": (0.0, 0.0, 0.0, 0.9, (0.16, 0.62, 0.60), 2.2),
                                    "glow_sculpt_warm": (0.5, -0.35, -0.55, 0.35, (1.0, 0.52, 0.22), 2.0)}.items():
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=r, location=(DC[0] + dx, DC[1] + dy, SC_Z + dz))
    o = bpy.context.object
    o.name = nm
    o.data.materials.append(light_emitter(nm + "_mat", col, st))
    o.visible_camera = False
    o.visible_shadow = False
    SCULPT_GLOW.append(o)

# ======================================================================================================================
# CONCEPTS: the long white room with one curved wall
# ======================================================================================================================
CX0, CX1, CY0, CY1, CH, CA = HX + T, 51.0, -10.0, 16.0, 9.0, 3.8
box("floor_concepts", CX0, CX1 + T, CY0 - T, CY1 + T, -0.3, 0.0, FLOOR)
box("concepts_wall_s", CX0, CX1 + T, CY0 - T, CY0, 0, CH, PLAST)
box("concepts_wall_e", CX1, CX1 + T, CY0 - T, CY1 + T, 0, CH, PLAST)
cy_of = lambda x: CY1 - CA * math.sin(math.pi * (x - CX0) / (CX1 - CX0))
NC = 72
verts, faces = [], []
for i in range(NC + 1):
    x = CX0 + (CX1 - CX0) * i / NC
    y = cy_of(x)
    verts += [(x, y, 0), (x, y, CH), (x, CY1 + T, 0), (x, CY1 + T, CH)]
for i in range(NC):
    a, b2 = 4 * i, 4 * (i + 1)
    faces += [(a, b2, b2 + 1, a + 1), (a + 2, a + 3, b2 + 3, b2 + 2), (a + 1, b2 + 1, b2 + 3, a + 3)]
mesh_obj("concepts_curved_wall", verts, faces, PLAST, smooth=True)
# the roof (30 December 2026, after the owner's inspiration images): a solid white ceiling pierced by seven octagonal light
# wells of different sizes, each a deep shaft open to the sky. The high sun falls down every well as a shaft and lands
# as a pool on the floor (the largest on the table of models); between the wells the ceiling is in shade. Replaces the
# fin grid under glass of 26 December, which lit the room evenly from everywhere
WELLS = [(33.5, 5.0, 2.4), (22.0, 7.0, 1.5), (26.5, 0.5, 1.1), (43.0, 6.5, 1.9), (47.0, -0.5, 1.2), (38.5, 9.5, 1.0),
         (28.5, 10.0, 1.3)]                              # centre x, y; radius of the octagon's corners
WELL_DEPTH = 1.8                                         # from the ceiling to the top of the shaft
OCT = [math.pi / 8 + k * math.pi / 4 for k in range(8)]  # flat sides facing the walls
roof = box("concepts_roof", CX0, CX1 + T, CY0 - T, CY1 + T, CH, CH + 0.6, PLAST)
for k, (wx, wy, wr) in enumerate(WELLS):
    vs = [(wx + wr * math.cos(a), wy + wr * math.sin(a), z) for z in (CH - 0.2, CH + 0.8) for a in OCT]
    fs = [tuple(range(7, -1, -1)), tuple(range(8, 16))] + [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8)]
    cut = mesh_obj(f"well_cut_{k}", vs, fs, PLAST)
    md = roof.modifiers.new(f"well_{k}", "BOOLEAN")
    md.operation = "DIFFERENCE"
    md.solver = "EXACT"
    md.object = cut
    bpy.context.view_layer.objects.active = roof
    bpy.ops.object.modifier_apply(modifier=md.name)
    bpy.data.objects.remove(cut, do_unlink=True)
    ring(f"well_shaft_{k}", wx, wy, wr, wr + 0.2, CH + 0.6, CH + WELL_DEPTH, PLAST, a0=OCT[0], a1=OCT[0] + 2 * math.pi, n=8,
         smooth=False)
    # the sky at the top of the shaft (never seen by the camera: the site draws its own sky there)
    vs = [(wx + wr * math.cos(a), wy + wr * math.sin(a), CH + WELL_DEPTH + 0.05) for a in OCT]
    gl = mesh_obj(f"glow_well_{k}", vs, [tuple(range(7, -1, -1))], light_emitter(f"well_glow_{k}", (1.0, 0.97, 0.92), 6.0))
    gl.visible_camera = False
    gl.visible_shadow = False
gap_strip("cgap_s", CX0, CX1, CY0, CY0 + g)
gap_strip("cgap_e", CX1 - g, CX1, CY0, CY1)
# one long table of white house models
cyT = 1.0
obox("ctable_top", 34.0, cyT, 0.84, 6.0, 1.3, 0.12, 0, CONC_LIGHT)
obox("ctable_base", 34.0, cyT, 0.39, 3.8, 0.5, 0.78, 0, CONC_LIGHT)
SCULPT.append((34.0, cyT, 6.0, 1.3))
for k, (cx, w, d, h, ang) in enumerate(((31.6, 0.7, 0.42, 0.16, 0.0), (32.8, 0.46, 0.7, 0.3, 0.3), (34.0, 0.8, 0.36, 0.12, 0.0),
                                        (35.2, 0.5, 0.55, 0.24, -0.2), (36.4, 0.66, 0.4, 0.2, 0.1))):
    obox(f"cmodel_{k}", cx, cyT, 0.9 + h / 2, w, d, h, ang, MODELW)
    obox(f"cmodel_{k}_b", cx + 0.12, cyT - 0.1, 0.9 + h * 0.75, w * 0.6, d * 0.7, h * 0.5, ang, MODELW)

# ======================================================================================================================
# frames: thin black frames, white mats; the site lays the drawing or artwork onto the paper (any proportion fits:
# it is set within the paper, so a slot can take a different project without a new render)
# ======================================================================================================================
FRAMES = []


def frame(fid, cx, cy, cz, w, h, nx, ny, room, depth=0.036, border=0.024, mat_frac=0.075, float_frame=False):
    r = (-ny, nx)                                   # the viewer's right, facing the wall
    ang = math.atan2(r[1], r[0])
    mat_w = max(0.08, mat_frac * max(w, h))
    if float_frame:                                 # (2 January 2027) a panel floats in a slim dark tray: no white mat
        mat_w, border = 0.022, 0.012
    W, H = w + 2 * (mat_w + border), h + 2 * (mat_w + border)

    def part(name, off, zc, sx, sz, d, m):
        px_, py_ = cx + r[0] * off + nx * d / 2, cy + r[1] * off + ny * d / 2
        return obox(name, px_, py_, cz + zc, sx, d, sz, ang, m)
    part(f"{fid}_frame_t", 0, H / 2 - border / 2, W, border, depth, FRAME_BLACK)
    part(f"{fid}_frame_b", 0, -H / 2 + border / 2, W, border, depth, FRAME_BLACK)
    part(f"{fid}_frame_l", -W / 2 + border / 2, 0, border, H - 2 * border, depth, FRAME_BLACK)
    part(f"{fid}_frame_r", W / 2 - border / 2, 0, border, H - 2 * border, depth, FRAME_BLACK)
    part(f"{fid}_mat", 0, 0, W - 2 * border, H - 2 * border, depth * 0.45, FRAME_BLACK if float_frame else MAT_WHITE)
    part(f"{fid}_paper", 0, 0, w, h, depth * 0.45 + 0.01, PAPER)     # 10 mm proud of the mat: no depth fighting at a distance
    d = depth * 0.45 + 0.011

    def pt(off, zc, dd):
        return [round(cx + r[0] * off + nx * dd, 4), round(cy + r[1] * off + ny * dd, 4), round(cz + zc, 4)]
    q = [pt(-w / 2, -h / 2, d), pt(w / 2, -h / 2, d), pt(w / 2, h / 2, d), pt(-w / 2, h / 2, d)]
    o = [pt(-W / 2, -H / 2, depth), pt(W / 2, -H / 2, depth), pt(W / 2, H / 2, depth), pt(-W / 2, H / 2, depth)]
    FRAMES.append({"id": fid, "room": room, "picture": q, "outer": o, "w": round(w, 4), "h": round(h, 4),
                   "centre": pt(0, 0, d), "normal": [nx, ny, 0]})
    return o


def row(sizes, a0, a1):
    """centres along a wall from a0 to a1, even gaps; sizes are picture (w, h)"""
    outer = [w + 2 * (max(0.08, 0.075 * max(w, h)) + 0.024) for (w, h) in sizes]
    gap = (abs(a1 - a0) - sum(outer)) / (len(sizes) + 1)
    s = 1 if a1 > a0 else -1
    x, cs = a0 + s * gap, []
    for ow in outer:
        cs.append(x + s * ow / 2)
        x += s * (ow + gap)
    return cs, gap


# Architecture: twenty slots on the long walls (L: landscape 4.6 x 1.95 m, P: portrait 1.75 x 3.9 m), the featured
# slot (Javits) on the end wall, 2.7 x 7.03 m. Slot order runs from the entrance toward the end wall.
L_, P_ = (4.6, 1.95), (1.75, 3.9)
# (2 January 2027) the projects without an image (Tysons Galleria, St. Anthony, Foothill Recovery, Penn Street) are
# removed at the owner's request: their frames go, the others keep their slot names and spread along the walls
WEST = [("w1", "L"), ("w2", "P"), ("w3", "L"), ("w4", "L"), ("w5", "L"), ("w7", "L"), ("w8", "L"), ("w10", "L")]
EAST = [("e1", "L"), ("e2", "L"), ("e3", "L"), ("e5", "L"), ("e6", "L"), ("e7", "P"), ("e8", "L"), ("e9", "L")]
ACZ = 2.8
for side, pattern, nx in (("w", WEST, 1.0), ("e", EAST, -1.0)):
    sizes = [L_ if c == "L" else P_ for (_, c) in pattern]
    cs, gap = row(sizes, AY0 + 2.6, AY1 - 2.0)
    print(f"[frames] arch {side} gap {gap:.2f} m", flush=True)
    for ((sid, _), (w, h), cyy) in zip(pattern, sizes, cs):
        frame(f"arch_{sid}", -AW if side == "w" else AW, cyy, ACZ, w, h, nx, 0.0, "architecture")
frame("arch_end", 0.0, AY1, 4.75, 2.7, 2.7 / 0.3843, 0.0, -1.0, "architecture")


def picture_light(name, loc, target, power, cone_deg, blend=0.55):
    """A warm gallery spot (3000 K) aimed at a work: each project gets its own pool of light."""
    bpy.ops.object.light_add(type="SPOT", location=loc)
    o = bpy.context.object
    o.name = name
    o.data.energy = power
    o.data.color = (1.0, 0.83, 0.64)
    o.data.spot_size = math.radians(cone_deg)
    o.data.spot_blend = blend
    o.data.shadow_soft_size = 0.06
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


# the Javits model on its plinth: one soft spot from the vault (1 January 2027)
JAV_Y = dict(TABLES)["javits"]
picture_light("plight_model_javits", (0.0, JAV_Y - 2.4, ASPR - 0.35), (0.0, JAV_Y, 1.0), 300, 48)
for f in FRAMES:
    if f["room"] != "architecture":
        continue
    c, n = Vector(f["centre"]), Vector(f["normal"])
    if f["id"] == "arch_end":
        for sx in (-1, 1):
            picture_light(f"plight_end_{sx}", (sx * 2.6, AY1 - 4.6, 8.4), (sx * 0.35, AY1, 4.6), 620, 34)
        continue
    portrait = f["h"] > f["w"]
    picture_light(f"plight_{f['id']}", (c.x + n.x * 2.7, c.y, ASPR - 0.35), (c.x, c.y, c.z - 0.1), 380 if portrait else 470,
                  40 if portrait else 62)

# Art (2 January 2027, the owner's brief: a stronger presence, a hierarchy of scale, placement, light and space). The
# display sizes below are exhibition sizes (the works' own dimensions stay as recorded in works.json). Along the double-
# height wall, east to west: an opening painting large; a close pair; a single; a stacked pair; the three Ink Rain
# portraits enlarged as a close row; a single; the oak panel at 1.83 m (6 ft), alone, its height answering the room's;
# the black-and-white canvas monumental before the mezzanine. Under the mezzanine, an intimate scale: the sketchbook and
# a smaller painting; on the end wall there, the watercolour at 0.91 m (3 ft), centred alone on its wall. On the
# mezzanine, two larger paintings, seen across the double height. The portrait (8 x 10 ft) keeps the end wall above.
SQ = 0.914
# (2 January 2027, the owner: "all way bigger") the paintings at a monumental scale along the double-height wall, laid
# out from the entrance westward with a measured gap between groups; Cathedral on Oak keeps its 1.83 m (6 ft) and the
# watercolour its 0.91 m (3 ft), as the owner specified them
def outer_w(w, h):
    return w + 2 * (max(0.08, 0.075 * max(w, h)) + 0.024)
INK = [(0.746, "art_s8"), (0.691, "art_s9"), (0.721, "art_s10")]
HANG = []                                          # (id, centre x, centre z, w, h, float)
x_ = GX0 - 0.75
def place(fid, w, h, zc, gap_after, float_=False):
    global x_
    ow = w + 2 * (0.034 if float_ else (max(0.08, 0.075 * max(w, h)) + 0.024))
    HANG.append((fid, x_ - ow / 2, zc, w, h, float_))
    x_ -= ow + gap_after
# (3 January 2027, the owner: no stacked paintings, every work in one row; Cathedral on Oak 12 ft tall) one row along
# the wall from the entrance westward; the gaps shrink evenly if the row would run under the mezzanine
ROW = [("art_s1", 2.3, 2.3, 2.05, False), ("art_s2", 1.9, 1.9, 1.95, False), ("art_s3", 1.9, 1.9, 1.95, False),
       ("art_s4", 1.8, 1.8, 1.95, False), ("art_s5", 1.55, 1.55, 1.9, False), ("art_s6", 1.55, 1.55, 1.9, False)]
ROW += [(fid, 2.1 * asp, 2.1, 2.0, False) for (asp, fid) in INK]
ROW += [("art_s7", 2.2, 2.2, 2.05, False), ("art_s12", 3.66 * 0.472 / 1.83, 3.66, 2.38, True), ("art_s11", 3.8, 2.85, 2.55, False)]
def _ow(w, h, fl):
    return w + 2 * (0.034 if fl else (max(0.08, 0.075 * max(w, h)) + 0.024))
run = (GX0 - 0.75) - (MZX0 + 0.35)                                  # from the entrance corner to just short of the mezzanine
used = sum(_ow(w, h, fl) for (_, w, h, _, fl) in ROW)
gap = (run - used) / (len(ROW) - 1)
assert gap > 0.3, ("the row does not fit", gap)
print(f"[frames] art row: {len(ROW)} works, {used:.2f} m of frames, gap {gap:.2f} m", flush=True)
for (fid, w, h, zc, fl) in ROW:
    place(fid, w, h, zc, gap, fl)
x_ += gap
assert x_ > MZX0 - 0.2, ("the hang runs under the mezzanine", x_)
print(f"[frames] art hang ends at x {x_:.2f} (mezzanine edge {MZX0})", flush=True)
for fid, cx, cz, w_, h_, fl in HANG:
    frame(fid, cx, GY0, cz, w_, h_, 0.0, 1.0, "art", float_frame=fl)
for fid, cx, cz, w_, h_ in (("art_u1", -51.9, 1.8, 0.688, 1.1), ("art_u2", -55.0, 1.9, 1.5, 1.5),
                             ("art_m1", -52.6, MZ + 2.0, 2.2, 2.2), ("art_m2", -56.0, MZ + 1.9, 1.8, 1.8)):
    frame(fid, cx, GY0, cz, w_, h_, 0.0, 1.0, "art")
DALI = (2.31, 3.05)
frame("art_c", GX1, -1.45, 6.0 + DALI[1] / 2, DALI[0], DALI[1], 1.0, 0.0, "art")
frame("art_x1", GX0, (GY0 + PSY[0]) / 2, 2.15, 2.6, 2.6, -1.0, 0.0, "art")           # east end wall, beside the entrance: the opener
# (3 January 2027, the owner: the watercolour ten times bigger, in its place by the door) as large as the wall between the
# gallery's corner and the opening allows: 3.8 x 2.73 m (about nine times its former area), in a slim float frame
frame("art_x2", GX1, (GY0 + OPY[0]) / 2, 1.95, 3.8, 3.8 / 1.393, 1.0, 0.0, "art", float_frame=True)
AX = [PX0 - (PX0 - XO) * f for f in (0.29, 0.71)]                                  # two centres along the antechamber
frame("art_d1", AX[0], OPY[0], 1.75, 1.3, 1.3, 0.0, 1.0, "art")                        # south wall, nearer the gallery
frame("art_d2", AX[1], OPY[0], 1.75, 1.3, 1.3, 0.0, 1.0, "art")
frame("art_d3", AX[1], OPY[1], 1.75, 1.3, 1.3, 0.0, -1.0, "art")                       # north wall, nearer the chamber
frame("art_d4", AX[0], OPY[1], 1.75, 1.3, 1.3, 0.0, -1.0, "art")

# Concepts: twelve houses (picture 3.0 x 1.875 m) on the east wall, the south wall and the curved north wall
HW, HH = 3.0, 1.875
cs, _ = row([(HW, HH)] * 4, CY1 - 1.0, CY0 + 1.0)
for k, cyy in enumerate(cs):
    frame(f"con_e{k + 1}", CX1, cyy, 2.5, HW, HH, -1.0, 0.0, "vision")
cs, _ = row([(HW, HH)] * 5, CX1 - 1.0, CX0 + 4.0)
for k, cxx in enumerate(cs):
    frame(f"con_s{k + 1}", cxx, CY0, 2.5, HW, HH, 0.0, 1.0, "vision")
Lc = CX1 - CX0
for k, cxx in enumerate((CX0 + 0.3 * Lc, CX0 + 0.5 * Lc, CX0 + 0.7 * Lc)):
    dydx = -CA * math.pi / Lc * math.cos(math.pi * (cxx - CX0) / Lc)
    nrm = math.hypot(dydx, 1.0)
    frame(f"con_n{k + 1}", cxx, cy_of(cxx), 2.5, HW, HH, dydx / nrm, -1.0 / nrm, "vision")

# ======================================================================================================================
# lines: the museum as the site draws it, in the order of the brief (regulating line, grid, floor, walls, ceiling,
# openings, roof apertures, glazing, proportions); the film's last line becomes the first, the axis of the floor
# ======================================================================================================================
seg((0, -HY, 0), (0, AY1, 0), "first", 0)
for x in (-7.0, 7.0):                                         # the structural grid on the floor
    seg((x, -HY, 0), (x, HY, 0), "grid", 1)
for y in (-11.0, -5.0, 1.0, 7.0, 13.0):
    seg((-HX, y, 0), (HX, y, 0), "grid", 1)
rect_lines([(-HX, -HY, 0), (HX, -HY, 0), (HX, HY, 0), (-HX, HY, 0)], "floor", 2)
for x in (-AW, AW):
    seg((x, AY0, 0), (x, AY1, 0), "floor", 2)
seg((-AW, AY1, 0), (AW, AY1, 0), "floor", 2)
for xs, ys in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
    for dx, dy in ((xs * (HX - SLIT), ys * HY), (xs * HX, ys * (HY - SLIT))):
        seg((dx, dy, 0), (dx, dy, HZ), "walls", 3)
for x in (-AW, AW):
    seg((x, AY1, 0), (x, AY1, ASPR), "walls", 3)
rect_lines([(-HX, -HY, HZ), (HX, -HY, HZ), (HX, HY, HZ), (-HX, HY, HZ)], "ceiling", 4)
for x in (-AW, AW):
    seg((x, AY0, ASPR), (x, AY1, ASPR), "ceiling", 4)
for prof in VAULT:
    for (x0, z0), (x1, z1) in zip(prof[::4], prof[4::4]):
        seg((x0, AY1, z0), (x1, AY1, z1), "ceiling", 4)
for yy in (HY, HY + T):
    rect_lines([(-PN[0], yy, 0), (PN[0], yy, 0), (PN[0], yy, PN[1]), (-PN[0], yy, PN[1])], "openings", 5)
for sx, psh in ((-1, PSH_W), (1, PSH_E)):
    for xx in ((-HX, -HX - T) if sx < 0 else (HX, HX + T)):
        rect_lines([(xx, PSY[0], 0), (xx, PSY[1], 0), (xx, PSY[1], psh), (xx, PSY[0], psh)], "openings", 5)
rect_lines([(-LX, LY0, HZ), (LX, LY0, HZ), (LX, LY1, HZ), (-LX, LY1, HZ)], "apertures", 6)
for fy in FINS[::2]:
    seg((-LX, fy, HZ + 1.2), (LX, fy, HZ + 1.2), "apertures", 6)
for x in (-ACROWN, ACROWN):
    seg((x, AY0, AH), (x, AY1, AH), "apertures", 6)
for xs in (-1, 1):                                            # the corner slits of light, as glazing lines
    for ys in (-1, 1):
        seg((xs * (HX - SLIT / 2), ys * HY, 0), (xs * (HX - SLIT / 2), ys * HY, HZ), "glazing", 7)
for f in FRAMES:                                              # proportions: the frames on the walls in view
    if f["room"] == "architecture" and (f["id"] == "arch_end" or f["centre"][1] < 50):
        rect_lines(f["outer"], "proportions", 8)

# ======================================================================================================================
# light: one sun, high in the south-south-east (55 degrees), and a soft sky
# ======================================================================================================================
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
ramp.color_ramp.elements[0].color = (0.93, 0.93, 0.92, 1)
ramp.color_ramp.elements[1].position = 1.0
ramp.color_ramp.elements[1].color = (0.30, 0.50, 0.86, 1)
el = ramp.color_ramp.elements.new(0.62)
el.color = (0.70, 0.78, 0.90, 1)
mapz = node(wn, "ShaderNodeMapRange")
mapz.inputs["From Min"].default_value = -1.0
link(wn, sep.outputs[2], mapz.inputs["Value"])
link(wn, mapz.outputs[0], ramp.inputs["Fac"])
link(wn, ramp.outputs["Color"], bg.inputs["Color"])
SKY_STRENGTH = 1.2                 # 30 December 2026: a little less sky, so the sun and its shadows carry the rooms
bg.inputs["Strength"].default_value = SKY_STRENGTH

el_s = math.radians(24.0)                     # 25 December 2026: low, warm, late-afternoon light from beyond the garden
hz = Vector((0.42, -0.91, 0.0)).normalized()  # (was 55 degrees from the south-east: no sun ever reached the gallery)
sun_d = Vector((hz.x * math.cos(el_s), hz.y * math.cos(el_s), -math.sin(el_s))).normalized()
bpy.ops.object.light_add(type="SUN")
sun = bpy.context.object
sun.data.energy = 6.6
sun.data.angle = math.radians(0.75)              # a little softer at the edges
sun.data.color = (1.0, 0.86, 0.70)               # 30 December 2026: warmer, the late sun of the inspiration images
sun.rotation_euler = sun_d.to_track_quat("-Z", "Y").to_euler()
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"

# ======================================================================================================================
# each room its own light (30 December 2026, after the owner's "Interior Museum Inspiration" images): a shaft of sun
# through the atrium's lantern, a line of sun broken into a rhythm by the fins of the hall's crown slit, the low garden
# sun in the gallery (the sun above), a shaft through the oculus onto the rock, pools of sun under the wells of the
# Concepts room, and a line of light at the foot of the two curved walls. The walls stay one pristine matte white.
#
# A sunbeam is a collimated area light (spread 1.5 degrees, about the sun's own softness at these distances) just above
# an opening, facing along the beam: measured in Cycles, its irradiance across the beam is its power over its area, so
# strength S is the light of a sun of strength S, but only through that opening and at the angle chosen for that room.
# ======================================================================================================================
BEAMS = []          # for the site's visible shafts: aperture, direction, the slats that break the light (Blender coords)


def travel(az_deg, el_deg):
    """the direction light travels: toward compass bearing az (0 north, 90 east), descending at el degrees"""
    a, e = math.radians(az_deg), math.radians(el_deg)
    return Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), -math.sin(e)))


def orient(o, emit, along=None):
    """turn a light so it emits along `emit` (its -Z), its local X along `along` (made perpendicular)"""
    z = -Vector(emit).normalized()
    if along is not None:
        ref = Vector(along)
        x = (ref - z * ref.dot(z)).normalized()
    else:
        ref = Vector((0, 1, 0)) if abs(z.y) < 0.9 else Vector((1, 0, 0))
        x = ref.cross(z).normalized()
    y = z.cross(x).normalized()
    o.rotation_euler = Matrix((x, y, z)).transposed().to_euler()


def sunbeam(name, centre, d, su, sv, strength, shape="RECTANGLE", colour=(1.0, 0.87, 0.70), back=3.0):
    d = Vector(d).normalized()
    bpy.ops.object.light_add(type="AREA", location=Vector(centre) - d * back)
    o = bpy.context.object
    o.name = name
    L = o.data
    L.shape = shape
    L.size = su
    if shape in ("RECTANGLE", "ELLIPSE"):
        L.size_y = sv
    L.spread = math.radians(1.5)
    L.color = colour
    L.energy = strength * su * sv * (math.pi / 4 if shape in ("DISK", "ELLIPSE") else 1.0)
    orient(o, d)
    o.visible_camera = False
    o.visible_glossy = False
    return o


def cove(name, pts, inward, power_per_m, colour=(1.0, 0.85, 0.66), tilt_deg=14.0):
    """a line of warm light at the foot of a wall, grazing up it: small area lights in a row, facing up and a little
    toward the wall (inward[k]: the horizontal unit vector from the wall into the room at pts[k])"""
    for k in range(len(pts) - 1):
        a, b = Vector((*pts[k], 0.0)), Vector((*pts[k + 1], 0.0))
        w = (Vector((*inward[k], 0.0)) + Vector((*inward[k + 1], 0.0))).normalized()
        mid = (a + b) / 2
        bpy.ops.object.light_add(type="AREA", location=(mid.x, mid.y, 0.03))
        o = bpy.context.object
        o.name = f"{name}_{k}"
        o.data.shape = "RECTANGLE"
        o.data.size = (b - a).length
        o.data.size_y = 0.05
        o.data.energy = power_per_m * (b - a).length
        o.data.color = colour
        t = math.radians(tilt_deg)
        orient(o, Vector((0, 0, math.cos(t))) - w * math.sin(t), along=b - a)
        o.visible_camera = False
        o.visible_glossy = False


# ---------------------------------------------------------------- atrium: one shaft of sun through the lantern
# from the west, 64 degrees up: it runs along the lantern's fins (which stripe it), crosses the hall on a diagonal and
# lands in the north-east quarter, its end climbing a little up the east wall
D_ATR = travel(90.0, 64.0)
sh = 4.6 / math.tan(math.radians(64.0))                 # how far the beam moves across the lantern's 4.6 m depth
sunbeam("beam_atrium", (0.0, (LY0 + LY1) / 2, HZ + 4.9), D_ATR, 13.5, LY1 - LY0 + 1.2, 12.0, back=4.0)
BEAMS.append({"room": "pavilion", "kind": "box", "c": [sh / 2, (LY0 + LY1) / 2], "h": [LX - sh / 2, (LY1 - LY0) / 2],
              "z0": HZ, "d": list(D_ATR), "slat": {"axis": 1, "period": 0.9, "phase": FINS[0], "width": 0.1}, "s": 1.0})

# ---------------------------------------------------------------- architecture: the line of sun down the crown slit
# from the north (the end wall), 70 degrees up: the light runs along the slit, the cross fins every 2 m break it into
# a rhythm of bright bars down the middle of the floor, over the tables and the white models. Sixteen collimated
# lights of 4 m end to end (one tilted light 64 m long would reach down into the vault)
D_HALL = travel(180.0, 70.0)
el = math.radians(70.0)
for k in range(16):
    y0 = AY0 + 4.0 * k
    sunbeam(f"beam_hall_{k}", (0.0, y0 + 2.0, AH + 2.4), D_HALL, 1.6, 4.0 * math.sin(el), 10.0, back=0.6)
# a fin (z AH+0.2 to AH+1.4, 8 cm) seen along the beam, on the slit's bottom (z AH-0.2): the band of shade it casts
fin_lo, fin_hi = (AH + 0.2) - (AH - 0.2), (AH + 1.4) - (AH - 0.2)
k_ = D_HALL.y / D_HALL.z                                # metres the beam moves south per metre it descends
BEAMS.append({"room": "architecture", "kind": "box", "c": [0.0, (AY0 + AY1) / 2], "h": [ACROWN, (AY1 - AY0) / 2],
              "z0": AH - 0.2, "d": list(D_HALL),
              "slat": {"axis": 1, "period": 2.0, "phase": AY0 + 1.0 - k_ * (fin_lo + fin_hi) / 2,
                       "width": k_ * (fin_hi - fin_lo) + 0.08}, "s": 1.0})

# ---------------------------------------------------------------- the antechamber and the chamber
# the four drawings: a warm spot each from the antechamber's ceiling
for f in FRAMES:
    if f["id"].startswith("art_d"):                     # from the bridge's soffit, at its edges (1 January 2027)
        c, n = Vector(f["centre"]), Vector(f["normal"])
        yb = DC[1] - (BW - 0.08) * (1 if n.y > 0 else -1)
        picture_light(f"plight_{f['id']}", (c.x, yb, MZ - 0.26), (c.x, c.y, c.z - 0.05), 170, 34)
# the chamber: only a thread of warm light at the foot of its wall (concealed), and the sculpture's glow
arc = [DA + 0.04 + (2 * math.pi - 2 * DA - 0.08) * i / 40 for i in range(41)]
pts = [(DC[0] + (DR - 0.1) * math.cos(a), DC[1] + (DR - 0.1) * math.sin(a)) for a in arc]
cove("cove_chamber", pts, [(-math.cos(a), -math.sin(a)) for a in arc], 2.2, colour=(1.0, 0.80, 0.58))
# the gallery's works: a warm spot each from the ceiling (in daylight they share the slot's wash; at night they carry the
# room)
# (1 January 2027) from the double-height ceiling (power for the longer throw), from the mezzanine's soffit beneath it
for f in FRAMES:
    if f["id"].startswith(("art_s", "art_x", "art_m", "art_u")):
        c, n = Vector(f["centre"]), Vector(f["normal"])
        under = c.x < MZX0 and c.z < MZ
        zl, off = (MZ - MZT - 0.12, 1.7) if under else (GH2 - 0.35, 3.0 if c.z < MZ else 2.4)
        loc = Vector((c.x + n.x * off, c.y + n.y * off, zl))
        d = (loc - Vector((c.x, c.y, c.z))).length
        # (2 January 2027) the beam opens to the work's size (and its power with the cone, so the light on it is even)
        cone = min(58.0, max(30.0, math.degrees(2 * math.atan(0.62 * max(f["w"], f["h"]) / d))))
        k_ = (1 - math.cos(math.radians(cone / 2))) / (1 - math.cos(math.radians(15)))
        picture_light(f"plight_{f['id']}", tuple(loc), (c.x, c.y, c.z - 0.05), 460 * (d / 5.2) ** 2 * k_ ** 0.85, cone)
    if f["id"] == "art_c":                              # the portrait: two spots from the ceiling, crossing
        c = Vector(f["centre"])
        for sgn in (-1, 1):
            picture_light(f"plight_art_c_{sgn}", (c.x + 3.4, c.y + sgn * 1.1, GH2 - 0.35), (c.x, c.y - sgn * 0.35, c.z - 0.1), 520, 42)

# ---------------------------------------------------------------- Concepts: pools of sun under the wells
D_CON = travel(168.5, 68.0)
dh = Vector((D_CON.x, D_CON.y)).normalized()
off = WELL_DEPTH / math.tan(math.radians(68.0)) / 2
for k, (wx, wy, wr) in enumerate(WELLS):
    sunbeam(f"beam_well_{k}", (wx, wy, CH + WELL_DEPTH + 0.15), D_CON, 2 * wr + 0.7, 2 * wr + 0.7, 10.0, shape="DISK", back=1.5)
    r_ = wr * math.cos(math.pi / 8) - off
    BEAMS.append({"room": "vision", "kind": "cyl", "c": [wx + dh.x * off, wy + dh.y * off], "h": [r_, r_], "z0": CH,
                  "d": list(D_CON), "s": 1.0})
# the curved north wall: a line of light along its foot
xs = [CX0 + 0.4 + (CX1 - CX0 - 0.8) * i / 26 for i in range(27)]
inw = []
for x in xs:
    dydx = -CA * math.pi / (CX1 - CX0) * math.cos(math.pi * (x - CX0) / (CX1 - CX0))
    nn = math.hypot(dydx, 1.0)
    inw.append((dydx / nn, -1.0 / nn))
cove("cove_concepts", [(x + 0.1 * w[0], cy_of(x) + 0.1 * w[1]) for x, w in zip(xs, inw)], inw, 14.0)
# the twelve houses: warm spots from the ceiling, as in the Architecture hall
for f in FRAMES:
    if f["room"] == "vision":
        c, n = Vector(f["centre"]), Vector(f["normal"])
        picture_light(f"plight_{f['id']}", (c.x + n.x * 3.2, c.y + n.y * 3.2, CH - 0.5), (c.x, c.y, c.z - 0.1), 980, 36)

# ======================================================================================================================
# Exhibition Mode (31 December 2026, the owner's pre-launch brief): the museum at night, its works under their spots.
# The bake makes a second light map of every room with the daylight gone (sun, sky, sunbeams, the skies in the wells)
# and only the artificial light on: the picture lights, the lines of light at the walls' feet, the skylight slots
# turned into warm linear lights, and the white models glowing softly from within. The site fades between the two.
# Lights named xl_ shine only in Exhibition Mode.
# ======================================================================================================================
def straight_cove(name, a, b, inward, power, step=2.0):
    n = max(1, int(math.dist(a, b) / step))
    pts = [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]
    cove(name, pts, [inward] * len(pts), power)


I = 0.1                                                  # the lights stand 10 cm off the wall
for nm, a, b, w in (("s", (-HX + SLIT, -HY + I), (HX - SLIT, -HY + I), (0, 1)),
                    ("nw", (-HX + SLIT, HY - I), (-PN[0], HY - I), (0, -1)), ("ne", (PN[0], HY - I), (HX - SLIT, HY - I), (0, -1)),
                    ("ws", (-HX + I, -HY + SLIT), (-HX + I, PSY[0]), (1, 0)), ("wn", (-HX + I, PSY[1]), (-HX + I, HY - SLIT), (1, 0)),
                    ("es", (HX - I, -HY + SLIT), (HX - I, PSY[0]), (-1, 0)), ("en", (HX - I, PSY[1]), (HX - I, HY - SLIT), (-1, 0))):
    straight_cove(f"xl_cove_atrium_{nm}", a, b, w, 16.0)
straight_cove("xl_cove_gallery_glass", (GX1 + 0.3, GY1 - 0.12), (GX0 - 0.3, GY1 - 0.12), (0, -1), 6.0)
straight_cove("xl_cove_passage_s", (XO + 0.2, OPY[0] + I), (PX0 - 0.2, OPY[0] + I), (0, 1), 5.0)
straight_cove("xl_cove_passage_n", (XO + 0.2, OPY[1] - I), (PX0 - 0.2, OPY[1] - I), (0, -1), 5.0)
straight_cove("xl_cove_mezz", (GX1 + 0.3, GY0 + I), (MZX0 - 0.3, GY0 + I), (0, 1), 4.0)
straight_cove("xl_cove_stair", (SX0, STAIR_Y[1] - 0.05), (MZX0 + 0.3, STAIR_Y[1] - 0.05), (0, -1), 3.0)
# the courtyard at night: a warm uplight at the foot of each tree, so the garden behind the glass is a lit landscape, not
# a black wall (the trees themselves are lit by the site; the bake keeps the light on the moss and the stones)
for k, (tx, ty) in enumerate(TRUNKS):
    bpy.ops.object.light_add(type="SPOT", location=(tx + 0.42, ty - 0.42, TREE_Z + 0.06))
    o = bpy.context.object
    o.name = f"xl_tree_{k}"
    o.data.energy = 150.0
    o.data.color = (1.0, 0.82, 0.6)
    o.data.spot_size = math.radians(70)
    o.data.spot_blend = 0.8
    o.data.shadow_soft_size = 0.15
    o.rotation_euler = (Vector((tx, ty, 4.5)) - Vector((tx + 0.5, ty - 0.5, TREE_Z + 0.06))).to_track_quat("-Z", "Y").to_euler()
# (2 January 2027) the green wall at night: a narrow spot at each uplight, grazing up the leaves (the reference's
# scalloped pools of warm light along the hedge)
for k, (xg, yg, side) in enumerate(GW_LIGHTS):
    bpy.ops.object.light_add(type="SPOT", location=(xg, yg, 0.08))
    o = bpy.context.object
    o.name = f"xl_greenwall_{k}"
    o.data.energy = 60.0
    o.data.color = (1.0, 0.8, 0.55)
    o.data.spot_size = math.radians(38)
    o.data.spot_blend = 0.7
    o.data.shadow_soft_size = 0.04
    tgt = Vector((xg, GW_Y[0] + 0.05, 2.6)) if side == 0 else Vector((GW_X[0] + 0.05, yg, 2.6)) if side == 1 else Vector((GX1 + 2.0, yg, 2.6))
    o.rotation_euler = (tgt - Vector((xg, yg, 0.08))).to_track_quat("-Z", "Y").to_euler()

LIGHT_STATE = {
    # material: (day colour, day strength, exhibition colour, exhibition strength)
    "lantern_glow": ((1.0, 0.97, 0.92), 2.0, (1.0, 0.84, 0.64), 0.55),
    "crown_glow": ((1.0, 0.97, 0.92), 6.0, (1.0, 0.84, 0.64), 1.3),
    "crown_glow_end": ((1.0, 0.975, 0.95), 52.0, (1.0, 0.86, 0.68), 7.0),
    "slot_glow": ((1.0, 0.975, 0.94), 16.0, (1.0, 0.85, 0.66), 3.6),
    "ante_glow_s": ((1.0, 0.97, 0.92), 7.0, (1.0, 0.84, 0.62), 1.2),
    "ante_glow_n": ((1.0, 0.97, 0.92), 7.0, (1.0, 0.84, 0.62), 1.2),
    "pond_glow_s": ((1.0, 0.78, 0.5), 0.15, (1.0, 0.74, 0.45), 9.0),
    "pond_glow_n": ((1.0, 0.78, 0.5), 0.15, (1.0, 0.74, 0.45), 9.0),
    "pond_glow_e": ((1.0, 0.78, 0.5), 0.15, (1.0, 0.74, 0.45), 9.0),
    "pond_glow_w": ((1.0, 0.78, 0.5), 0.15, (1.0, 0.74, 0.45), 9.0),
    # (2 January 2027) the planters' concealed lines, their uplights, the green wall's uplights: barely there by day,
    # warm at night (one material each, shared by every fitting)
    "olive_uplight_glow": ((1.0, 0.8, 0.55), 0.6, (1.0, 0.8, 0.55), 14.0),
    "planter_glow": ((1.0, 0.8, 0.56), 0.25, (1.0, 0.78, 0.52), 7.0),
    "gw_up_glow": ((1.0, 0.82, 0.56), 0.2, (1.0, 0.8, 0.55), 6.0),
    "drum_cove": ((1.0, 0.09, 0.04), 30.0, (1.0, 0.09, 0.04), 30.0),   # (3 January 2027) always on: the chamber is always dark
    "glow_sculpt_mat": ((0.16, 0.62, 0.60), 2.2, (0.16, 0.66, 0.64), 3.6),
    "glow_sculpt_warm_mat": ((1.0, 0.52, 0.22), 2.0, (1.0, 0.55, 0.25), 3.0),
}
for k in range(len(WELLS)):
    LIGHT_STATE[f"well_glow_{k}"] = ((1.0, 0.97, 0.92), 6.0, (0.0, 0.0, 0.0), 0.0)
MODELW.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1.0, 0.92, 0.80, 1)


def set_light_state(kind):
    """'day' (the daylight bake, as the museum has always been lit) or 'exh' (Exhibition Mode: artificial light only)"""
    day = kind == "day"
    sc.world.node_tree.nodes["Background"].inputs["Strength"].default_value = SKY_STRENGTH if day else 0.0
    for o in bpy.data.objects:
        if o.type != "LIGHT":
            continue
        if o.data.type == "SUN" or o.name.startswith("beam_"):
            o.hide_render = not day
        elif o.name.startswith("xl_"):
            o.hide_render = day
    for nm, (c0, s0, c1, s1) in LIGHT_STATE.items():
        m = bpy.data.materials.get(nm)
        if m is None:
            continue
        e = next(n for n in m.node_tree.nodes if n.type == "EMISSION")
        e.inputs["Color"].default_value = (*(c0 if day else c1), 1)
        e.inputs["Strength"].default_value = s0 if day else s1
    MODELW.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.0 if day else 1.4


set_light_state("day")

# ======================================================================================================================
# stations: where the visitor stands; each is rendered in every direction
# ======================================================================================================================
EYE = 1.65


def st(loc, look, vfov=54, exposure=0.3, room="pavilion"):
    return {"loc": [loc[0], loc[1], EYE], "look": list(look), "vfov": vfov, "exposure": exposure, "room": room}


STATIONS = {
    "hero": st((0, -12.0), (0, HY, 6.4), 56, 0.8, "pavilion"),
    "hc": st((0, 4.0), (0, HY, 6.0), 56, 0.8, "pavilion"),            # the atrium's centre: where every crossing passes
    "a0": st((0, 22.0), (0, AY1, 3.6), 56, 0.85, "architecture"),
    "a1": st((0, 37.6), (0, AY1, 3.4), 56, 0.85, "architecture"),     # (3 January 2027) between the re-spaced tables
    "a2": st((0, 50.3), (0, AY1, 3.4), 56, 0.85, "architecture"),
    "a3": st((0, 63.2), (0, AY1, 3.6), 56, 0.85, "architecture"),
    "a4": st((0, 71.2), (0, AY1, 4.6), 58, 0.85, "architecture"),
    "a5": st((0, 77.6), (0, AY1, 4.4), 60, 0.85, "architecture"),     # close to the end wall: the featured project
    "g0": st((-19.0, 2.5), (GX1, 2.5, 2.4), 56, 0.45, "art"),
    "g1": st((-31.0, 2.5), (GX1, 2.5, 2.4), 56, 0.45, "art"),
    "g2": st((-43.0, 2.5), (GX1, 2.5, 2.4), 56, 0.45, "art"),
    "g3": st((-54.0, 2.5), (DC[0], DC[1], 2.0), 56, 0.45, "art"),
    "d0": st((DC[0] + 5.2, DC[1] - 0.6), (DC[0], DC[1], SC_Z - 1.2), 58, 0.25, "art"),
    "d1": st((DC[0] + 0.5, DC[1] - 3.0), (DC[0] + 0.5, DC[1] - DR, 2.2), 58, 0.25, "art"),   # inside the drum, facing its works
    "c0": st((19.5, 3.0), (CX1, 3.0, 2.6), 56, 0.25, "vision"),
    "c1": st((32.0, -4.0), (32.0, CY0, 2.5), 56, 0.25, "vision"),
    "c2": st((44.0, 5.0), (CX1, 0.0, 2.5), 56, 0.25, "vision"),
}
FACES = {   # name: (forward, up) in Blender coordinates
    "px": ((1, 0, 0), (0, 0, 1)), "nx": ((-1, 0, 0), (0, 0, 1)), "py": ((0, 1, 0), (0, 0, 1)),
    "ny": ((0, -1, 0), (0, 0, 1)), "pz": ((0, 0, 1), (0, -1, 0)), "nz": ((0, 0, -1), (0, 1, 0)),
}


def wp(loc, target, vfov=56):
    return {"loc": list(loc), "target": list(target), "vfov": vfov}


ROUTES = {
    # crossings pass through the atrium's centre (hc), not the arrival point at its south end
    "hc>a0": [wp((0, HY + 0.6, EYE), (0, AY1, 3.8))],
    "a0>hc": [wp((0, HY + 0.6, EYE), (0, -HY, 4.0))],
    "hc>g0": [wp((-HX + 1.2, 2.8, EYE), (GX1, 2.5, 2.4))],
    "g0>hc": [wp((-HX + 1.2, 2.8, EYE), (HX, 3.0, 3.0))],
    "hc>c0": [wp((HX - 1.2, 3.0, EYE), (CX1, 3.0, 2.6))],
    "c0>hc": [wp((HX - 1.2, 3.0, EYE), (-HX, 3.0, 3.0))],
    "hero>a0": [wp((0, 0.0, EYE), (0, AY1, 4.0)), wp((0, HY + 0.6, EYE), (0, AY1, 3.8))],
    "a0>hero": [wp((0, HY + 0.6, EYE), (0, -HY, 4.0)), wp((0, 2.0, EYE), (0, -HY, 5.0))],
    "hero>g0": [wp((-3.0, -6.0, EYE), (-45, 3.0, 2.6)), wp((-HX + 1.2, 2.8, EYE), (GX1, 2.5, 2.4))],
    "g0>hero": [wp((-HX + 1.2, 2.8, EYE), (HX, 2.8, 3.0)), wp((-3.0, -4.0, EYE), (0, HY, 5.0))],
    "hero>c0": [wp((3.0, -6.0, EYE), (45, 3.0, 2.6)), wp((HX - 1.2, 3.0, EYE), (CX1, 3.0, 2.6))],
    "c0>hero": [wp((HX - 1.2, 3.0, EYE), (-HX, 3.0, 3.0)), wp((3.0, -4.0, EYE), (0, HY, 5.0))],
}
seq = ["a0", "a1", "a2", "a3", "a4"]
for i in range(len(seq) - 1):                      # around the tables, left and right in turn
    a, b = STATIONS[seq[i]]["loc"], STATIONS[seq[i + 1]]["loc"]
    ty = TABLES[i][1]
    sx = -2.3 if i % 2 == 0 else 2.3
    ROUTES[f"{seq[i]}>{seq[i + 1]}"] = [wp((sx, ty, EYE), (0, AY1, 3.6))]
    ROUTES[f"{seq[i + 1]}>{seq[i]}"] = [wp((sx, ty, EYE), (0, AY0 - 20, 3.0))]
seq.append("a5")
ROUTES["a4>a5"] = [wp((-2.3, 74.5, EYE), (0, AY1, 4.0))]
ROUTES["a5>a4"] = [wp((-2.3, 74.5, EYE), (0, AY0 - 20, 3.0))]
gseq = ["g0", "g1", "g2", "g3", "d0", "d1"]
for i in range(len(gseq) - 1):
    a, b = STATIONS[gseq[i]]["loc"], STATIONS[gseq[i + 1]]["loc"]
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, EYE)
    ROUTES[f"{gseq[i]}>{gseq[i + 1]}"] = [wp(mid, (DC[0], DC[1], 2.2))]
    ROUTES[f"{gseq[i + 1]}>{gseq[i]}"] = [wp(mid, (GX0, 2.5, 2.4))]
ROUTES["c0>c1"] = [wp((26.0, -0.5, EYE), (32.0, CY0, 2.5))]
ROUTES["c1>c0"] = [wp((26.0, -0.5, EYE), (CX0, 3.0, 2.6))]
ROUTES["c1>c2"] = [wp((39.0, -3.0, EYE), (CX1, 0.0, 2.5))]
ROUTES["c2>c1"] = [wp((39.0, -3.0, EYE), (32.0, CY0, 2.5))]
ROUTES["c0>c2"] = [wp((31.0, 5.5, EYE), (CX1, 3.0, 2.5))]
ROUTES["c2>c0"] = [wp((31.0, 5.5, EYE), (CX0, 3.0, 2.6))]

# for each frame, the station it is seen from
def nearest_station(f):
    c = Vector(f["centre"])
    n = Vector(f["normal"])
    best, bd = None, 1e9
    for k, s in STATIONS.items():
        if s["room"] != f["room"]:
            continue
        v = Vector(s["loc"]) - c
        if v.dot(n) <= 0.5:
            continue
        d = v.length + 0.4 * abs(v.normalized().cross(n).length) * v.length
        if d < bd:
            best, bd = k, d
    return best


for f in FRAMES:
    f["station"] = nearest_station(f)

# ======================================================================================================================
# render
# ======================================================================================================================
bpy.ops.object.camera_add()
cam = bpy.context.object
sc.camera = cam
cam.data.sensor_fit = "VERTICAL"
cam.data.angle = math.radians(FOV_FACE)
cam.data.clip_start = 0.03
cam.data.clip_end = 600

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
meta = {"version": 4, "stations": {}, "frames": FRAMES, "lines": LINES, "depth_range": DEPTH_RANGE, "face_fov": FOV_FACE,
        "face": FACE, "sun_dir": list(sun_d), "units": "metres, z up, y north (Blender); three.js = (x, z, -y)",
        "rooms": {"pavilion": ["hero", "hc"], "architecture": seq, "art": gseq, "vision": ["c0", "c1", "c2"]},
        "room_boxes": {"pavilion": [-HX, HX, -HY, HY, HZ], "architecture": [-AW, AW, AY0, AY1, AH], "art": [GX1, GX0, GY0, KY1, GH2],
                       "vision": [CX0, CX1, CY0, CY1, CH]},
        "signs": {"architecture": [0, HY, PN[1] + 1.1], "art": [-HX, (PSY[0] + PSY[1]) / 2, PSH_W + 1.0], "vision": [HX, (PSY[0] + PSY[1]) / 2, PSH_E + 1.0]},
        "line_cams": {"c0": wp((0, -HY + 0.25, 0.16), (0, AY1, 0.0), 52), "c1": wp((0, -14.6, 0.9), (0, AY1, 2.6), 54)},
        "routes": ROUTES, "sculptures": SCULPT}

BUILD_ONLY = "--build-only" in args          # bake4.py builds the scene this way, then bakes it for the real-time museum
todo = [] if BUILD_ONLY else list(STATIONS) if STATIONS_ONLY == ["all"] else STATIONS_ONLY
FACES_ONLY = opt("--faces", "all").split(",")
for name, s in STATIONS.items():
    meta["stations"][name] = {**s, "faces": {}}
    for fn, (fwd, up) in FACES.items():
        meta["stations"][name]["faces"][fn] = {"forward": list(fwd), "up": list(up)}
json.dump(meta, open(os.path.join(OUT, "museum.json"), "w"), indent=1)


def aim(loc, fwd, up):
    f, u = Vector(fwd), Vector(up)
    r = f.cross(u)
    m = Matrix((r, u, -f)).transposed()
    cam.location = loc
    cam.rotation_euler = m.to_euler()


for name in todo:
    s = STATIONS[name]
    for fn, (fwd, up) in FACES.items():
        if FACES_ONLY != ["all"] and fn not in FACES_ONLY:
            continue
        aim(s["loc"], fwd, up)
        tag = f"{name}_{fn}"
        sc.render.resolution_x = sc.render.resolution_y = FACE_TB if fn in ("pz", "nz") else FACE
        sc.view_layers[0].material_override = None
        sc.cycles.samples = SAMPLES
        sc.cycles.use_denoising = True
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
        sc.view_settings.exposure = s["exposure"]
        sc.render.image_settings.file_format = "PNG"
        sc.render.image_settings.color_depth = "8"
        sc.render.filepath = os.path.join(OUT, tag + ".png")
        bpy.ops.render.render(write_still=True)
        print("[render]", tag, flush=True)
        if NO_DEPTH:
            continue
        sc.view_layers[0].material_override = depth_mat
        hidden = glows + GLASS_OBJ + HAZE_OBJ + [lum]
        for o in hidden:
            o.hide_render = True
        bg.inputs["Strength"].default_value = 0.0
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
        sc.render.filepath = os.path.join(OUT, tag + "_depth.png")
        bpy.ops.render.render(write_still=True)
        sc.render.image_settings.color_management = "FOLLOW_SCENE"
        for o in hidden:
            o.hide_render = False
        bg.inputs["Strength"].default_value = SKY_STRENGTH
        sc.cycles.filter_width = 1.5
        sc.render.dither_intensity = 1.0
        print("[depth]", tag, flush=True)

if "--save" in args:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "museum4.blend"))
print("[done]", flush=True)
