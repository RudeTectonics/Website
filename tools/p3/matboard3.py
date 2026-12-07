"""
Close-range material studies (bpy): each Phase 3 material on a corner block, 2.4 m wide, seen from 2.6 m, under the
same sky and sun as the hero renders (EveningSky 037B, sun 1 deg). The block is turned 45 deg so one face takes the
low raking sun (which shows relief, joints and roughness) and the other is in sky light only.

    python matboard3.py --tex TEXDIR --skies SKYDIR --out BOARD.blend
Then, per sample:  render2.py BOARD.blend OUT --cam=<cam from BOARD.json> --res 720 720 --spp 48 --no-data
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
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import geom as G  # noqa: E402
import mats3  # noqa: E402
import sky3  # noqa: E402

SAMPLES = [
    ("white_shell", "Museum shell: white fair-faced concrete"), ("concrete_board", "Board-formed concrete (meridian wall)"),
    ("travertine", "Travertine cladding, honed"), ("limestone_tiles", "Limestone paving, flamed"),
    ("granite", "Dark granite coping"), ("bronze", "Bronze (fins, fascias)"),
    ("alu_brushed", "Brushed aluminium (mullions)"), ("glass_blue", "Blue-grey solar glass"),
    ("glass_silver", "Silver reflective glass"), ("wood", "Timber (benches, soffits)"),
    ("white_panel", "White plaster panels"), ("strata", "Layered travertine (concept B)"),
    ("dg", "Decomposed granite (grove floor)"), ("rock", "Rock (cliff, ambientCG Rock051)"),
]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--tex", required=True)
    ap.add_argument("--skies", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sky", default="ES037B")
    a = ap.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    M = mats3.library(a.tex)
    f, strength, warm, *rest = sky3.SKIES[a.sky]
    info = dict(sky=sky3.build(os.path.join(a.skies, f), strength, warm=warm, sun_el=rest[0] if rest else None))
    coll = G.collection("board")
    ground = A.MB("ground")
    ground.box((0, 0, -0.1), (2000, 2000, 0.2), M["limestone_tiles"])
    ground.build(coll)
    cams = {}
    for i, (key, label) in enumerate(SAMPLES):
        pa, ps = 0.0, i * 30.0
        mb = A.MB("sample_" + key)
        half = 1.2
        mb.box((0, 0, 1.4), (2 * half, 2 * half, 2.8), M[key])
        mb.box((0, 0, 0.04), (2 * half + 0.3, 2 * half + 0.3, 0.08), M["granite"])
        ob = mb.build(coll)
        G.place(ob, pa, ps, 0.0, math.radians(45))
        # camera: on the sun side, a little off the diagonal so both faces read
        e = (pa + 2.55, ps - 1.05, 1.45)
        t = (pa, ps + 0.15, 1.25)
        cams[key] = dict(label=label, cam=f"{e[0]:.2f},{e[1]:.2f},{e[2]:.2f};{t[0]:.2f},{t[1]:.2f},{t[2]:.2f};40")
    bpy.context.scene.render.engine = "CYCLES"
    info["samples"] = cams
    bpy.ops.wm.save_as_mainfile(filepath=a.out)
    json.dump(info, open(os.path.splitext(a.out)[0] + ".json", "w"), indent=1, default=str)
    print("[matboard3] saved", a.out, len(cams))


if __name__ == "__main__":
    main()
