"""
Export the hero vicinity of a city .blend to a GLB for the real-time (three.js) comparison (bpy).

    python export_web.py BLEND TERRAIN_DIR OUT_DIR [--view hero]

Writes OUT_DIR/city2_hero.glb and OUT_DIR/city2_hero.json (camera in three.js coordinates, sun, world rotation).

What is exported, and what is deliberately not (so the comparison is honest about the gap):
- plaza, museum, downtown towers and supporting buildings, hillside houses, cliff houses, as authored;
- the terrain, resampled from the 4.5 m height grid to an 18 m grid over the area the hero camera sees;
- materials: the Cycles node materials (procedural window grids, lit interiors, box-projected textures, the cover
  map) cannot be read by a glTF viewer. Each is reduced to a plain PBR value (base colour, metalness, roughness,
  transmission) chosen from its role. No textures are baked yet: that is the work a production real-time version
  needs, and the comparison shows what is lost without it;
- not exported: the ~1 M instanced plants and trees, people and cars (instancing them in three.js is possible but is
  a separate task), the ocean (three.js draws its own water plane), the sun disc and haze (both are post effects).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geom as G  # noqa: E402

KEEP = ("plaza", "museum", "downtown", "residences")

# role -> (base colour, metallic, roughness, transmission)
ROLES = [
    (("cw_", "curtain"), ((0.30, 0.33, 0.36), 0.85, 0.07, 0.0)),
    (("glass", "atrium_glass", "portal_glass", "cw_house"), ((0.85, 0.88, 0.9), 0.0, 0.03, 0.85)),
    (("ms_lime", "ms_sand", "ms_render", "render"), ((0.62, 0.58, 0.52), 0.0, 0.8, 0.0)),
    (("ms_terracotta",), ((0.55, 0.36, 0.26), 0.0, 0.8, 0.0)),
    (("ms_precast", "precast", "concrete", "wall", "core"), ((0.55, 0.53, 0.5), 0.0, 0.75, 0.0)),
    (("ms_dark", "basalt", "slab"), ((0.12, 0.12, 0.12), 0.0, 0.6, 0.0)),
    (("shell", "white", "fin", "rib"), ((0.86, 0.86, 0.84), 0.0, 0.35, 0.0)),
    (("metal", "alu", "mullion", "bronze"), ((0.6, 0.58, 0.55), 1.0, 0.3, 0.0)),
    (("paving", "pavers", "terrace", "deck"), ((0.42, 0.36, 0.31), 0.0, 0.7, 0.0)),
    (("water", "pool"), ((0.02, 0.035, 0.04), 0.0, 0.04, 0.0)),
    (("asphalt", "road"), ((0.08, 0.08, 0.08), 0.0, 0.9, 0.0)),
    (("planting", "green", "soil"), ((0.1, 0.13, 0.06), 0.0, 0.95, 0.0)),
    (("timber",), ((0.36, 0.24, 0.15), 0.0, 0.7, 0.0)),
    (("placeholder",), ((0.5, 0.5, 0.49), 0.0, 0.8, 0.0)),
    (("light", "emit", "lamp", "strip"), ((1.0, 0.85, 0.6), 0.0, 0.5, 0.0)),
]


def simple_material(m):
    name = m.name.lower()
    spec = ((0.5, 0.5, 0.5), 0.0, 0.7, 0.0)
    for keys, sp in ROLES:
        if any(k in name for k in keys):
            spec = sp
            break
    else:
        if m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED" and not n.inputs["Base Color"].is_linked:
                    c = n.inputs["Base Color"].default_value
                    spec = ((c[0], c[1], c[2]), float(n.inputs["Metallic"].default_value) if not n.inputs["Metallic"].is_linked else 0.0,
                            float(n.inputs["Roughness"].default_value) if not n.inputs["Roughness"].is_linked else 0.6, 0.0)
                    break
    nm = bpy.data.materials.new("web_" + m.name)
    nm.use_nodes = True
    b = nm.node_tree.nodes.get("Principled BSDF")
    col, met, rough, trans = spec
    b.inputs["Base Color"].default_value = (*col, 1.0)
    b.inputs["Metallic"].default_value = met
    b.inputs["Roughness"].default_value = rough
    b.inputs["Transmission Weight"].default_value = trans
    if any(k in name for k in ("light", "emit", "lamp", "strip")):
        b.inputs["Emission Color"].default_value = (1.0, 0.85, 0.6, 1.0)
        b.inputs["Emission Strength"].default_value = 3.0
    return nm


def terrain_mesh(tdir, coll, a0=-900.0, a1=4200.0, s0=-1700.0, s1=2600.0, step=18.0):
    meta = json.load(open(os.path.join(tdir, "terrain_meta.json")))
    g = meta["grid"]
    H = np.load(os.path.join(tdir, "height.npy"))
    aa = np.arange(a0, a1 + 1, step)
    ss = np.arange(s0, s1 + 1, step)
    AA, SS = np.meshgrid(aa, ss, indexing="ij")
    r = np.clip(((AA - g["a0"]) / g["res"]).round().astype(int), 0, H.shape[0] - 1)
    c = np.clip(((SS - g["s0"]) / g["res"]).round().astype(int), 0, H.shape[1] - 1)
    Z = H[r, c]
    Z = np.where(np.abs(Z) < 0.05, -0.5, Z)                    # the plain sits under the city ground, as in Cycles
    V = G.P2W(AA.ravel(), SS.ravel(), Z.ravel())
    na, ns = len(aa), len(ss)
    idx = np.arange(na * ns).reshape(na, ns)
    q = np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)
    m = bpy.data.materials.new("web_terrain")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.24, 0.22, 0.17, 1)
    b.inputs["Roughness"].default_value = 0.95
    ob = G.fast_mesh("terrain_web", V, q, m, coll)
    me = ob.data
    nrm = np.empty(len(me.polygons) * 3, np.float32)
    me.polygons.foreach_get("normal", nrm)
    if nrm.reshape(-1, 3)[:, 2].mean() < 0:
        me.flip_normals()
    return ob


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("blend")
    ap.add_argument("terrain")
    ap.add_argument("out")
    ap.add_argument("--view", default="hero")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    sc = bpy.context.scene
    cam = sc.objects["cam_" + a.view]
    sun = sc.objects.get("sun")
    from mathutils import Vector
    sun_dir = (sun.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized() if sun else Vector((0, 0, 1))
    sun_energy = float(sun.data.energy) if sun else 1.0
    sun_color = list(sun.data.color) if sun else [1.0, 1.0, 1.0]
    keep = set()
    for cn in KEEP:
        c = bpy.data.collections.get(cn)
        if c:
            keep |= {o.name for o in c.all_objects}
    for ob in list(sc.objects):
        if ob.name in keep or ob == cam:
            continue
        bpy.data.objects.remove(ob, do_unlink=True)
    web = G.collection("web")
    terrain_mesh(a.terrain, web)
    cache = {}
    tris = 0
    for ob in sc.objects:
        if ob.type != "MESH":
            continue
        for slot in ob.material_slots:
            if slot.material is None:
                continue
            if slot.material.name.startswith("web_"):
                continue
            if slot.material.name not in cache:
                cache[slot.material.name] = simple_material(slot.material)
            slot.material = cache[slot.material.name]
        tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
    os.makedirs(a.out, exist_ok=True)
    glb = os.path.join(a.out, "city2_hero.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", export_cameras=False, export_lights=False,
                              export_apply=True, export_yup=True, export_extras=False)
    # camera and sun in three.js coordinates (x, z, -y)
    b2t = lambda p: [float(p[0]), float(p[2]), float(-p[1])]
    fwd = cam.matrix_world.to_3x3() @ Vector((0, 0, -1))
    up = cam.matrix_world.to_3x3() @ Vector((0, 1, 0))
    cd = cam.data
    hfov = 2 * math.atan(cd.sensor_width / 2 / cd.lens)
    rot = 0.0
    w = sc.world
    if w and w.use_nodes:
        for n in w.node_tree.nodes:
            if n.type == "MAPPING":
                rot = float(n.inputs["Rotation"].default_value[2])
    info = dict(view=a.view, position=b2t(cam.location), forward=b2t(fwd), up=b2t(up), hfov_deg=math.degrees(hfov),
                shift_y=cd.shift_y, sun_dir=b2t(sun_dir), sun_energy=sun_energy,
                sun_color=sun_color, world_rotation_z=rot, triangles=int(tris),
                note="Generated by tools/city2/export_web.py. three.js coordinates (x east, y up, z south).")
    json.dump(info, open(os.path.join(a.out, "city2_hero.json"), "w"), indent=1)
    print("[export] triangles", tris, "materials", len(cache), "->", glb, os.path.getsize(glb) // 1024, "KB")


if __name__ == "__main__":
    main()
