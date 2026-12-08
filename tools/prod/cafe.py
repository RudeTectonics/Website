"""
The café of the opening: an intimate, shadowed architectural café behind a monumental frameless glass façade; an
elderly architect at a small round table, drawing the Meridian tower in his notebook; the city beyond the glass.

    python cafe.py OUT.blend --plate CITY_PLATE.png --pages NOTEBOOK_DIR --tex P3/mat2k [--palms]

- The city beyond the glass is a rendered plate (tools/prod: the world rendered from the café's own eye point,
  `PLATE_CAM`), mapped on a plane perpendicular to the view at 70 m, so it lines up exactly from the shot cameras
  (which sit within a metre of that eye); real palms and planters just outside the glass give true parallax.
- The page on the right of the open notebook plays the notebook engine's drawing frames (page/page_%04d.jpg);
  the pencil tip follows pen.json; the drawing hand is attached to the pencil.
- The figure is a stand-in modelled for silhouette and soft focus (skin-modifier body, wool coat, grey hair, aged
  hand). It is seen from behind, over the shoulder and in shallow focus only: it is not presented as a scan or as
  a real person.
- Four shots, 24 fps, 144 frames (6.0 s): S1 0-42 behind the architect (slow push-in), S2 43-73 over the shoulder,
  S3 74-107 macro of hand, pencil and paper, S4 108-143 overhead of the page (matching the transition's first
  frame). Each shot is its own camera, bound to the timeline with markers.

Local frame: +y toward the glass (and the city), x to the right, z up, metres; the café floor is z = 0.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p3"))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
sys.path.insert(0, HERE)
import arch as A  # noqa: E402
import geom as G  # noqa: E402

FPS = 24
SHOTS = dict(S1=(0, 42), S2=(43, 73), S3=(74, 107), S4=(108, 143))
GLASS_Y = 4.2
TABLE = Vector((0.0, 2.62, 0.745))          # table top centre
PAGE = dict(w=0.20, h=0.30)                 # one page, portrait (2:3)
NOTE_C = Vector((0.03, 2.60, 0.752))        # notebook spread centre
PLATE_D = 70.0
# the plate camera in the world (plan coordinates) and the café eye it corresponds to (local)
PLATE_CAM = dict(eye=(150.0, -236.0, 5.0), target=(832.0, -200.0, 5.0 + 682.0 * math.tan(math.radians(10.0))), lens=18.0)
EYE_LOCAL = Vector((0.0, -0.8, 1.45))


# ------------------------------------------------------------------------------------------------ materials

def P(name, color, rough=0.5, metallic=0.0, coat=0.0, ss=0.0, sheen=0.0, emission=None, strength=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Coat Weight"].default_value = coat
    if ss:
        b.inputs["Subsurface Weight"].default_value = ss
        b.inputs["Subsurface Radius"].default_value = (0.012, 0.005, 0.003)
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
    if emission:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def bump(m, scale, strength, detail=6.0, stretch=None):
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    vec = tc.outputs["Object"]
    if stretch:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = stretch
        nt.links.new(vec, mp.inputs["Vector"])
        vec = mp.outputs[0]
    nt.links.new(vec, nz.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = strength
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return m


def image_mat(name, path, emission=False, seq=0, colorspace="sRGB", rough=0.8):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    im = bpy.data.images.load(path, check_existing=True)
    if seq:
        im.source = "SEQUENCE"
        t.image_user.frame_duration = seq
        t.image_user.use_auto_refresh = True
        t.image_user.use_cyclic = False
    try:
        im.colorspace_settings.name = colorspace
    except TypeError:
        im.colorspace_settings.name = "sRGB"
    t.image = im
    if emission:
        nt.nodes.remove(b)
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(t.outputs["Color"], em.inputs["Color"])
        em.inputs["Strength"].default_value = 1.0
        nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    else:
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = rough
    return m, t


def mesh(name, verts, faces, mats, mat_idx=None, uvs=None, coll=None, smooth=False):
    ob = G.fast_mesh(name, np.asarray(verts, float), faces, mats=mats if isinstance(mats, list) else [mats],
                     mat_idx=mat_idx, uvs=uvs, coll=coll, smooth=smooth)
    return ob


def box(name, c, size, mat, coll, rot=0.0):
    mb = A.MB(name)
    mb.box(c, size, mat, rot=rot)
    return mb.build(coll)


# ------------------------------------------------------------------------------------------------ room

def build_room(coll, M):
    mb = A.MB("cafe_room")
    mb.prism(A.rrect(16.0, 14.0, 0.0, 1) + [0.0, 0.0], -0.2, 0.0, M["floor"])                 # floor
    mb.prism(A.rrect(16.0, 14.0, 0.0, 1) + [0.0, 0.0], 5.6, 5.8, M["ceiling"])                # ceiling slab
    mb.box((-6.0, -1.0, 2.8), (0.4, 10.4, 5.6), M["concrete"])                                  # left wall
    mb.box((0.0, -5.6, 2.8), (16.0, 0.4, 5.6), M["wall_dark"])                                  # back wall
    mb.box((6.5, -1.0, 2.8), (0.4, 10.4, 5.6), M["wall_dark"])                                  # right wall
    # timber slats under the ceiling (rhythm, shadow), stopping short of the glass
    for x in np.arange(-5.6, 6.2, 0.22):
        mb.box((x, -0.6, 5.52), (0.06, 9.4, 0.14), M["timber"])
    # bar counter in the dark depth (warm, out of focus in S1)
    mb.box((3.6, -3.6, 0.55), (4.2, 0.8, 1.1), M["timber"])
    mb.box((3.6, -3.6, 1.12), (4.3, 0.9, 0.05), M["stone"])
    room = mb.build(coll)
    # the monumental frameless glass façade: four panes with glass fins, a thin floor channel and head
    gl = A.MB("cafe_glass")
    for k, x in enumerate(np.linspace(-6.0, 6.0, 5)[:-1]):
        gl.box((x + 1.5, GLASS_Y, 2.8), (2.99, 0.024, 5.6), M["glass"])
    glass = gl.build(coll)
    fr = A.MB("cafe_glass_channel")
    fr.box((0.0, GLASS_Y, 0.02), (12.4, 0.12, 0.04), M["bronze"])
    fr.box((0.0, GLASS_Y, 5.6), (12.4, 0.12, 0.08), M["bronze"])
    channel = fr.build(coll)
    # terrace outside, planters with real plants for parallax
    ter = A.MB("cafe_terrace")
    ter.box((0.0, GLASS_Y + 4.0, -0.1), (16.0, 8.0, 0.2), M["stone"])
    ter.box((0.0, GLASS_Y + 8.4, 0.45), (16.0, 0.4, 1.1), M["concrete"])                       # parapet
    terrace = ter.build(coll)
    return [room, glass, channel, terrace]


def build_plate(coll, plate_path):
    """The city plate on a plane at PLATE_D, perpendicular to the plate camera's axis, from EYE_LOCAL."""
    lens = PLATE_CAM["lens"]
    w = 2 * PLATE_D * 18.0 / lens
    h = w * 9 / 16
    pitch = math.atan2(PLATE_CAM["target"][2] - PLATE_CAM["eye"][2],
                       math.hypot(PLATE_CAM["target"][0] - PLATE_CAM["eye"][0], PLATE_CAM["target"][1] - PLATE_CAM["eye"][1]))
    m, _ = image_mat("city_plate", plate_path, emission=True, colorspace="AgX Base sRGB")
    V = [(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)]
    ob = mesh("city_plate", V, np.array([[0, 1, 2, 3]]), m, uvs=np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float), coll=coll)
    ob.location = EYE_LOCAL + Vector((0, PLATE_D * math.cos(pitch), PLATE_D * math.sin(pitch)))
    ob.rotation_euler = (pitch, 0, 0)
    ob.visible_shadow = False
    return ob, pitch


