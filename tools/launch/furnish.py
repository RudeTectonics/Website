"""
Furnish the precinct's gallery for rendering: CC0 sculptures from Poly Haven on travertine plinths, and framed
placeholder canvases on the free-standing walls.

    python furnish.py IN.blend OUT.blend --cache DIR

The canvases are abstract colour fields generated here (seeded, so reproducible). They are placeholders for the
owner's artwork, are named `placeholder_canvas_NN`, and must be labelled as placeholders wherever they are shown.
The sculptures are third-party CC0 assets (see documentation/launch/ASSET_REGISTER.md), not the owner's work.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.request

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p3"))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import geom as G  # noqa: E402

FZ = 0.6 + 0.3          # gallery floor (plinth top + floor build-up), as in pavilion.py
# (asset id, plan a, plan s, target height m, plinth height m, turn deg)
SCULPTURES = [
    ("marble_bust_01", 309.5, -242.6, 0.75, 1.05, 200),
    ("horse_head", 325.5, -233.0, 0.9, 1.0, 140),
    ("ceramic_vase_03", 296.5, -232.0, 0.55, 0.95, 0),
    ("concrete_cat_statue", 297.0, -243.6, 0.7, 0.5, 60),
]
# canvases: (wall face: plan a centre, s of the face, facing +s or -s or +a/-a, width, height)
CANVASES = [
    (303.5, -238.2, "+s", 2.6, 1.9), (315.5, -238.2, "+s", 3.2, 2.2),
    (303.5, -238.6, "-s", 2.2, 2.8), (315.5, -238.6, "-s", 2.8, 2.0),
    (322.0, -239.0, "-a", 2.4, 1.8), (322.4, -239.0, "+a", 3.0, 2.0),
]
PALETTES = [((0.55, 0.20, 0.12), (0.82, 0.55, 0.28), (0.18, 0.10, 0.08)),
            ((0.16, 0.22, 0.30), (0.62, 0.66, 0.68), (0.08, 0.09, 0.12)),
            ((0.70, 0.62, 0.48), (0.30, 0.26, 0.20), (0.90, 0.86, 0.78)),
            ((0.12, 0.16, 0.12), (0.46, 0.50, 0.36), (0.80, 0.74, 0.56)),
            ((0.42, 0.10, 0.10), (0.15, 0.04, 0.05), (0.72, 0.30, 0.18)),
            ((0.86, 0.84, 0.80), (0.20, 0.20, 0.22), (0.55, 0.52, 0.48))]


def fetch(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "launch-furnish/1.0"})
        with urllib.request.urlopen(req) as r, open(path, "wb") as f:
            f.write(r.read())
    return path


def polyhaven_gltf(asset, cache, res="1k"):
    """Download a Poly Haven model's glTF (and its bin and textures) into cache/asset/; return the .gltf path."""
    meta = json.loads(urllib.request.urlopen(urllib.request.Request(
        f"https://api.polyhaven.com/files/{asset}", headers={"User-Agent": "launch-furnish/1.0"})).read())
    g = meta["gltf"][res]["gltf"]
    root = os.path.join(cache, asset)
    main = fetch(g["url"], os.path.join(root, os.path.basename(g["url"])))
    for rel, inc in g.get("include", {}).items():
        fetch(inc["url"], os.path.join(root, rel))
    return main


def canvas_image(k, w, h, px=512):
    rng = np.random.default_rng(1000 + k)
    pal = PALETTES[k % len(PALETTES)]
    H, W = int(px * h / max(w, h)), int(px * w / max(w, h))
    y, x = np.mgrid[0:H, 0:W] / np.array([H, W])[:, None, None]
    img = np.zeros((H, W, 3)) + pal[2]
    # two or three soft-edged fields, like a colour-field painting
    for j in range(rng.integers(2, 4)):
        y0, y1 = sorted(rng.uniform(0.06, 0.94, 2))
        if y1 - y0 < 0.18:
            y1 = min(0.94, y0 + 0.3)
        m = np.clip(np.minimum((y - y0) / 0.03, (y1 - y) / 0.03), 0, 1) * np.clip(np.minimum((x - 0.07) / 0.03, (0.93 - x) / 0.03), 0, 1)
        img = img * (1 - m[..., None]) + np.array(pal[j % 2]) * m[..., None]
    img *= 1 + 0.06 * rng.standard_normal((H, W, 1)) * 0.5       # brush texture
    return np.clip(img, 0, 1)


