"""
Tree impostors for the real-time garden: each Poly Haven tree rendered in Cycles, side on, orthographic, under the
scene's own dusk sky, to an RGBA image. The browser draws it on two crossed vertical quads (alpha-tested), which keeps
the full tree's silhouette at a few triangles per tree (simplified tree meshes break up).

    python impostors.py SCENE.blend OUT_DIR [--res 768] [--spp 48]

Writes OUT_DIR/imp_<asset>.png and impostors.json ({name: {file, width, height}}; metres at scale 1).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
from mathutils import Vector

ASSETS = ("pine_sapling_medium", "tree_small_02", "jacaranda_tree")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("blend"); ap.add_argument("out")
    ap.add_argument("--res", type=int, default=768)
    ap.add_argument("--spp", type=int, default=48)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    sc = bpy.context.scene
    world = sc.world
    # an empty scene with the same world: only the tree is rendered
    ns = bpy.data.scenes.new("impostor")
    ns.world = world
    ns.render.engine = "CYCLES"
    ns.cycles.samples = a.spp
    ns.cycles.use_denoising = True
    ns.render.film_transparent = True
    ns.view_settings.view_transform = "AgX"
    ns.render.image_settings.file_format = "PNG"
    ns.render.image_settings.color_mode = "RGBA"
    ns.render.resolution_percentage = 100
    # a soft warm key from the sunset side and a cool fill: the trees read as lit at dusk, not flat
    for nm, en, col, rot in (("key", 2.2, (1.0, 0.72, 0.5), (math.radians(70), 0, math.radians(-60))),
                             ("fill", 0.6, (0.6, 0.72, 1.0), (math.radians(55), 0, math.radians(120)))):
        ld = bpy.data.lights.new(nm, "SUN")
        ld.energy = en
        ld.color = col
        lo = bpy.data.objects.new(nm, ld)
        lo.rotation_euler = rot
        ns.collection.objects.link(lo)
    info = {}
    for asset in ASSETS:
        src = bpy.data.objects.get("phproto_" + asset) or next(
            (o for o in bpy.data.objects if o.type == "MESH" and o.data.name == "phproto_" + asset), None)
        if src is None:
            print("[impostors] missing", asset)
            continue
        ob = bpy.data.objects.new("imp_" + asset, src.data)
        ns.collection.objects.link(ob)
        vs = [Vector(v.co) for v in src.data.vertices]
        lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
        hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
        w = max(hi.x - lo.x, hi.y - lo.y) * 1.04
        h = (hi.z - lo.z) * 1.02
        cd = bpy.data.cameras.new("imp_cam")
        cd.type = "ORTHO"
        cd.ortho_scale = max(w, h)
        cam = bpy.data.objects.new("imp_cam", cd)
        ns.collection.objects.link(cam)
        cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
        cam.location = (cx, cy - 200.0, lo.z + h / 2)
        cam.rotation_euler = (math.radians(90), 0, 0)
        cd.clip_end = 500.0
        ns.camera = cam
        ar = w / h
        ns.render.resolution_y = a.res
        ns.render.resolution_x = max(64, int(round(a.res * ar / 8)) * 8)
        if ar > 1:
            ns.render.resolution_x = a.res
            ns.render.resolution_y = max(64, int(round(a.res / ar / 8)) * 8)
        f = os.path.join(a.out, f"imp_{asset}.png")
        ns.render.filepath = f
        bpy.ops.render.render(write_still=True, scene=ns.name)
        info["imp_" + asset] = dict(file=f"protos/imp_{asset}.png", width=round(w, 3), height=round(h, 3),
                                    base=round(lo.z, 3))
        bpy.data.objects.remove(ob)
        bpy.data.objects.remove(cam)
        print("[impostors]", asset, f"{w:.2f} x {h:.2f} m")
    json.dump(info, open(os.path.join(a.out, "impostors.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