def build_table_and_chair(coll, M):
    """A timber worktable (storyboard 01), dark steel legs; a bentwood chair; a dark ceramic mug and a few books."""
    mb = A.MB("cafe_table")
    mb.box((TABLE.x + 0.1, TABLE.y, TABLE.z - 0.02), (1.5, 0.82, 0.04), M["timber"])
    for dx in (-0.62, 0.82):
        for dy in (-0.34, 0.34):
            mb.box((TABLE.x + dx, TABLE.y + dy, (TABLE.z - 0.04) / 2), (0.04, 0.04, TABLE.z - 0.04), M["steel"])
    table = mb.build(coll)
    n = 48
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    circ = np.stack([np.cos(ang), np.sin(ang)], -1)
    ch = A.MB("cafe_chair")
    cy = 2.0
    ch.prism(circ * 0.21 + [0.0, cy], 0.44, 0.47, M["timber_dark"])
    for (dx, dy) in [(-0.17, -0.15), (0.17, -0.15), (-0.17, 0.15), (0.17, 0.15)]:
        ch.tube(np.array([[dx * 1.1, cy + dy * 1.1, 0.0], [dx, cy + dy, 0.45]]), [0.016, 0.014], M["timber_dark"], sides=8)
    hoop = np.array([[0.2 * math.cos(t), cy - 0.2 * math.sin(t) * 0.6 - 0.12, 0.47 + 0.42 * math.sin(t)] for t in np.linspace(0.15, math.pi - 0.15, 24)])
    ch.tube(hoop, 0.014, M["timber_dark"], sides=8)
    chair = ch.build(coll)
    cu = A.MB("cafe_mug")
    cc = (TABLE.x - 0.42, TABLE.y - 0.16)
    cu.prism(circ * 0.042 + cc, TABLE.z, TABLE.z + 0.095, M["mug"], cap_top=False)
    cu.prism(circ * 0.038 + cc, TABLE.z + 0.075, TABLE.z + 0.077, M["coffee"])
    cu.tube(np.array([[cc[0] - 0.042, cc[1], TABLE.z + 0.075], [cc[0] - 0.07, cc[1], TABLE.z + 0.06],
                      [cc[0] - 0.07, cc[1], TABLE.z + 0.03], [cc[0] - 0.042, cc[1], TABLE.z + 0.02]]), 0.006, M["mug"], sides=8)
    # books, stacked, slightly rotated
    z = TABLE.z
    for k, (w, d, h, col) in enumerate([(0.24, 0.17, 0.03, (0.18, 0.1, 0.06)), (0.22, 0.16, 0.025, (0.08, 0.09, 0.1)),
                                         (0.2, 0.15, 0.02, (0.5, 0.45, 0.36))]):
        m = P(f"book_{k}", col, 0.6)
        cu.box((TABLE.x + 0.55, TABLE.y + 0.12, z + h / 2), (w, d, h), m, rot=0.12 * (k - 1))
        z += h
    mug = cu.build(coll)
    return [table, chair, mug]


