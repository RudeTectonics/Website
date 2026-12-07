"""
The six signature towers on their own (bpy): a lineup for comparing silhouettes, and a clear view of each, under the
same sky and sun as the city. In the city the towers stand among the Phase 2 supporting buildings, which hide their
bases and crowns from most points; this scene shows the designs themselves. Garden planting uses the same CC0 plant
prototypes as the city (linked from the Phase 2 scene).

    python lineup3.py --base c6.blend --tex TEXDIR --skies SKYDIR --out LINEUP.blend
Cameras (plan coordinates) are written to LINEUP.json.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "city2"))
import arch as A  # noqa: E402
import geom as G  # noqa: E402
import mats3  # noqa: E402
import sky3  # noqa: E402
import towers3  # noqa: E402

ORDER = ["ribbon", "spire", "crystal", "interwoven", "garden", "cantilever"]
HEIGHT = dict(ribbon=340, spire=400, crystal=262, interwoven=380, garden=212, cantilever=246)
SPACING = 170.0


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    for k in ("base", "tex", "skies", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--sky", default="ES037B")
    a = ap.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(a.base, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n in ("proto_shrub_02", "proto_island_tree_03")]
    M = mats3.library(a.tex)
    f, strength, warm, *rest = sky3.SKIES[a.sky]
    info = dict(sky=sky3.build(os.path.join(a.skies, f), strength, warm=warm, sun_el=rest[0] if rest else None))
    coll = G.collection("lineup")
    n = len(ORDER)
    pos = {k: (0.0, (i - (n - 1) / 2) * SPACING) for i, k in enumerate(ORDER)}
    towers3.SITES = {k: (0, i) for i, k in enumerate(ORDER)}
    towers3.block = lambda row, col: (pos[ORDER[col]][0], pos[ORDER[col]][1], 100.0, 100.0)
    info["towers"] = towers3.build(M)
    g = A.MB("ground")
    g.box((0, 0, -0.1), (6000, 6000, 0.2), M["dg"])
    for k, (pa, ps) in pos.items():
        w = G.P2W(pa, ps, 0.0)
        g.box((float(w[0]), float(w[1]), 0.02), (120, 120, 0.12), M["limestone_tiles"])
    g.build(coll)
    cams = {"lineup": f"1350,0,140;0,0,165;42"}
    for k, (pa, ps) in pos.items():
        H = HEIGHT[k]
        cams["L_" + k] = f"{pa + 1.45 * H:.1f},{ps + 0.38 * H:.1f},{0.3 * H:.1f};{pa:.1f},{ps:.1f},{0.47 * H:.1f};35"
    info["cams"] = cams
    bpy.context.scene.render.engine = "CYCLES"
    bpy.ops.wm.save_as_mainfile(filepath=a.out)
    json.dump(info, open(os.path.splitext(a.out)[0] + ".json", "w"), indent=1, default=str)
    print("[lineup3] saved", a.out)


if __name__ == "__main__":
    main()
