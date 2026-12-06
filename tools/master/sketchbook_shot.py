"""
Shot 07 proof of concept: the pencil draws the continuous line in the sketchbook while the camera follows it and
descends until the drawing fills the frame exactly. The page carries the real drawing (an image sequence rendered by
drawing.py from the master scene), so the last frame of this shot IS the entrance perspective.

    python sketchbook_shot.py --pages DIR(page_%04d.png) --tips tips.json --out DIR --frames 101 --res 1280 720 --samples 32

PoC props only (table, sketchbook block, pencil): proportions are real, materials are simple. The cafe, the hand and
the architect are Phase D and are not attempted here.
"""
import argparse
import json
import math
import os
import sys

import bpy  # noqa
from mathutils import Matrix, Quaternion, Vector

ap = argparse.ArgumentParser()
ap.add_argument("--pages", required=True)
ap.add_argument("--tips", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--frames", type=int, default=101)
ap.add_argument("--res", nargs=2, type=int, default=[1280, 720])
ap.add_argument("--samples", type=int, default=32)
ap.add_argument("--timber", default="")
ap.add_argument("--hdri", default="")
ap.add_argument("--only", type=int, default=-1, help="render a single frame (index) for tests")
ap.add_argument("--device", default="CPU", help="CPU, OPTIX, CUDA, HIP, METAL, ONEAPI")
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])

PW, PH = 0.42, 0.42 * 9 / 16          # drawing area on the page (16:9, matches the entrance frame)
LENS, SENSOR = 35.0, 36.0
H_END = (PW / 2) / (SENSOR / 2 / LENS)  # camera height at which the drawing fills the frame exactly

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
col = sc.collection


def principled(name, color, rough, metallic=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    return m


def add_box(name, size, loc, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat)
    if bevel:
        m = o.modifiers.new("b", "BEVEL"); m.width = bevel; m.segments = 3
    return o


# table: dark oiled wood (CC0 cedar texture darkened) or plain dark wood
tm = bpy.data.materials.new("table"); tm.use_nodes = True
tb = tm.node_tree.nodes["Principled BSDF"]
tb.inputs["Roughness"].default_value = 0.42
if a.timber and os.path.exists(a.timber):
    tx = tm.node_tree.nodes.new("ShaderNodeTexImage"); tx.image = bpy.data.images.load(a.timber)
    mx = tm.node_tree.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1.0
    mx.inputs[7].default_value = (0.11, 0.075, 0.055, 1)
    tm.node_tree.links.new(tx.outputs[0], mx.inputs[6]); tm.node_tree.links.new(mx.outputs[2], tb.inputs["Base Color"])
    mp = tm.node_tree.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1.2, 1.2, 1.2)
    tc = tm.node_tree.nodes.new("ShaderNodeTexCoord")
    tm.node_tree.links.new(tc.outputs["Object"], mp.inputs[0]); tm.node_tree.links.new(mp.outputs[0], tx.inputs[0])
else:
    tb.inputs["Base Color"].default_value = (0.05, 0.035, 0.025, 1)
bpy.ops.mesh.primitive_cylinder_add(vertices=128, radius=0.38, depth=0.035, location=(0.05, 0.03, -0.0175 - 0.012))
table = bpy.context.object; table.data.materials.append(tm)
m = table.modifiers.new("b", "BEVEL"); m.width = 0.004; m.segments = 3

# sketchbook: a block of pages, the drawing page on top
paper_edge = principled("paper_edge", (0.80, 0.78, 0.72), 0.9)
add_box("block", (PW + 0.05, PH + 0.06, 0.012), (0, 0, -0.006 - 0.0004), paper_edge, bevel=0.0015)
cover = principled("cover", (0.03, 0.03, 0.032), 0.6)
add_box("cover", (PW + 0.056, PH + 0.066, 0.0025), (0, 0, -0.0135), cover, bevel=0.001)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0.0002))
page = bpy.context.object; page.name = "page"; page.scale = (PW + 0.05, PH + 0.06, 1); bpy.ops.object.transform_apply(scale=True)
pm = bpy.data.materials.new("page"); pm.use_nodes = True
nt = pm.node_tree; pb = nt.nodes["Principled BSDF"]; pb.inputs["Roughness"].default_value = 0.8
# page texture: the drawing sequence inside the 16:9 drawing area, plain paper margin around it
seq = sorted(f for f in os.listdir(a.pages) if f.startswith("page_") and f.endswith(".png"))
im = bpy.data.images.load(os.path.join(a.pages, seq[0])); im.source = "SEQUENCE"
tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = im; tx.extension = "EXTEND"
tx.image_user.frame_duration = len(seq); tx.image_user.frame_start = 1; tx.image_user.frame_offset = 0; tx.image_user.use_auto_refresh = True
tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
sx, sy = (PW + 0.05) / PW, (PH + 0.06) / PH
mp.inputs["Scale"].default_value = (sx, sy, 1); mp.inputs["Location"].default_value = (-(sx - 1) / 2, -(sy - 1) / 2, 0)
nt.links.new(tc.outputs["UV"], mp.inputs[0]); nt.links.new(mp.outputs[0], tx.inputs[0])
nt.links.new(tx.outputs[0], pb.inputs["Base Color"])
page.data.materials.append(pm)