def build_notebook(coll, pages_dir, left_page):
    """Open notebook: a dark leather cover, two slightly curved pages; the right page plays the drawing frames."""
    cov = box("notebook_cover", (NOTE_C.x, NOTE_C.y, NOTE_C.z - 0.004), (0.43, 0.315, 0.006),
              P("leather", (0.035, 0.03, 0.028), 0.55, coat=0.1), coll)
    obs = [cov]
    seq_m, seq_t = image_mat("page_right", os.path.join(pages_dir, "t_0001.jpg"), seq=144, rough=0.85)
    left_m, _ = image_mat("page_left", left_page, rough=0.85)
    for side, m in ((1, seq_m), (-1, left_m)):
        nu, nv = 24, 2
        V, UV = [], []
        for i in range(nu + 1):
            u = i / nu
            x = side * (0.004 + u * PAGE["w"])
            z = 0.008 * math.sin(math.pi * (1 - u) * 0.5) ** 2 * (1 - u)       # curl up toward the spine
            for j in range(nv + 1):
                v = j / nv
                y = -PAGE["h"] / 2 + v * PAGE["h"]
                V.append((NOTE_C.x + x, NOTE_C.y + y, NOTE_C.z + 0.002 + z))
                UV.append((u if side > 0 else 1 - u, v))
        F = []
        for i in range(nu):
            for j in range(nv):
                a = i * (nv + 1) + j
                q = [a, a + nv + 1, a + nv + 2, a + 1]
                F.append(q if side > 0 else q[::-1])
        F = np.array(F)
        loop_uv = np.array([UV[k] for f in F for k in f], float)
        ob = mesh("notebook_page_R" if side > 0 else "notebook_page_L", V, F, m, uvs=loop_uv, coll=coll, smooth=True)
        obs.append(ob)
    return obs, seq_t


def page_frame(f):
    """timeline frame -> notebook drawing frame (0 during S1; S2-S4 play the 104 drawing frames)"""
    if f < 43:
        return 0
    return int(round(min(103, (f - 43) * 103 / 100)))


def page_to_world(x, y):
    """pen.json page coordinates (0..1, y down) -> world point on the right page."""
    return Vector((NOTE_C.x + 0.004 + x * PAGE["w"], NOTE_C.y + PAGE["h"] / 2 - y * PAGE["h"], NOTE_C.z + 0.0035))


# ------------------------------------------------------------------------------------------------ pencil, hand, figure

PENCIL_DIR = Vector((0.30, -0.42, 0.86)).normalized()      # from the tip toward the end held in the hand


def build_pencil(coll):
    mb = A.MB("pencil")
    n = 6
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    hexr = np.stack([np.cos(ang), np.sin(ang)], -1) * 0.0037
    lac = P("pencil_lacquer", (0.012, 0.05, 0.035), 0.3, coat=0.6)
    wood = P("pencil_wood", (0.72, 0.56, 0.38), 0.7)
    lead = P("pencil_lead", (0.04, 0.04, 0.045), 0.35, metallic=0.4)
    brass = P("pencil_ferrule", (0.7, 0.55, 0.3), 0.3, metallic=1.0)
    # pencil built along +z from the tip (z = 0)
    mb.loft([np.c_[hexr * 0.08, np.full(n, 0.0)], np.c_[hexr * 0.25, np.full(n, 0.004)]], lead, smooth=True)
    mb.loft([np.c_[hexr * 0.25, np.full(n, 0.004)], np.c_[hexr, np.full(n, 0.02)]], wood, smooth=False)
    mb.prism(hexr, 0.02, 0.16, lac, cap_bot=False)
    mb.prism(hexr * 1.02, 0.16, 0.172, brass)
    pen = mb.build(coll)
    return pen


