"""
Quick look-development render of any scene (CPU or GPU), with an optional ambientCG sky from tools/p3/sky3.py.

    python qrender.py BLEND OUT.png --cam "a,s,z;a,s,z;lens" [--res 960 540] [--spp 32] [--sky SKY.exr] [--sun-el E]
                      [--device CPU|OPTIX] [--clay] [--exposure 0]
"""
from __future__ import annotations

import argparse
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "p3"))
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
sys.path.insert(0, os.path.join(HERE, "..", "master"))
import geom as G  # noqa: E402


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("blend"); ap.add_argument("out")
    ap.add_argument("--cam", required=True)
    ap.add_argument("--res", nargs=2, type=int, default=[960, 540])
    ap.add_argument("--spp", type=int, default=32)
    ap.add_argument("--sky", default="")
    ap.add_argument("--sun-el", type=float, default=None)
    ap.add_argument("--device", default="CPU")
    ap.add_argument("--clay", action="store_true")
    ap.add_argument("--exposure", type=float, default=0.0)
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    sc = bpy.context.scene
    if a.sky:
        import sky3
        for ob in [o for o in bpy.data.objects if o.type == "LIGHT" and o.data.type == "SUN"]:
            bpy.data.objects.remove(ob)
        sky3.build(a.sky, sun_el=a.sun_el, name="world_q")
    e, t, lens = a.cam.split(";")
    e = [float(x) for x in e.split(",")]; t = [float(x) for x in t.split(",")]
    cd = bpy.data.cameras.new("qcam"); cd.lens = float(lens); cd.sensor_width = 36.0; cd.clip_end = 30000; cd.clip_start = 0.1
    cam = bpy.data.objects.new("qcam", cd); sc.collection.objects.link(cam)
    pe, pt = Vector(G.P2W(*e)), Vector(G.P2W(*t))
    cam.location = pe
    cam.rotation_euler = (pt - pe).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    from cycles_device import use_device
    sc.render.engine = "CYCLES"; use_device(a.device)
    sc.cycles.samples = a.spp; sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = True
    sc.render.resolution_x, sc.render.resolution_y = a.res
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = a.exposure
    sc.render.image_settings.file_format = "PNG"
    if a.clay:
        m = bpy.data.materials.new("clay"); m.use_nodes = True
        sc.view_layers[0].material_override = m
    sc.render.filepath = a.out
    bpy.ops.render.render(write_still=True)
    print("[qrender] wrote", a.out)


if __name__ == "__main__":
    main()
