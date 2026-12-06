"""
Material study board (bpy): the city's façade and ground materials on identical sample blocks, under the same
solstice-sunset sky and sun as the city (deliverable 13). Each block is turned 45 degrees so one face takes the low
sun and the other is in shade with sky light only, which is where glass and stone usually go wrong.

    python materials_board.py --assets ASSETS --out BUILD_DIR [--name materials]
    python render2.py BUILD/materials.blend OUT --view board_glass --no-data   (and board_solid)
The label positions (pixel x of each block in the frame) are written to BUILD/materials.json.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "master"))

import geom as G  # noqa: E402
import mats2 as M2  # noqa: E402
import towers as TW  # noqa: E402
import city  # noqa: E402
import master_scene as ms  # noqa: E402

SAMPLES = [
    ("cw_neutral", "Curtain wall, neutral"), ("cw_silver", "Curtain wall, silver"), ("cw_bronze", "Curtain wall, bronze"),
    ("cw_green", "Curtain wall, green"), ("cw_dark", "Curtain wall, dark"), ("cw_white", "Curtain wall, white frame"),
    ("cw_resi", "Residential glazing"), ("ms_lime", "Limestone, punched"), ("ms_terracotta", "Terracotta"),
    ("ms_precast", "Precast concrete"), ("ms_render", "Render"), ("ms_dark", "Dark stone"),
    ("museum_shell", "Museum shell"), ("wall", "Board-formed concrete"), ("paving", "Plaza paving"),
]
W_BLOCK, H_BLOCK, STEP = 12.0, 30.0, 34.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="materials")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    a = ap.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sky = city.build_sky(a.assets, "belfast_sunset_puresky", None, strength=0.75, sun_disc=400.0)
    coll = G.collection("board")
    M = TW.Mats(a.assets)
    PM = ms.Mats(a.assets).build()
    # the row runs across the camera; the camera looks toward the sun's azimuth + 100 deg, so the sun rakes the blocks
    sun_az = math.radians(sky["sun_azimuth"])
    look = sun_az + math.radians(100)
    fwd = Vector((math.sin(look), math.cos(look), 0.0))
    side = Vector((fwd.y, -fwd.x, 0.0))
    rows = [[x for x in SAMPLES if x[0].startswith("cw_")], [x for x in SAMPLES if not x[0].startswith("cw_")]]
    centres = []
    for r, row in enumerate(rows):
        base = side * (r * 900.0)                    # the two rows are far apart, each with its own camera
        n = len(row)
        for k, (key, label) in enumerate(row):
            if key.startswith(("cw_", "ms_")):
                mat = M.get(key)
            elif key == "museum_shell":
                mat = M2.shell("museum_shell_sample")
            else:
                mat = PM[key]
            c = base + side * ((k - (n - 1) / 2) * STEP)
            outline = G.rounded_rect(W_BLOCK, W_BLOCK, 0.3, 2)
            ob = TW.loft_fn(f"S_{key}", lambda t, z, o=outline: o, H_BLOCK, mat, coll, step=H_BLOCK)
            ob.location = (c.x, c.y, 0.0)
            ob.rotation_euler = (0.0, 0.0, -look + math.radians(45))
            centres.append((r, key, label, c))
    L = 3000.0
    gm = M2.textured(a.assets, "board_ground", "concrete_tiles_02", 3.0, tint=(0.62, 0.61, 0.59))
    G.fast_mesh("board_ground", [(-L, -L, 0), (L, -L, 0), (L, L, 0), (-L, L, 0)], [[0, 1, 2, 3]], gm, coll)
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = 2400, 800
    labels = []
    for r, cname in enumerate(("cam_board_glass", "cam_board_solid")):
        cd = bpy.data.cameras.new(cname)
        cd.lens, cd.sensor_width, cd.clip_start, cd.clip_end = 40.0, 36.0, 0.5, 90000.0
        cam = bpy.data.objects.new(cname, cd)
        sc.collection.objects.link(cam)
        n = len(rows[r])
        dist = (n * STEP + 20.0) / 2 / math.tan(math.atan(18.0 / 40.0))
        tgt = side * (r * 900.0) + Vector((0, 0, 14.0))
        eye = tgt - fwd * dist
        cam.location = eye
        cam.rotation_euler = (tgt - eye).normalized().to_track_quat("-Z", "Y").to_euler()
        bpy.context.view_layer.update()
        for rr, key, label, c in centres:
            if rr != r:
                continue
            p = world_to_camera_view(sc, cam, Vector((c.x, c.y, 0.0)))
            labels.append(dict(camera=cname, key=key, label=label, x=float(p.x), y=float(1 - p.y)))
    os.makedirs(a.out, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(a.out, a.name + ".blend"))
    json.dump(dict(sky=sky, labels=labels), open(os.path.join(a.out, a.name + ".json"), "w"), indent=1, default=str)
    print("[board] saved", len(labels), "samples")


if __name__ == "__main__":
    main()
