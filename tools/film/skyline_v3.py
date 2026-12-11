"""
The view through the studio window for opening_v3 (shot A): a dense, sophisticated skyline -- many slender supertall
towers of varied heights with setbacks and flat or stepped crowns, a few taller ones spread across the city (no
dominant central tower, no spire), dense mid-rise fabric, a waterfront with piers, water in front, a far shore.
Procedural boxes with floor-band facade materials; the atmosphere (haze, morning fog, sky) is added afterwards in
numpy from the depth pass (opening_v3.py, plate()).

    blender-python skyline_v3.py -- OUT_DIR [--samples 48] [--threads 2] [--res 1920 1080] [--preview]

Writes OUT_DIR/beauty.png (16-bit, Standard view transform), OUT_DIR/depth.png (16-bit, distance along the ray /
20000 m, 0 = sky) and OUT_DIR/skyline.json (camera).
"""
import json
import math
import os
import random
import sys

import bpy
import bmesh  # noqa: E402 (bmesh needs bpy first)
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0]
SAMPLES = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 48
THREADS = int(argv[argv.index("--threads") + 1]) if "--threads" in argv else 2
RES = (int(argv[argv.index("--res") + 1]), int(argv[argv.index("--res") + 2])) if "--res" in argv else (1920, 1080)
PREVIEW = "--preview" in argv
os.makedirs(OUT, exist_ok=True)
rng = random.Random(20261211)

# camera: a high floor, looking across the water at the city (the plate's horizon sits at y ~ 470 of 1080)
CAM_Z = 320.0
FOCAL, SENSOR = 50.0, 36.0
PITCH = math.degrees(math.atan(70 / (FOCAL / SENSOR * RES[0])))
SHORE = 3630.0                     # the waterfront, metres in front of the camera
ZMAX = 20000.0

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 8 if PREVIEW else SAMPLES
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4
sc.cycles.diffuse_bounces = 2
sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 0
sc.render.threads_mode = "FIXED"
sc.render.threads = THREADS
sc.render.resolution_x, sc.render.resolution_y = RES
sc.render.resolution_percentage = 50 if PREVIEW else 100
sc.render.film_transparent = False


def node(nt, kind, **kw):
    n = nt.nodes.new(kind)
    for k, v in kw.items():
        n.inputs[k].default_value = v
    return n


def link(nt, a, b):
    nt.links.new(a, b)


# ------------------------------------------------------------------ geometry (one mesh, per-face attributes)
bm = bmesh.new()
lay_rnd = bm.faces.layers.float.new("rnd")      # per building: facade type and tone
lay_fh = bm.faces.layers.float.new("fh")        # floor height (m)


def box(x0, y0, z0, x1, y1, z1, rnd, fh, rot=0.0, cx=0.0, cy=0.0):
    c, s = math.cos(rot), math.sin(rot)

    def P(x, y, z):
        x, y = x - cx, y - cy
        return bm.verts.new((cx + c * x - s * y, cy + s * x + c * y, z))
    v = [P(x0, y0, z0), P(x1, y0, z0), P(x1, y1, z0), P(x0, y1, z0),
         P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)]
    for f in ((0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)):
        face = bm.faces.new([v[i] for i in f])
        face[lay_rnd] = rnd
        face[lay_fh] = fh


def field(x, y):
    """Where the tall towers gather: several districts across the width, none of them dominant or central."""
    g = 0.0
    for cx, cy, sx, sy, a in ((-1050, 700, 430, 380, 1.0), (330, 1150, 520, 450, 0.95), (1180, 520, 330, 300, 0.7),
                              (-350, 2700, 750, 600, 0.65), (-1950, 1300, 450, 450, 0.4), (1950, 1700, 550, 550, 0.45)):
        g += a * math.exp(-((x - cx) / sx) ** 2 - ((y - SHORE - cy) / sy) ** 2)
    return min(g, 1.2)