# pencil: hexagonal, black lacquer, cedar cone, graphite tip (17.5 cm)
lac = principled("lacquer", (0.015, 0.015, 0.017), 0.28)
cedar = principled("cedar", (0.55, 0.38, 0.25), 0.7)
graph = principled("graphite", (0.06, 0.06, 0.065), 0.35, metallic=0.6)
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.0042, depth=0.155, location=(0, 0, 0.0775 + 0.02))
body = bpy.context.object; body.data.materials.append(lac)
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.0038, radius2=0.0009, depth=0.018, location=(0, 0, 0.011))
cone = bpy.context.object; cone.rotation_euler = (math.pi, 0, 0); cone.data.materials.append(cedar)
bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.0009, radius2=0.00012, depth=0.0035, location=(0, 0, 0.00175))
tip = bpy.context.object; tip.rotation_euler = (math.pi, 0, 0); tip.data.materials.append(graph)
pencil = bpy.data.objects.new("pencil", None); col.objects.link(pencil)
for o in (body, cone, tip):
    o.parent = pencil
# a second pencil lying on the table, a soft eraser block: the only other objects
p2 = add_box("eraser", (0.045, 0.02, 0.012), (PW / 2 + 0.07, -0.06, 0.006 - 0.0145), principled("eraser", (0.75, 0.74, 0.72), 0.85), bevel=0.002)

# light: a tall window to the left (west), the cafe in shadow; HDRI only for faint reflections
bpy.ops.object.light_add(type="AREA", location=(-1.1, 0.25, 0.9))
win = bpy.context.object; win.data.shape = "RECTANGLE"; win.data.size = 1.6; win.data.size_y = 2.2
win.data.energy = 95; win.data.color = (1.0, 0.86, 0.72)
win.rotation_euler = (0, math.radians(-50), math.radians(-12))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs["Strength"].default_value = 0.04
if a.hdri and os.path.exists(a.hdri):
    env = w.node_tree.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(a.hdri)
    w.node_tree.links.new(env.outputs[0], bg.inputs["Color"])

# animation: pencil tip on the drawn line; camera follows, approaches, aligns to the page
tips = json.load(open(a.tips))  # per frame: [x, y] in drawing pixels (1920x1080) or null
def page_xy(p):
    return Vector(((p[0] / 1920 - 0.5) * PW, (0.5 - p[1] / 1080) * PH, 0.0))

cam_d = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cam_d); col.objects.link(cam); sc.camera = cam
cam_d.lens = LENS; cam_d.sensor_width = SENSOR; cam_d.sensor_fit = "HORIZONTAL"
cam_d.dof.use_dof = True
N = a.frames
last_tip = None
first_tip = next(Vector(page_xy(t)) for t in tips if t)
def smooth(x):
    x = min(1.0, max(0.0, x)); return x * x * x * (x * (x * 6 - 15) + 10)
for f in range(N):
    fr = f + 1
    t = tips[f] if f < len(tips) else None
    # pencil: on the line while drawing, then lifted away to the lower right
    if t:
        p = page_xy(t); last_tip = p; lift = 0.0
    else:
        p = last_tip if last_tip is not None else first_tip
        k = sum(1 for q in tips[:f] if q) and (f - max(i for i, q in enumerate(tips[:f + 1]) if q)) if last_tip is not None else 0
        lift = min(1.0, k / 16.0)
    off = Vector((0.34, -0.30, 0.16)) * smooth(lift)
    pencil.location = p + off + Vector((0, 0, 0.0))
    pencil.rotation_euler = (math.radians(38), math.radians(22), math.radians(-30))
    pencil.keyframe_insert("location", frame=fr); pencil.keyframe_insert("rotation_euler", frame=fr)
    # camera: from an oblique over-the-shoulder view to exactly above the page centre
    u = smooth(f / (N - 1))
    look = (p if t or last_tip is not None else first_tip).lerp(Vector((0, 0, 0)), smooth((f - N * 0.45) / (N * 0.55)))
    start = Vector((0.30, -0.62, 0.42)); end = Vector((0, 0, H_END))
    pos = start.lerp(end, u)
    pos.z = pos.z + 0.05 * math.sin(math.pi * u)
    fwd = (look - pos).normalized()
    m_look = fwd.to_track_quat("-Z", "Y")
    m_end = Quaternion((1, 0, 0, 0))  # looking straight down, page "up" (+Y) up in frame
    q = m_look.slerp(m_end, smooth((f - N * 0.35) / (N * 0.65)))
    cam.location = pos
    cam.rotation_mode = "QUATERNION"; cam.rotation_quaternion = q
    cam.keyframe_insert("location", frame=fr); cam.keyframe_insert("rotation_quaternion", frame=fr)
    cam_d.dof.focus_distance = (pos - look).length
    cam_d.dof.aperture_fstop = 2.8 + 30.0 * smooth((f - N * 0.55) / (N * 0.45))
    cam_d.dof.keyframe_insert("focus_distance", frame=fr); cam_d.dof.keyframe_insert("aperture_fstop", frame=fr)

sc.frame_start, sc.frame_end = 1, N
sc.render.fps = 24
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = a.samples
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cycles_device import use_device  # noqa: E402
use_device(a.device)
sc.cycles.use_denoising = True; sc.cycles.use_adaptive_sampling = True
sc.render.resolution_x, sc.render.resolution_y = a.res
sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.4
sc.view_settings.view_transform = "AgX"
try:
    sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
sc.render.image_settings.file_format = "PNG"
os.makedirs(a.out, exist_ok=True)
sc.render.filepath = os.path.join(a.out, "sk_")
json.dump(dict(H_END=H_END, PW=PW, PH=PH, lens=LENS), open(os.path.join(a.out, "shot.json"), "w"))
if a.only >= 0:
    sc.frame_set(a.only + 1)
    sc.render.filepath = os.path.join(a.out, f"test_{a.only:04d}.png")
    bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
print("[sketchbook] done")
