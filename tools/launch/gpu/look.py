"""
Final look pass on a render bundle, run where the bundle is (on the GPU pod):

    python look.py IN.blend OUT.blend --sky SKY.exr [--sun-el -1.0]

- replaces the sky with a photographed cloudy evening sky (ambientCG EveningSky, CC0) through tools/p3/sky3.py,
  removing the previous sun lamp; a negative --sun-el re-aims the photograph's sun just below the horizon (blue hour);
- repairs the placeholder canvases: the painted face is the polygon facing out of the wall (an earlier furnish.py
  put the painting on the wrong face).
"""
from __future__ import annotations

import argparse
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "p3"))
import sky3  # noqa: E402


def fix_canvases():
    """Paint both large vertical faces of each canvas box (the back one is against the wall); frame the rest."""
    n = 0
    for ob in bpy.data.objects:
        if not ob.name.startswith("placeholder_canvas_") or ob.type != "MESH":
            continue
        polys = ob.data.polygons
        big = max(p.area for p in polys if abs(p.normal.z) < 0.5)
        for p in polys:
            p.material_index = 0 if abs(p.normal.z) < 0.5 and p.area > 0.9 * big else 1
        n += 1
    print("[look] canvases repaired:", n)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("blend")
    ap.add_argument("out")
    ap.add_argument("--sky", required=True)
    ap.add_argument("--sun-el", type=float, default=None)
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    for ob in [o for o in bpy.data.objects if o.type == "LIGHT" and o.data.type == "SUN"]:
        print("[look] removing sun lamp", ob.name)
        bpy.data.objects.remove(ob)
    sky3.build(a.sky, sun_el=a.sun_el, name="world_look")
    fix_canvases()
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=False)
    print("[look] saved", a.out)


if __name__ == "__main__":
    main()