def skin_body(name, joints, edges, radii, mat, coll, levels=2):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(j) for j in joints], edges, [])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    md = ob.modifiers.new("skin", "SKIN")
    md.use_smooth_shade = True
    for i, r in enumerate(radii):
        sv = me.skin_vertices[0].data[i]
        sv.radius = (r[0], r[1]) if isinstance(r, tuple) else (r, r)
    me.skin_vertices[0].data[0].use_root = True
    sd = ob.modifiers.new("subd", "SUBSURF")
    sd.levels = levels
    sd.render_levels = levels
    me.materials.append(mat)
    return ob


def build_hand(coll, skin, coat, cuff, beads=None):
    """Right hand gripping the pencil (local frame: pencil axis = +z, tip at the origin; the hand rests toward +x, -y,
    the side the pencil leans to). Fingers stay close to the pencil; ring and little finger curl under the palm."""
    J = [(0.002, 0.007, 0.026), (0.004, 0.009, 0.047), (0.012, 0.01, 0.066),      # 0-2 index: tip, middle, knuckle
         (0.032, 0.004, 0.082),                                                    # 3 palm, index side
         (0.045, -0.012, 0.09),                                                    # 4 palm centre
         (0.058, -0.022, 0.104),                                                   # 5 wrist
         (-0.008, -0.004, 0.03), (-0.004, -0.016, 0.05), (0.015, -0.022, 0.07),    # 6-8 thumb tip -> base
         (0.008, -0.009, 0.024), (0.018, -0.012, 0.045), (0.03, -0.01, 0.068),     # 9-11 middle (under the pencil)
         (0.028, -0.024, 0.05), (0.038, -0.022, 0.07),                             # 12-13 ring, curled
         (0.04, -0.03, 0.058), (0.047, -0.026, 0.074)]                             # 14-15 little, curled
    E = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (6, 7), (7, 8), (8, 4), (9, 10), (10, 11), (11, 4), (12, 13), (13, 4),
         (14, 15), (15, 4)]
    R = [0.0056, 0.0064, 0.0072, 0.016, 0.019, 0.018, 0.0062, 0.0072, 0.0098, 0.0058, 0.0066, 0.0074, 0.0058, 0.0068,
         0.0052, 0.006]
    hand = skin_body("architect_hand", J, E, R, skin, coll, levels=2)
    # cuff and coat sleeve, continuing from the wrist toward the elbow
    w = np.array(J[5])
    d = np.array([0.55, -0.45, 0.7])
    d /= np.linalg.norm(d)
    mb = A.MB("architect_sleeve")
    mb.tube(np.array([w + d * 0.005, w + d * 0.03]), [0.026, 0.028], cuff, sides=16)
    mb.tube(np.array([w + d * 0.03, w + d * 0.3]), [0.036, 0.045], coat, sides=16)
    sleeve = mb.build(coll)
    # two strands of wooden beads on the wrist (storyboard 03)
    bb = A.MB("architect_beads")
    u = np.cross(d, [0, 0, 1.0]); u /= np.linalg.norm(u); v = np.cross(d, u)
    for strand, off in enumerate((0.012, 0.026)):
        c0 = w + d * off
        for k in range(16):
            t = 2 * math.pi * k / 16
            p = c0 + (u * math.cos(t) + v * math.sin(t)) * 0.027
            ring = A.superellipse(0.0072, 0.0072, 2.0, 10) + [p[0], p[1]]
            bb.prism(ring, p[2] - 0.0036, p[2] + 0.0036, beads)
    beadob = bb.build(coll)
    return hand, sleeve, beadob