def tower(x, y, w, d, h, rnd, fh, rot, cxr, cyr):
    """A tower with a podium, one to three setbacks and a flat or stepped crown."""
    pod = rng.uniform(14, 34) if h > 120 else 0
    if pod:
        box(x - w * 0.62, y - d * 0.62, 0, x + w * 0.62, y + d * 0.62, pod, rnd, fh, rot, cxr, cyr)
    nset = 0 if h < 150 else rng.choice((1, 1, 2, 2, 3))
    cuts = sorted(rng.uniform(0.45, 0.92) for _ in range(nset))
    z0 = pod
    ww, dd = w / 2, d / 2
    for i, cfrac in enumerate(cuts + [1.0]):
        z1 = h * cfrac
        box(x - ww, y - dd, z0, x + ww, y + dd, z1, rnd, fh, rot, cxr, cyr)
        z0 = z1
        k = rng.uniform(0.72, 0.9)
        if rng.random() < 0.35:      # asymmetric setback: one side only
            if rng.random() < 0.5:
                ww *= k
            else:
                dd *= k
        else:
            ww *= k
            dd *= k
    crown = rng.random()
    if h > 200 and crown < 0.45:     # stepped crown: two or three receding tiers
        for t in range(rng.choice((1, 2, 2))):
            ww *= 0.86
            dd *= 0.86
            z1 = z0 + rng.uniform(4, 9)
            box(x - ww, y - dd, z0, x + ww, y + dd, z1, rnd, fh, rot, cxr, cyr)
            z0 = z1
    elif crown < 0.8:                # plant room / parapet
        box(x - ww * 0.55, y - dd * 0.5, z0, x + ww * 0.55, y + dd * 0.5, z0 + rng.uniform(3, 8), rnd, fh, rot, cxr, cyr)
    return z0


ntall = 0
GRID_ROT = math.radians(9)          # the street grid, a little rotated to the view: two faces of each tower read
BW, BD, ST, AV = 72.0, 210.0, 18.0, 30.0
for i in range(-42, 43):
    for j in range(0, 25):
        bx = i * (BW + AV)
        by = SHORE + 40 + j * (BD + ST)
        # rotate the block origin about the shore centre
        cxr, cyr = 0.0, SHORE
        c, s = math.cos(GRID_ROT), math.sin(GRID_ROT)
        wx = cxr + c * bx - s * (by - cyr)
        wy = cyr + s * bx + c * (by - cyr)
        if wy < SHORE + 25:
            continue
        reach = 2600 + 2400 * math.exp(-(wx / 2600) ** 2)          # the island narrows toward its ends
        if wy > SHORE + reach or abs(wx) > 4300 or abs(wx) > wy * 0.38 + 300:   # (and outside the view)
            continue
        f = field(wx, wy)
        # lots along the block
        yy = by
        while yy < by + BD - 8:
            lot_d = rng.uniform(20, 46)
            xx = bx
            while xx < bx + BW - 8:
                lot_w = rng.uniform(18, 40)
                w = min(lot_w, bx + BW - xx) - 2
                d = min(lot_d, by + BD - yy) - 2
                ux, uy = xx + w / 2, yy + d / 2
                rnd = rng.random()
                fh = rng.choice((3.3, 3.6, 4.0, 4.2))
                near = min(1.0, (wy - SHORE) / 450.0)           # the waterfront rows stay low
                p_tall = (0.006 + 0.2 * f ** 1.5) * near
                if rng.random() < p_tall and w > 15:
                    h = rng.uniform(140, 240) + f * rng.uniform(40, 200)
                    if rng.random() < 0.3 * f:
                        h = max(h, rng.uniform(290, 440))          # supertall
                    slim = rng.uniform(10, 18) if h > 270 else rng.uniform(5, 9)
                    tw = max(14.0, min(h / slim, 46.0))
                    td = tw * rng.uniform(0.7, 1.3)
                    tower(ux, uy, tw, td, h, rnd, fh, GRID_ROT, cxr, cyr)
                    ntall += 1
                    xx += max(lot_w, tw * 0.8) + 2
                    continue
                h = max(9.0, rng.lognormvariate(math.log(24 + 55 * f), 0.5))
                if h > 140:
                    h = rng.uniform(60, 140)
                if rng.random() < 0.18 and h > 30:               # mid-rise with one setback
                    box(ux - w / 2, uy - d / 2, 0, ux + w / 2, uy + d / 2, h * 0.75, rnd, fh, GRID_ROT, cxr, cyr)
                    box(ux - w * 0.4, uy - d * 0.4, h * 0.75, ux + w * 0.4, uy + d * 0.4, h, rnd, fh, GRID_ROT, cxr, cyr)
                else:
                    box(ux - w / 2, uy - d / 2, 0, ux + w / 2, uy + d / 2, h, rnd, fh, GRID_ROT, cxr, cyr)
                xx += lot_w + 1
            yy += lot_d + 1
