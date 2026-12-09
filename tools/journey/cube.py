"""
The Cube (DESIGN_BIBLE Part I §12), rendered for the journey's museum chapter (Blender, Cycles on CPU).

    blender-python cube.py OUT_DIR PROJECTION_IMAGE [--samples 96] [--res 1920 1080]

A 40 x 40 x 40 ft (12.19 m) exposed-concrete cube with horizontal and vertical reveals; a reflecting pool over the whole
floor except a narrow path to the centre; four underwater lights on each side; an organic timber chair in the middle
under a single overhead spotlight; a continuous ribbon of projection across the left, rear and right walls (here the
luminous construction lines of the opening film). Two views; their depth maps come from tools/journey/depth.py.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
OUT, PROJ = args[0], args[1]
SAMPLES = int(args[args.index("--samples") + 1]) if "--samples" in args else 96
RES = (int(args[args.index("--res") + 1]), int(args[args.index("--res") + 2])) if "--res" in args else (1920, 1080)
os.makedirs(OUT, exist_ok=True)
S = 12.19                       # the cube
H = S / 2

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 6
sc.render.resolution_x, sc.render.resolution_y = RES
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.view_settings.exposure = -0.2
sc.world = bpy.data.worlds.new("w")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.0


def mat(name, build):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    build(nt, nt.nodes["Principled BSDF"])
    return m


def concrete(nt, b):
    """Board-formed concrete: warm grey, a little cloud, fine pores."""
    n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 3.0; n.inputs["Detail"].default_value = 8
    w = nt.nodes.new("ShaderNodeTexWave"); w.inputs["Scale"].default_value = 0.9; w.wave_type = "BANDS"
    w.bands_direction = "Z"; w.inputs["Distortion"].default_value = 1.5
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs[0].default_value = 0.25
    mix.inputs[6].default_value = (0.24, 0.23, 0.21, 1); mix.inputs[7].default_value = (0.34, 0.32, 0.30, 1)
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 0.5
    add = nt.nodes.new("ShaderNodeMath"); add.operation = "ADD"
    nt.links.new(n.outputs["Fac"], add.inputs[0]); nt.links.new(w.outputs["Fac"], mul.inputs[0])
    nt.links.new(mul.outputs[0], add.inputs[1]); nt.links.new(add.outputs[0], mix.inputs[0])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.82
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])


def water(nt, b):
    b.inputs["Base Color"].default_value = (0.02, 0.025, 0.03, 1)
    b.inputs["Roughness"].default_value = 0.02
    b.inputs["Metallic"].default_value = 0.85
    b.inputs["IOR"].default_value = 1.33
    n = nt.nodes.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = 1.4
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.012
    nt.links.new(n.outputs["Fac"], bump.inputs["Height"]); nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])


def timber(nt, b):
    w = nt.nodes.new("ShaderNodeTexWave"); w.inputs["Scale"].default_value = 6; w.inputs["Distortion"].default_value = 6
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].color = (0.22, 0.11, 0.05, 1); r.color_ramp.elements[1].color = (0.42, 0.24, 0.12, 1)
    nt.links.new(w.outputs["Fac"], r.inputs["Fac"]); nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.45
    b.inputs["Coat Weight"].default_value = 0.4


def emitter(color, strength):
    def f(nt, b):
        b.inputs["Base Color"].default_value = (*color, 1)
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = strength
    return f


def projection(nt, b):
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(PROJ)
    t.extension = "EXTEND"
    b.inputs["Base Color"].default_value = (0, 0, 0, 1)
    b.inputs["Roughness"].default_value = 0.9
    g = nt.nodes.new("ShaderNodeMath"); g.operation = "MULTIPLY"; g.inputs[1].default_value = 2.2
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
    nt.links.new(t.outputs["Color"], bw.inputs["Color"]); nt.links.new(bw.outputs["Val"], g.inputs[0])
    nt.links.new(g.outputs[0], b.inputs["Emission Strength"])


M = {"concrete": mat("concrete", concrete), "water": mat("water", water), "timber": mat("timber", timber),
     "path": mat("path", concrete), "uw": mat("uw", emitter((0.75, 0.85, 1.0), 14.0)),
     "proj": mat("proj", projection), "spot_glow": mat("spot_glow", emitter((1.0, 0.85, 0.65), 25.0))}
M["path"].node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6


def box(name, size, loc, m):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object; o.name = name; o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(M[m])
    return o


# the cube: walls with reveals (shallow grooves every 2.4 m vertically and 3.05 m horizontally)
T = 0.4
box("floor", (S, S, 0.3), (0, 0, -0.45), "concrete")
box("ceiling", (S, S, T), (0, 0, S + T / 2), "concrete")
for nm, sz, loc in [("wall_back", (S, T, S), (0, H + T / 2, S / 2)), ("wall_front", (S, T, S), (0, -H - T / 2, S / 2)),
                    ("wall_left", (T, S, S), (-H - T / 2, 0, S / 2)), ("wall_right", (T, S, S), (H + T / 2, 0, S / 2))]:
    box(nm, sz, loc, "concrete")
for z in np.arange(2.4, S, 2.4):          # horizontal reveals (dark grooves)
    for nm, sz, loc in [("rv", (S, 0.02, 0.025), (0, H - 0.005, z)), ("rv", (0.02, S, 0.025), (-H + 0.005, 0, z)),
                        ("rv", (0.02, S, 0.025), (H - 0.005, 0, z))]:
        r = box(nm, sz, loc, "concrete"); r.data.materials[0] = M["water"]
for x in np.arange(-H + 3.05, H, 3.05):   # ceiling reveals
    r = box("rc", (0.025, S, 0.02), (x, 0, S - 0.005), "concrete"); r.data.materials[0] = M["water"]
# the pool and the path (1.2 m wide, from the entrance to the centre)
box("pool", (S - 0.02, S - 0.02, 0.02), (0, 0, -0.05), "water")
box("path", (1.2, H + 0.6, 0.12), (0, -H / 2 - 0.3, 0.0), "path")
box("dais", (2.6, 2.6, 0.12), (0, 0, 0.0), "path")
# four underwater lights per side, in the pool floor near each wall
for i in range(4):
    t = -H + S * (i + 0.5) / 4
    for x, y in [(t, H - 1.0), (t, -H + 1.0), (-H + 1.0, t), (H - 1.0, t)]:
        if abs(x) < 0.9 and y < 0: continue        # not under the path
        # a small lens just at the water's surface: it glows, and the black water mirrors it
        bpy.ops.mesh.primitive_cylinder_add(radius=0.07, depth=0.01, location=(x, y, -0.034))
        bpy.context.object.data.materials.append(M["uw"])
# the organic timber chair: a seat shell, a sphere opened at the front and given thickness
import bmesh
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.55, location=(0, 0.2, 0.66), segments=64, ring_count=32)
ch = bpy.context.object; ch.scale = (1.05, 0.95, 0.7)
bpy.ops.object.transform_apply(scale=True)
bm = bmesh.new(); bm.from_mesh(ch.data)
gone = [f for f in bm.faces if (f.calc_center_median().y < 0.02 and f.calc_center_median().z > -0.06)]
bmesh.ops.delete(bm, geom=gone, context="FACES")
bm.to_mesh(ch.data); bm.free()
for v in ch.data.vertices:                 # lean the back
    if v.co.y > 0.1: v.co.z += (v.co.y - 0.1) * 0.5
sol = ch.modifiers.new("t", "SOLIDIFY"); sol.thickness = 0.035
ch.modifiers.new("s", "SUBSURF").levels = 1
ch.data.materials.append(M["timber"])
bpy.ops.object.shade_smooth()
ch.rotation_euler = (0, 0, math.radians(38))
box("chair_base", (0.12, 0.12, 0.34), (0, 0.2, 0.23), "timber")
# overhead spotlight on the chair, and its fitting
sp = bpy.data.lights.new("spot", "SPOT"); sp.energy = 2600; sp.spot_size = math.radians(18); sp.spot_blend = 0.35
sp.color = (1.0, 0.86, 0.68); sp.shadow_soft_size = 0.15
o = bpy.data.objects.new("spot", sp); o.location = (0, 0.2, S - 0.3); sc.collection.objects.link(o)
bpy.ops.mesh.primitive_cylinder_add(radius=0.16, depth=0.05, location=(0, 0.2, S - 0.03))
bpy.context.object.data.materials.append(M["spot_glow"])
# the projection ribbon: a band 3.2 m high across left, rear and right walls, 2.6 m above the floor
z0, z1 = 2.6, 5.8
verts, faces, uvs = [], [], []
run_total = 3 * S
pts = [(-H + 0.01, -H), (-H + 0.01, H - 0.01), (H - 0.01, H - 0.01), (H - 0.01, -H)]
L = [S, S, S]
seg = 24
acc = 0.0
for k in range(3):
    (x0, y0), (x1, y1) = pts[k], pts[k + 1]
    for i in range(seg + 1):
        t = i / seg
        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        u = (acc + t * L[k]) / run_total
        verts += [(x, y, z0), (x, y, z1)]
        uvs += [(u, 0), (u, 1)]
    acc += L[k]
nrow = seg + 1
for k in range(3):
    for i in range(seg):
        a = (k * nrow + i) * 2
        faces.append((a, a + 2, a + 3, a + 1))
me = bpy.data.meshes.new("ribbon"); me.from_pydata(verts, [], faces); me.update()
uv = me.uv_layers.new()
for poly in me.polygons:
    for li in poly.loop_indices:
        uv.data[li].uv = uvs[me.loops[li].vertex_index]
rb = bpy.data.objects.new("ribbon", me); sc.collection.objects.link(rb); rb.data.materials.append(M["proj"])
# a faint haze so the spotlight reads as a beam
vol = bpy.data.materials.new("haze"); vol.use_nodes = True
nt = vol.node_tree; nt.nodes.remove(nt.nodes["Principled BSDF"])
pv = nt.nodes.new("ShaderNodeVolumePrincipled"); pv.inputs["Density"].default_value = 0.012
nt.links.new(pv.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
box("haze", (S - 0.1, S - 0.1, S - 0.1), (0, 0, S / 2), "concrete").data.materials[0] = vol

# the entrance: a narrow slot in the front wall (a dark door void the camera stands in)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
VIEWS = {
    "cube_entrance": dict(loc=(0, -H + 0.25, 1.62), look=(0, 0.6, 2.4), lens=19),
    "cube_water": dict(loc=(-3.6, -3.2, 0.55), look=(0.4, 0.6, 1.6), lens=22),
}


def look(o, target):
    d = Vector(target) - o.location
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


for name, v in VIEWS.items():
    cam.location = v["loc"]; look(cam, v["look"]); cam.data.lens = v["lens"]; cam.data.clip_end = 100
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("[cube] rendered", name, flush=True)