def build_figure(coll, M):
    """The seated architect, modelled for silhouette and soft focus."""
    coat, skin, hair = M["coat"], M["skin"], M["hair"]
    J = [(0.0, 2.02, 0.53),              # 0 pelvis
         (0.0, 2.05, 0.74), (0.0, 2.12, 0.98), (0.0, 2.19, 1.17),     # 1 spine, 2 chest, 3 neck base
         (-0.19, 2.15, 1.13), (0.19, 2.15, 1.13),                     # 4, 5 shoulders
         (-0.27, 2.30, 0.90), (0.2, 2.17, 1.06),                      # 6, 7 elbows (the right forearm travels with the hand)
         (-0.3, 2.5, 0.775), (0.2, 2.16, 1.08),                       # 8 left wrist, 9 (unused: folded into the shoulder)
         (-0.1, 2.05, 0.5), (0.1, 2.05, 0.5), (-0.12, 2.46, 0.5), (0.12, 2.46, 0.5),   # 10-13 hips, knees
         (-0.12, 2.5, 0.08), (0.12, 2.5, 0.08)]                       # 14, 15 ankles
    E = [(0, 1), (1, 2), (2, 3), (2, 4), (2, 5), (4, 6), (6, 8), (5, 7), (7, 9), (0, 10), (0, 11), (10, 12), (11, 13),
         (12, 14), (13, 15)]
    R = [(0.17, 0.13), (0.15, 0.11), (0.2, 0.13), 0.062, 0.075, 0.075, 0.058, 0.058, 0.042, 0.042, 0.09, 0.09,
         0.072, 0.072, 0.05, 0.05]
    body = skin_body("architect_body", J, E, R, coat, coll)
    # head, ears, hair (grey, short, a little unruly), collar
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.0, location=(0.0, 2.22, 1.315))
    head = bpy.context.object
    head.name = "architect_head"
    head.scale = (0.088, 0.1, 0.115)
    head.rotation_euler = (math.radians(14), 0, 0)
    head.data.materials.append(skin)
    for o in [head]:
        for c in o.users_collection:
            c.objects.unlink(o)
        coll.objects.link(o)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.0, location=(0.0, 2.205, 1.335))
    cap = bpy.context.object
    cap.name = "architect_hair"
    cap.scale = (0.093, 0.104, 0.112)
    cap.rotation_euler = (math.radians(8), 0, 0)
    cap.data.materials.append(hair)
    # keep only the back and top of the cap (the face side is bare)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(cap.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().y > 0.35 and f.calc_center_median().z < 0.55],
                     context="FACES")
    bm.to_mesh(cap.data)
    bm.free()
    for c in cap.users_collection:
        c.objects.unlink(cap)
    coll.objects.link(cap)
    sd = cap.modifiers.new("subd", "SUBSURF"); sd.levels = 1; sd.render_levels = 2
    tx = bpy.data.textures.new("hair_tufts", "CLOUDS")
    tx.noise_scale = 0.03
    dp = cap.modifiers.new("tufts", "DISPLACE")
    dp.texture = tx
    dp.strength = 0.012
    dp.mid_level = 0.55
    for sx in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=1.0, location=(sx * 0.088, 2.235, 1.31))
        ear = bpy.context.object
        ear.scale = (0.008, 0.019, 0.027)
        ear.data.materials.append(skin)
        for c in ear.users_collection:
            c.objects.unlink(ear)
        coll.objects.link(ear)
    # hair tied back in a bun; glasses (thin dark frames, temples over the ears); a short grey beard
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0, location=(0.0, 2.115, 1.36))
    bun = bpy.context.object
    bun.name = "architect_bun"
    bun.scale = (0.036, 0.03, 0.034)
    bun.data.materials.append(hair)
    tx2 = bpy.data.textures.new("bun_tufts", "CLOUDS")
    tx2.noise_scale = 0.05
    dpb = bun.modifiers.new("tufts", "DISPLACE"); dpb.texture = tx2; dpb.strength = 0.006
    gl = A.MB("architect_glasses")
    for sx in (-1, 1):
        ring = A.superellipse(0.044, 0.032, 3.0, 24) + [sx * 0.034, 0.0]
        pts = np.c_[ring[:, 0], np.full(len(ring), 2.335), 1.33 + ring[:, 1]]
        gl.tube(np.vstack([pts, pts[:1]]), 0.0016, M["lamp_metal"], sides=6, cap=False)
        gl.tube(np.array([[sx * 0.056, 2.335, 1.335], [sx * 0.09, 2.3, 1.335], [sx * 0.094, 2.2, 1.325],
                          [sx * 0.09, 2.18, 1.30]]), 0.0016, M["lamp_metal"], sides=6)
    gl.tube(np.array([[-0.013, 2.336, 1.335], [0.013, 2.336, 1.335]]), 0.0016, M["lamp_metal"], sides=6)
    gl.build(coll)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0, location=(0.0, 2.29, 1.235))
    beard = bpy.context.object
    beard.name = "architect_beard"
    beard.scale = (0.07, 0.05, 0.055)
    beard.data.materials.append(hair)
    dpd = beard.modifiers.new("tufts", "DISPLACE"); dpd.texture = tx2; dpd.strength = 0.008
    for o in (bun, beard):
        for c in o.users_collection:
            c.objects.unlink(o)
        coll.objects.link(o)
    # left hand resting on the table, flat
    lh = skin_body("architect_hand_L", [(-0.3, 2.5, 0.775), (-0.29, 2.56, 0.762), (-0.27, 2.61, 0.758)],
                   [(0, 1), (1, 2)], [0.024, 0.026, 0.016], skin, coll)
    return [body, head, cap, lh]