# piers along the waterfront and a low promenade
for i in range(-30, 31):
    if rng.random() < 0.45:
        x = i * 110 + rng.uniform(-20, 20)
        L = rng.uniform(80, 220)
        box(x - 9, SHORE - L, 0, x + 9, SHORE + 10, rng.uniform(3, 9), 0.95, 4.0)
box(-6000, SHORE - 4, 0, 6000, SHORE + 30, 2.5, 0.97, 4.0)
# the far city and the far shore: low, wide, lost in the haze
for k in range(1400):
    x = rng.uniform(-9000, 9000)
    y = rng.uniform(10500, 15000)
    h = rng.lognormvariate(math.log(25), 0.6) * (2.5 if rng.random() < 0.05 else 1)
    box(x, y, 0, x + rng.uniform(30, 120), y + rng.uniform(30, 120), min(h, 200), rng.random(), 3.6)
print("[geometry] tall towers:", ntall, "faces:", len(bm.faces), flush=True)

me = bpy.data.meshes.new("city")
bm.to_mesh(me)
bm.free()
city = bpy.data.objects.new("city", me)
sc.collection.objects.link(city)
# land: the island and the far shore (with gentle hills)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, SHORE + 2700, 1.2))
land = bpy.context.object
land.scale = (9000, 5500, 1)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 13000, 1.0))
land2 = bpy.context.object
land2.scale = (30000, 6000, 1)
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0))
water = bpy.context.object
water.scale = (80000, 80000, 1)
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(0, 21000, -80), segments=64, ring_count=32)
hills = bpy.context.object
hills.scale = (22000, 3500, 330)