def make_canvas(k, a, s, face, w, h, coll, frame_mat):
    pixels = canvas_image(k, w, h)
    im = bpy.data.images.new(f"placeholder_canvas_{k:02d}", pixels.shape[1], pixels.shape[0])
    rgba = np.concatenate([pixels[::-1], np.ones(pixels.shape[:2] + (1,))], axis=2)
    im.pixels.foreach_set(rgba.astype(np.float32).ravel())
    im.pack()
    m = bpy.data.materials.new(f"placeholder_canvas_{k:02d}")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = im
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.75
    # geometry: a thin box in plan coordinates, 4 cm proud of the wall, centred 1.65 m above the floor
    d = 0.04
    sign = 1 if face[0] == "+" else -1
    zc = FZ + 1.65
    if face[1] == "s":
        a0, a1, s0, s1 = a - w / 2, a + w / 2, s, s + sign * d
    else:
        a0, a1, s0, s1 = a, a + sign * d, s - w / 2, s + w / 2
    a0, a1, s0, s1 = min(a0, a1), max(a0, a1), min(s0, s1), max(s0, s1)
    corners = [(a0, s0), (a1, s0), (a1, s1), (a0, s1)]
    verts = [G.P2W(pa, ps, z) for z in (zc - h / 2, zc + h / 2) for pa, ps in corners]
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    me = bpy.data.meshes.new(f"placeholder_canvas_{k:02d}")
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.materials.append(m)
    me.materials.append(frame_mat)
    # UVs: the face toward the room shows the painting; the rest is frame
    uv = me.uv_layers.new()
    front = {"+s": 4, "-s": 2, "+a": 3, "-a": 5}[face]   # outward face index for each facing (see `faces`)
    for p in me.polygons:
        p.material_index = 0 if p.index == front else 1
        for li, vi in zip(p.loop_indices, p.vertices):
            v = verts[vi]
            pa, ps = G.W2P(v[0], v[1])[:2]
            pz = v[2]
            u = (pa - a0) / max(a1 - a0, 1e-6) if face[1] == "s" else (ps - s0) / max(s1 - s0, 1e-6)
            if face in ("-s", "+a"):
                u = 1 - u
            uv.data[li].uv = (u, (pz - (zc - h / 2)) / h)
    ob = bpy.data.objects.new(f"placeholder_canvas_{k:02d}", me)
    coll.objects.link(ob)
    return ob


def place_model(asset, a, s, height, plinth, turn, cache, coll, stone):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=polyhaven_gltf(asset, cache))
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    sc = height / max(hi.z - lo.z, 1e-6)
    root = bpy.data.objects.new(f"sculpture_{asset}", None)
    coll.objects.link(root)
    for o in new:
        for c in o.users_collection:
            c.objects.unlink(o)
        coll.objects.link(o)
        if o.parent is None:
            o.parent = root
            o.location -= Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    root.scale = (sc, sc, sc)
    p = G.P2W(a, s, FZ + plinth)
    root.location = p
    ax = Vector(G.P2W(1, 0, 0)) - Vector(G.P2W(0, 0, 0))
    root.rotation_euler = (0, 0, math.atan2(ax.y, ax.x) + math.radians(turn))
    # plinth
    r = 0.42 if asset != "concrete_cat_statue" else 0.5
    corners = [(a - r, s - r), (a + r, s - r), (a + r, s + r), (a - r, s + r)]
    verts = [G.P2W(pa, ps, z) for z in (FZ, FZ + plinth) for pa, ps in corners]
    me = bpy.data.meshes.new(f"plinth_{asset}")
    me.from_pydata([tuple(v) for v in verts], [], [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)])
    me.materials.append(stone)
    pl = bpy.data.objects.new(f"plinth_{asset}", me)
    coll.objects.link(pl)
    print(f"[furnish] {asset}: {len(meshes)} meshes, scale {sc:.3f}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("blend")
    ap.add_argument("out")
    ap.add_argument("--cache", required=True)
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    coll = bpy.data.collections.new("gallery_hang")
    bpy.context.scene.collection.children.link(coll)
    stone = bpy.data.materials.get("travertine_clad.001") or bpy.data.materials.get("travertine_clad") or bpy.data.materials.new("plinth")
    frame = bpy.data.materials.new("canvas_frame")
    frame.use_nodes = True
    frame.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.04, 0.035, 1)
    frame.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.5
    for k, c in enumerate(CANVASES):
        make_canvas(k, *c, coll, frame)
    for spec in SCULPTURES:
        place_model(*spec, a.cache, coll, stone)
    bpy.ops.wm.save_as_mainfile(filepath=a.out)
    print("[furnish] saved", a.out)


if __name__ == "__main__":
    main()