# ------------------------------------------------------------------------------------------------ lights, cameras

def build_lights(coll, M):
    # an articulated black desk lamp at the left of the worktable (storyboard 01), aimed at the notebook
    mb = A.MB("desk_lamp")
    base = Vector((TABLE.x - 0.52, TABLE.y + 0.22, TABLE.z))
    j1 = base + Vector((0.0, 0.0, 0.03))
    j2 = j1 + Vector((0.06, -0.08, 0.40))
    j3 = j2 + Vector((0.28, -0.12, 0.06))
    n = 24
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    circ = np.stack([np.cos(ang), np.sin(ang)], -1)
    mb.prism(circ * 0.09 + [base.x, base.y], base.z, base.z + 0.025, M["lamp_metal"])
    mb.tube(np.array([j1[:], j2[:]]), 0.008, M["lamp_metal"], sides=8)
    mb.tube(np.array([j2[:], j3[:]]), 0.008, M["lamp_metal"], sides=8)
    aim = (page_to_world(0.5, 0.45) - j3).normalized()
    q = Vector((0, 0, -1)).rotation_difference(aim)
    shade = [q @ Vector((r * math.cos(t), r * math.sin(t), z)) + j3 for (r, z) in ((0.03, 0.0), (0.085, -0.13)) for t in ang]
    shade = np.array([v[:] for v in shade]).reshape(2, n, 3)
    mb.loft([shade[0], shade[1]], M["lamp_metal"], smooth=True)
    pend = mb.build(coll)
    sp = bpy.data.lights.new("desk_key", "SPOT")
    sp.energy = 30.0
    sp.color = (1.0, 0.72, 0.46)
    sp.spot_size = math.radians(80)
    sp.spot_blend = 0.5
    sp.shadow_soft_size = 0.02
    so = bpy.data.objects.new("desk_key", sp)
    coll.objects.link(so)
    so.location = j3 + aim * 0.03
    so.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    bulb = A.MB("desk_bulb")
    bc = j3 + aim * 0.05
    bulb.prism(circ * 0.022 + [bc.x, bc.y], bc.z - 0.01, bc.z + 0.01, M["lamp"])
    bulb.build(coll)
    # faint warm practicals in the depth (bar), a cool fill from the window side is the plate itself
    for i, x in enumerate((2.4, 3.6, 4.8)):
        pl = bpy.data.lights.new(f"bar_{i}", "POINT")
        pl.energy = 14.0
        pl.color = (1.0, 0.7, 0.45)
        pl.shadow_soft_size = 0.05
        po = bpy.data.objects.new(f"bar_{i}", pl)
        coll.objects.link(po)
        po.location = (x, -3.6, 2.2)
    # a soft cool area light at the glass, standing in for the sky's light falling in (keeps the room readable)
    ar = bpy.data.lights.new("window_fill", "AREA")
    ar.shape = "RECTANGLE"
    ar.size, ar.size_y = 11.0, 5.0
    ar.energy = 70.0
    ar.color = (0.62, 0.72, 0.95)
    ao = bpy.data.objects.new("window_fill", ar)
    coll.objects.link(ao)
    ao.location = (0.0, GLASS_Y + 0.4, 2.8)
    ao.rotation_euler = (math.radians(90), 0, math.radians(180))
    return [pend, so, ao]