# ------------------------------------------------------------------ materials
def facade_material():
    m = bpy.data.materials.new("facade")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial")
    geo = node(nt, "ShaderNodeNewGeometry")
    rnd = nt.nodes.new("ShaderNodeAttribute"); rnd.attribute_type = "GEOMETRY"; rnd.attribute_name = "rnd"
    fh = nt.nodes.new("ShaderNodeAttribute"); fh.attribute_type = "GEOMETRY"; fh.attribute_name = "fh"
    sep = node(nt, "ShaderNodeSeparateXYZ"); link(nt, geo.outputs["Position"], sep.inputs[0])
    nsep = node(nt, "ShaderNodeSeparateXYZ"); link(nt, geo.outputs["Normal"], nsep.inputs[0])

    def math_(op, a, b=None, clamp=False):
        n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for idx, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[idx].default_value = v
            else:
                link(nt, v, n.inputs[idx])
        return n.outputs[0]
    # horizontal coordinate along the facade: x on faces looking along y, y on faces looking along x
    ax = math_("ABSOLUTE", nsep.outputs[0])
    u = nt.nodes.new("ShaderNodeMix"); u.data_type = "FLOAT"
    link(nt, ax, u.inputs["Factor"]); link(nt, sep.outputs[0], u.inputs["A"]); link(nt, sep.outputs[1], u.inputs["B"])
    # floors
    zf = math_("FRACT", math_("DIVIDE", sep.outputs[2], fh.outputs["Fac"]))
    # spandrel height varies per building: 0.18 (curtain wall) .. 0.55 (masonry)
    sp = math_("ADD", math_("MULTIPLY", math_("FRACT", math_("MULTIPLY", rnd.outputs["Fac"], 7.31)), 0.37), 0.18)
    band = math_("LESS_THAN", zf, sp)
    # bays / piers: spacing 3 .. 9 m; on curtain walls (low spandrel) the mullions are faint
    mw = math_("ADD", math_("MULTIPLY", math_("FRACT", math_("MULTIPLY", rnd.outputs["Fac"], 13.7)), 6.0), 3.0)
    uf = math_("FRACT", math_("DIVIDE", u.outputs["Result"], mw))
    pw = math_("ADD", math_("MULTIPLY", sp, 0.5), 0.02)
    pier = math_("MULTIPLY", math_("LESS_THAN", uf, pw), math_("MULTIPLY", math_("GREATER_THAN", sp, 0.3), 0.85))
    solid = math_("MAXIMUM", band, pier)
    # building tone (stone / metal) and glass tone
    t0 = math_("FRACT", math_("MULTIPLY", rnd.outputs["Fac"], 3.17))
    dark = math_("LESS_THAN", t0, 0.3)                      # about a third: dark glass and bronze towers
    tone = math_("ADD", math_("MULTIPLY", t0, 0.55), 0.2)
    tone = math_("ADD", math_("MULTIPLY", tone, math_("SUBTRACT", 1.0, dark)), math_("MULTIPLY", dark, math_("ADD", math_("MULTIPLY", t0, 0.3), 0.05)))
    gl = math_("ADD", math_("MULTIPLY", math_("FRACT", math_("MULTIPLY", rnd.outputs["Fac"], 5.53)), 0.10), 0.04)
    # a little floor-to-floor variation in the glass (blinds, reflections)
    nz = node(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.35
    comb = node(nt, "ShaderNodeCombineXYZ")
    link(nt, u.outputs["Result"], comb.inputs[0]); link(nt, math_("FLOOR", math_("DIVIDE", sep.outputs[2], fh.outputs["Fac"])), comb.inputs[1])
    link(nt, rnd.outputs["Fac"], comb.inputs[2])
    link(nt, comb.outputs[0], nz.inputs["Vector"])
    glv = math_("MULTIPLY", gl, math_("ADD", math_("MULTIPLY", nz.outputs["Fac"], 1.2), 0.4))
    glv = math_("MULTIPLY", glv, math_("SUBTRACT", 1.0, math_("MULTIPLY", dark, 0.6)))
    # roofs
    roof = math_("GREATER_THAN", nsep.outputs[2], 0.5)
    base = nt.nodes.new("ShaderNodeMix"); base.data_type = "FLOAT"
    link(nt, solid, base.inputs["Factor"]); link(nt, glv, base.inputs["A"]); link(nt, tone, base.inputs["B"])
    col = nt.nodes.new("ShaderNodeMix"); col.data_type = "FLOAT"
    link(nt, roof, col.inputs["Factor"]); link(nt, base.outputs["Result"], col.inputs["A"]); col.inputs["B"].default_value = 0.32
    rough = nt.nodes.new("ShaderNodeMix"); rough.data_type = "FLOAT"
    link(nt, math_("MAXIMUM", solid, roof), rough.inputs["Factor"]); rough.inputs["A"].default_value = 0.08
    rough.inputs["B"].default_value = 0.85
    bsdf = node(nt, "ShaderNodeBsdfPrincipled")
    link(nt, col.outputs["Result"], bsdf.inputs["Base Color"])
    link(nt, rough.outputs["Result"], bsdf.inputs["Roughness"])
    spec = nt.nodes.new("ShaderNodeMix"); spec.data_type = "FLOAT"
    link(nt, math_("MAXIMUM", solid, roof), spec.inputs["Factor"]); spec.inputs["A"].default_value = 0.9
    spec.inputs["B"].default_value = 0.3
    link(nt, spec.outputs["Result"], bsdf.inputs["Specular IOR Level"])
    link(nt, bsdf.outputs[0], out.inputs["Surface"])
    return m


def plain(name, v, rough, spec=0.5, bump=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (v, v, v, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = spec
    if bump:
        nt = m.node_tree
        nz = node(nt, "ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 0.08
        nz.inputs["Detail"].default_value = 6
        tc = node(nt, "ShaderNodeTexCoord")
        mp = node(nt, "ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1.0, 4.0, 1.0)
        link(nt, tc.outputs["Object"], mp.inputs["Vector"])
        link(nt, mp.outputs[0], nz.inputs["Vector"])
        bp = node(nt, "ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        link(nt, nz.outputs["Fac"], bp.inputs["Height"])
        link(nt, bp.outputs["Normal"], b.inputs["Normal"])
    return m


city.data.materials.append(facade_material())
land.data.materials.append(plain("land", 0.18, 0.9))
land2.data.materials.append(plain("land2", 0.18, 0.9))
water.data.materials.append(plain("water", 0.03, 0.12, 0.5, bump=0.6))
hills.data.materials.append(plain("hills", 0.2, 0.9))

# ------------------------------------------------------------------ light: hazy morning sun from the upper left, behind the city
w = bpy.data.worlds.new("sky")
sc.world = w
w.use_nodes = True
wn = w.node_tree
bg = wn.nodes["Background"]
tc = node(wn, "ShaderNodeTexCoord")
sep = node(wn, "ShaderNodeSeparateXYZ")
link(wn, tc.outputs["Generated"], sep.inputs[0])
ramp = node(wn, "ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.0
ramp.color_ramp.elements[0].color = (0.85, 0.86, 0.88, 1)
ramp.color_ramp.elements[1].position = 0.35
ramp.color_ramp.elements[1].color = (0.42, 0.46, 0.52, 1)
link(wn, sep.outputs[2], ramp.inputs["Fac"])
link(wn, ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.9
sun_d = Vector((0.55, -0.62, -0.42)).normalized()     # travelling toward the camera from the upper left
bpy.ops.object.light_add(type="SUN")
sun = bpy.context.object
sun.data.energy = 7.0
sun.data.angle = math.radians(1.5)
sun.rotation_euler = sun_d.to_track_quat("-Z", "Y").to_euler()

bpy.ops.object.camera_add(location=(0, 0, CAM_Z), rotation=(math.radians(90 - PITCH), 0, 0))
cam = bpy.context.object
cam.data.lens = FOCAL
cam.data.sensor_width = SENSOR
cam.data.sensor_fit = "HORIZONTAL"
cam.data.clip_end = 60000
sc.camera = cam

sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.view_settings.exposure = 0.0
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_depth = "16"
sc.render.filepath = os.path.join(OUT, "beauty.png")
bpy.ops.render.render(write_still=True)
print("[render] beauty", flush=True)

# depth: distance along the ray / ZMAX, sky = 0
dm = bpy.data.materials.new("depth")
dm.use_nodes = True
nt = dm.node_tree
nt.nodes.clear()
o = node(nt, "ShaderNodeOutputMaterial")
cd = node(nt, "ShaderNodeCameraData")
dv = nt.nodes.new("ShaderNodeMath"); dv.operation = "DIVIDE"; dv.inputs[1].default_value = ZMAX
link(nt, cd.outputs["View Distance"], dv.inputs[0])
em = node(nt, "ShaderNodeEmission")
link(nt, dv.outputs[0], em.inputs["Color"])
link(nt, em.outputs[0], o.inputs["Surface"])
sc.view_layers[0].material_override = dm
bg.inputs["Strength"].default_value = 0.0
sun.hide_render = True
sc.cycles.samples = 1
sc.cycles.use_denoising = False
sc.cycles.filter_width = 0.01
sc.render.dither_intensity = 0.0
sc.render.image_settings.color_management = "OVERRIDE"
sc.render.image_settings.view_settings.view_transform = "Raw"
sc.render.filepath = os.path.join(OUT, "depth.png")
bpy.ops.render.render(write_still=True)
print("[render] depth", flush=True)
json.dump({"cam_z": CAM_Z, "focal_mm": FOCAL, "sensor_mm": SENSOR, "pitch_deg": PITCH, "res": RES, "zmax": ZMAX,
           "shore": SHORE, "sun_dir": list(sun_d), "tall_towers": ntall}, open(os.path.join(OUT, "skyline.json"), "w"), indent=1)
print("[done]", flush=True)
