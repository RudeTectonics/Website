"""
Copy the launch scene's generated files into the site (site/public/launch/), smallest form first.

    python3 stage.py BAKE_OUT PANO_OUT [SITE_PUBLIC_LAUNCH]

BAKE_OUT is bake.py's output (launch.glb, scene.json, materials.json, lm/, tex/, protos/); PANO_OUT is pano.py's
(far.json, far_2048.jpg, far_4096.jpg, far_depth.bin). Light maps larger than 300 kB as PNG are stored as JPEG
(quality 92; they are smooth) and scene.json is rewritten to point at them. Prints the size of everything staged.
"""
from __future__ import annotations

import json
import os
import shutil
import sys

from PIL import Image


def main():
    bake, pano = sys.argv[1], sys.argv[2]
    dst = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(__file__), "..", "..", "site", "public", "launch")
    dst = os.path.abspath(dst)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(os.path.join(dst, "lm"))
    os.makedirs(os.path.join(dst, "far"))
    scene = json.load(open(os.path.join(bake, "scene.json")))
    for name, rec in scene["objects"].items():
        lm = rec.get("lm")
        if not lm:
            continue
        if rec.get("role") == "glass_frosted":      # drawn procedurally by the page (see site/src/world.ts)
            rec.pop("lm")
            continue
        src = os.path.join(bake, lm)
        if not os.path.exists(src):
            rec.pop("lm")
            print("no light map for", name)
            continue
        if os.path.getsize(src) > 300 * 1024:
            out = os.path.splitext(lm)[0] + ".jpg"
            Image.open(src).convert("RGB").save(os.path.join(dst, out), quality=92, optimize=True)
            rec["lm"] = out
        else:
            shutil.copy(src, os.path.join(dst, lm))
    json.dump(scene, open(os.path.join(dst, "scene.json"), "w"), indent=1)
    for f in ("launch.glb", "materials.json"):
        shutil.copy(os.path.join(bake, f), dst)
    for d in ("tex", "protos"):
        shutil.copytree(os.path.join(bake, d), os.path.join(dst, d))
    for f in ("far.json", "far_2048.jpg", "far_4096.jpg", "far_depth.bin"):
        shutil.copy(os.path.join(pano, f), os.path.join(dst, "far", f))
    total = 0
    for root, _, files in os.walk(dst):
        sub = sum(os.path.getsize(os.path.join(root, f)) for f in files)
        total += sub
        print(f"{os.path.relpath(root, dst):8s} {len(files):3d} files {sub / 1e6:6.2f} MB")
    print(f"total {total / 1e6:.2f} MB -> {dst}")


if __name__ == "__main__":
    main()