def cam(name, coll, lens, loc0, look0, loc1=None, look1=None, f0=0, f1=0, fstop=None, focus=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36.0
    cd.clip_start = 0.01
    cd.clip_end = 500.0
    ob = bpy.data.objects.new(name, cd)
    coll.objects.link(ob)

    def put(loc, look, fr):
        ob.location = loc
        ob.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        ob.keyframe_insert("location", frame=fr)
        ob.keyframe_insert("rotation_euler", frame=fr)
    put(loc0, look0, f0)
    if loc1 is not None:
        put(loc1, look1, f1)
    if fstop:
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = fstop
        if isinstance(focus, bpy.types.Object):
            cd.dof.focus_object = focus
        else:
            cd.dof.focus_distance = focus
    return ob


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--plate", required=True)
    ap.add_argument("--pages", required=True)
    ap.add_argument("--tex", required=True)
    ap.add_argument("--palms", action="store_true")
    a = ap.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import mats3
    L = mats3.library(a.tex)
    M = dict(
        floor=mats3.pbr("cafe_floor", "Concrete031", 2.0, tint=(0.32, 0.31, 0.3), rough_mul=0.45, normal=0.4, coat=0.35),
        ceiling=P("cafe_ceiling", (0.05, 0.05, 0.05), 0.9),
        concrete=L["concrete_board"], wall_dark=P("cafe_wall", (0.06, 0.055, 0.05), 0.85),
        timber=L["wood"], timber_dark=P("timber_dark", (0.09, 0.055, 0.035), 0.45, coat=0.3),
        stone=L["travertine"], marble=P("marble_table", (0.82, 0.8, 0.76), 0.18, coat=0.4),
        bronze=L["bronze"], glass=L["glass_clear"], porcelain=P("porcelain", (0.9, 0.89, 0.86), 0.15, coat=0.5),
        coffee=P("coffee", (0.03, 0.015, 0.008), 0.05), lamp=P("lamp_lens", (1, 1, 1), emission=(1.0, 0.78, 0.55), strength=40.0),
        coat=bump(P("black_shirt", (0.008, 0.008, 0.009), 0.8), 500.0, 0.18),
        cuff=bump(P("black_shirt_cuff", (0.009, 0.009, 0.01), 0.8), 500.0, 0.18),
        steel=P("steel_dark", (0.05, 0.05, 0.055), 0.4, metallic=1.0),
        mug=P("mug_glaze", (0.06, 0.06, 0.065), 0.25, coat=0.4),
        lamp_metal=P("lamp_black", (0.02, 0.02, 0.022), 0.35, metallic=0.6),
        beads=P("beads_wood", (0.09, 0.05, 0.03), 0.3, coat=0.6),
        skin=bump(P("aged_skin", (0.40, 0.27, 0.2), 0.5, ss=0.35), 900.0, 0.15),
        hair=bump(P("grey_hair", (0.55, 0.54, 0.52), 0.75, sheen=0.5), 380.0, 0.9, detail=10.0, stretch=(1.0, 1.0, 9.0)),
    )
    coll = G.collection("cafe")
    build_room(coll, M)
    plate, pitch = build_plate(coll, a.plate)
    build_table_and_chair(coll, M)
    # left page: the studies from the finished page, without the tower (an earlier sheet)
    from PIL import Image
    pf = Image.open(os.path.join(a.pages, "page_final.png")).convert("RGB")
    W, H = pf.size
    left = Image.new("RGB", (W, H))
    left.paste(pf.crop((0, 0, int(W * 0.36), H)), (int(W * 0.08), 0))
    left.paste(pf.crop((int(W * 0.36), 0, W, int(H * 0.04))).resize((int(W * 0.56), int(H * 0.04))), (int(W * 0.44), 0))
    blank = pf.crop((int(W * 0.62), int(H * 0.86), int(W * 0.98), int(H * 0.995))).resize((int(W * 0.5), H))
    left.paste(blank, (int(W * 0.46), 0))
    left_path = os.path.join(os.path.dirname(os.path.abspath(a.out)), "page_left.jpg")
    left.save(left_path, quality=92)
    tl = os.path.join(os.path.dirname(os.path.abspath(a.out)), "page_timeline")
    os.makedirs(tl, exist_ok=True)
    import shutil
    for f in range(144):
        shutil.copyfile(os.path.join(a.pages, "page", f"page_{page_frame(f):04d}.jpg"), os.path.join(tl, f"t_{f + 1:04d}.jpg"))
    _, seq_t = build_notebook(coll, tl, left_path)
    pencil = build_pencil(coll)
    hand, sleeve, beadob = build_hand(coll, M["skin"], M["coat"], M["cuff"], M["beads"])
    for o in (hand, sleeve, beadob):
        o.parent = pencil
        o.matrix_parent_inverse = Matrix.Identity(4)
    fig = build_figure(coll, M)
    build_lights(coll, M)
    # the pencil follows pen.json during S2-S4 (page frames 0..103 mapped onto timeline frames 43..143)
    pen = json.load(open(os.path.join(a.pages, "pen.json")))
    frames = pen["pen"] if isinstance(pen, dict) else pen
    rot = Vector((0, 0, 1)).rotation_difference(PENCIL_DIR).to_euler()
    for f in range(0, 144):
        pf_ = frames[page_frame(f)]
        tip = page_to_world(pf_["x"], pf_["y"])
        if not pf_.get("down", True):
            tip = tip + Vector((0, 0, 0.012))
        if f < 43:                         # S1: small drawing movements near the top of the tower
            tip = page_to_world(0.42 + 0.03 * math.sin(f / 3.0), 0.35 + 0.02 * math.cos(f / 4.1))
        if f >= 130:                       # the end of S4: the architect lifts his hand away from the page
            u = (f - 129) / 14.0
            tip = tip + Vector((0.32, -0.26, 0.22)) * (u * u * (3 - 2 * u))
        pencil.location = tip
        pencil.rotation_euler = rot
        pencil.keyframe_insert("location", frame=f)
        pencil.keyframe_insert("rotation_euler", frame=f)
    seq_t.image_user.frame_start = 0           # timeline frame f shows t_<f+1>.jpg
    seq_t.image_user.frame_offset = 0
    seq_t.image_user.frame_duration = 144
    # cameras
    cc = G.collection("cafe_cams")
    look_city = EYE_LOCAL + Vector((0, 30 * math.cos(pitch), 30 * math.sin(pitch)))
    s1 = cam("cam_S1", cc, 28, (0.62, 1.05, 1.22), Vector((-0.25, 3.6, 1.78)), (0.56, 1.25, 1.23),
             Vector((-0.25, 3.6, 1.79)), *SHOTS["S1"], fstop=2.8, focus=1.35)
    page_c = page_to_world(0.5, 0.5)
    s2 = cam("cam_S2", cc, 40, (0.32, 2.06, 1.44), page_c, (0.30, 2.1, 1.41), page_c + Vector((0, 0.01, 0)),
             *SHOTS["S2"], fstop=2.8, focus=0.78)
    # S3: a raking macro from the side away from the hand, following the pencil tip
    s3 = cam("cam_S3", cc, 100, (0, 0, 0), (0, 1, 0), fstop=2.8, focus=0.13)
    s3.animation_data_clear()
    for f in range(SHOTS["S3"][0], SHOTS["S3"][1] + 1):
        pf_ = frames[page_frame(f)]
        tip = page_to_world(pf_["x"], pf_["y"])
        k = (f - SHOTS["S3"][0]) / (SHOTS["S3"][1] - SHOTS["S3"][0])
        loc = tip + Vector((-0.095 + 0.01 * k, -0.075, 0.042))
        s3.location = loc
        s3.rotation_euler = (tip - loc).to_track_quat("-Z", "Y").to_euler()
        s3.keyframe_insert("location", frame=f)
        s3.keyframe_insert("rotation_euler", frame=f)
    # S4: straight down over the right page, page height = 1.1 x frame height at the end (the transition's frame 0)
    over = page_to_world(0.5, 0.5)
    d_end = 35.0 * (PAGE["h"] / 1.1) / 20.25
    s4 = cam("cam_S4", cc, 35, over + Vector((0.0, 0.0, d_end + 0.06)), over + Vector((0, 0.0001, -1)),
             over + Vector((0.0, 0.0, d_end)), over + Vector((0, 0.0001, -1)), *SHOTS["S4"], fstop=5.6, focus=d_end)
    s4.rotation_mode = "XYZ"
    sc = bpy.context.scene
    for name, (f0, f1) in SHOTS.items():
        mk = sc.timeline_markers.new(name, frame=f0)
        mk.camera = bpy.data.objects["cam_" + name]
    sc.camera = s1
    sc.frame_start, sc.frame_end = 0, 143
    sc.render.fps = FPS
    sc.render.engine = "CYCLES"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast" if "AgX - Medium High Contrast" in [i.identifier for i in sc.view_settings.bl_rna.properties["look"].enum_items] else "None"
    w = bpy.data.worlds.new("cafe_world")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.01, 0.012, 0.016, 1)
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.4
    sc.world = w
    # a faint haze in the room (light from the pendant and the city reads in the air)
    vol = box("room_haze", (0.0, -0.6, 2.8), (12.6, 9.4, 5.55), P("haze_dummy", (0, 0, 0)), coll)
    hm = bpy.data.materials.new("room_haze")
    hm.use_nodes = True
    nt = hm.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vs = nt.nodes.new("ShaderNodeVolumePrincipled")
    vs.inputs["Density"].default_value = 0.012
    vs.inputs["Anisotropy"].default_value = 0.35
    nt.links.new(vs.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    vol.data.materials.clear()
    vol.data.materials.append(hm)
    vol.visible_shadow = False
    if a.palms:
        import palms as PL
        protos = PL.prototypes(coll)
        for i, (x, y, k) in enumerate([(-4.2, GLASS_Y + 3.0, 0.55), (3.9, GLASS_Y + 5.5, 0.7), (6.0, GLASS_Y + 2.5, 0.45)]):
            protos[i].location = (x, y, 0.0)
            protos[i].scale = (k, k, k)
        for p in protos[3:]:
            bpy.data.objects.remove(p, do_unlink=True)
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=False)
    print("[cafe] saved", a.out, "plate pitch", round(math.degrees(pitch), 2))


if __name__ == "__main__":
    main()
