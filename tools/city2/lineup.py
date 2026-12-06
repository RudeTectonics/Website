"""
Skyscraper typology lineup (bpy): every tower generator of towers.py built side by side on an open plaza under the
same solstice-sunset sky as the city, for a design-review sheet (deliverable 6). Nothing here is placed in the city;
it is a catalogue of the generators exactly as the city uses them.

    python lineup.py --assets ASSETS --out BUILD_DIR [--name lineup]

Then render:  python render2.py BUILD/lineup.blend OUT --view lineup --no-data   (and --view lineup_persp)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "master"))

import geom as G  # noqa: E402
import mats2 as M2  # noqa: E402
import towers as TW  # noqa: E402
import city  # noqa: E402

ORDER = ["pencil", "twist", "ribbon", "shard", "flare", "void", "diagrid", "braid", "aero", "cantilever", "wave",
         "stepped", "chamfer", "slab", "terrace"]
HEIGHTS = dict(twist=330, ribbon=360, shard=270, pencil=330, flare=240, void=255, diagrid=230, braid=290, aero=215,
               cantilever=185, wave=200, stepped=240, chamfer=190, slab=150, terrace=160)
SPACING = 95.0
ROW_AZ = 50.0          # the row runs toward azimuth 50 deg; the camera looks toward azimuth 140 (sun behind-left)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="lineup")
    ap.add_argument("--hdri", default="belfast_sunset_puresky")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    info = dict(sky=city.build_sky(a.assets, a.hdri, None, strength=0.75, sun_disc=400.0))
    coll = G.collection("lineup")
    M = TW.Mats(a.assets)
    u = np.array([math.sin(math.radians(ROW_AZ)), math.cos(math.radians(ROW_AZ))])
    n = len(ORDER)
    placed = []
    for k, typ in enumerate(ORDER):
        off = ((n - 1) / 2 - k) * SPACING          # first in ORDER at the left of the frame
        x, y = u * off
        obs = [o for o in TW.TYPES[typ](M, coll, f"L_{typ}", H=float(HEIGHTS[typ])) if o is not None]
        e = G.parent_all(f"L_{typ}_grp", obs, coll)
        e.location = (float(x), float(y), 0.0)
        e.rotation_euler = (0.0, 0.0, -math.radians(ROW_AZ))
        placed.append(dict(type=typ, height=HEIGHTS[typ], sculptural=typ in TW.SCULPTURAL, offset=float(off)))
    # an open paved ground
    L = 4000.0
    V = [(-L, -L, 0.0), (L, -L, 0.0), (L, L, 0.0), (-L, L, 0.0)]
    gm = M2.textured(a.assets, "lineup_pavers", "concrete_tiles_02", 3.0, tint=(0.8, 0.79, 0.76))
    G.fast_mesh("lineup_ground", V, [[0, 1, 2, 3]], gm, coll)
    # cameras: an orthographic elevation and a low perspective
    v = np.array([math.sin(math.radians(ROW_AZ + 90)), math.cos(math.radians(ROW_AZ + 90))])
    for name, dist, z, tz, lens, ortho in (("cam_lineup", 3000.0, 175.0, 175.0, 50.0, 1520.0),
                                           ("cam_lineup_persp", 1150.0, 2.0, 150.0, 32.0, None)):
        cd = bpy.data.cameras.new(name)
        cd.lens, cd.sensor_width, cd.clip_start, cd.clip_end = lens, 36.0, 0.5, 90000.0
        if ortho:
            cd.type = "ORTHO"
            cd.ortho_scale = ortho
        ob = bpy.data.objects.new(name, cd)
        bpy.context.scene.collection.objects.link(ob)
        e = Vector((float(-v[0] * dist), float(-v[1] * dist), z))
        t = Vector((0.0, 0.0, tz))
        ob.location = e
        ob.rotation_euler = (t - e).normalized().to_track_quat("-Z", "Y").to_euler()
    info["lineup"] = placed
    os.makedirs(a.out, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(a.out, a.name + ".blend"))
    json.dump(info, open(os.path.join(a.out, a.name + ".json"), "w"), indent=1, default=str)
    print("[lineup] saved", len(placed), "towers")


if __name__ == "__main__":
    main()
