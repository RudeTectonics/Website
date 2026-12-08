"""
Real-time adjustments of the staged garden (site/public/launch), after tools/launch/stage.py:

- the Poly Haven trees (pine saplings, small tree, jacaranda) lose their foliage when simplified to a real-time
  budget, so in the browser they are impostors: the full tree rendered in Cycles (tools/prod/impostors.py) on two
  crossed quads; the stills keep the full Poly Haven models;
- the moss gets a deeper green (it reads grey under the dusk light maps otherwise).

    python3 web_garden_patch.py SITE_PUBLIC_LAUNCH IMPOSTOR_DIR
"""
import json
import os
import struct
import sys

SWAP = ("phproto_pine_sapling_medium", "phproto_tree_small_02", "phproto_jacaranda_tree")
TARGET = "proto_island_tree_03"


def glb_height(path):
    with open(path, "rb") as f:
        f.read(12)
        ln, _ = struct.unpack("<II", f.read(8))
        js = json.loads(f.read(ln))
    lo, hi = 1e9, -1e9
    for m in js.get("meshes", []):
        for p in m["primitives"]:
            acc = js["accessors"][p["attributes"]["POSITION"]]
            if "min" in acc:
                lo, hi = min(lo, acc["min"][1]), max(hi, acc["max"][1])
    # quantized (meshopt) positions carry a node scale; fall back to node scale when present
    sc = 1.0
    for n in js.get("nodes", []):
        if "scale" in n:
            sc = n["scale"][1]
    return (hi - lo) * sc


def main():
    d, imp = sys.argv[1], sys.argv[2]
    import shutil
    sj = os.path.join(d, "scene.json")
    scene = json.load(open(sj))
    info = json.load(open(os.path.join(imp, "impostors.json")))
    n = 0
    for name in SWAP:
        key = "imp_" + name[len("phproto_"):]
        if key not in info:
            continue
        shutil.copy(os.path.join(imp, key + ".png"), os.path.join(d, "protos", key + ".png"))
        scene["protos"][key] = dict(info[key], kind="impostor", triangles=4)
        for it in scene["instances"]:
            if it["proto"] == name:
                it["proto"] = key
                n += 1
        if name in scene["protos"]:
            f = os.path.join(d, scene["protos"][name]["file"])
            if os.path.exists(f):
                os.remove(f)
            del scene["protos"][name]
    json.dump(scene, open(sj, "w"), indent=1)
    mj = os.path.join(d, "materials.json")
    mats = json.load(open(mj))
    if "garden_moss" in mats:
        mats["garden_moss"]["tint"] = [0.2, 0.34, 0.1]
    json.dump(mats, open(mj, "w"), indent=1)
    print(f"[web_garden_patch] {n} trees drawn as impostors; moss tint updated")


if __name__ == "__main__":
    main()
