"""
Fetch the third-party inputs of the master scene into an assets folder (python3, standard library only).
All are free licences: Poly Haven CC0 1.0 (HDRI, textures, plants) and SIL OFL 1.1 (fonts). They are inputs to
offline renders and are NOT committed to the repository.

    python3 fetch_assets.py ASSETS_DIR

Layout written (what master_scene.py, sketchbook_shot.py and drawing.py expect):
  ASSETS/src/industrial_sunset_02_puresky_4k.hdr      ASSETS/hdri/ -> src (link)
  ASSETS/src/industrial_sunset_02_puresky_1k.hdr      (the lab page's sky)
  ASSETS/tex/<id>/{diff,nor,rough}.jpg                 2k
  ASSETS/ph/<id>/2k/<id>_2k.gltf (+ .bin, textures/)   2k
  ASSETS/src/ArchitectsDaughter-Regular.ttf, CormorantGaramond-Italic.ttf (+ OFL texts)
"""
import json
import os
import sys
import urllib.request

UA = {"User-Agent": "parallax-asset-fetch/1.0"}
HDRI = "industrial_sunset_02_puresky"
TEXTURES = ["concrete_slab_wall", "concrete_tiles_02", "granite_tile", "wood_textured_concrete",
            "preconcrete_wall_001", "smooth_concrete_floor"]
PLANTS = ["jacaranda_tree", "island_tree_02", "shrub_02", "shrub_04", "fern_02"]
FONTS = {
    "ArchitectsDaughter-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/architectsdaughter/ArchitectsDaughter-Regular.ttf",
    "OFL_AD.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/architectsdaughter/OFL.txt",
    "CormorantGaramond-Italic.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/cormorantgaramond/CormorantGaramond-Italic%5Bwght%5D.ttf",
    "OFL_CG.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/cormorantgaramond/OFL.txt",
}


def get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(path + ".part", "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(path + ".part", path)
    print("[fetch]", os.path.relpath(path), os.path.getsize(path) // 1024, "KB")


def files(asset):
    with urllib.request.urlopen(urllib.request.Request(f"https://api.polyhaven.com/files/{asset}", headers=UA), timeout=60) as r:
        return json.load(r)


def main(A):
    f = files(HDRI)
    for res in ("4k", "1k"):
        get(f["hdri"][res]["hdr"]["url"], os.path.join(A, "src", f"{HDRI}_{res}.hdr"))
    os.makedirs(os.path.join(A, "hdri"), exist_ok=True)
    link = os.path.join(A, "hdri", f"{HDRI}_4k.hdr")
    if not os.path.exists(link):
        os.symlink(os.path.join("..", "src", f"{HDRI}_4k.hdr"), link)
    for t in TEXTURES:
        f = files(t)
        for key, maps in (("diff", ["Diffuse"]), ("nor", ["nor_gl"]), ("rough", ["Rough", "rough"])):
            m = next(m for m in maps if m in f)
            get(f[m]["2k"]["jpg"]["url"], os.path.join(A, "tex", t, key + ".jpg"))
    for p in PLANTS:
        g = files(p)["gltf"]["2k"]["gltf"]
        base = os.path.join(A, "ph", p, "2k")
        get(g["url"], os.path.join(base, f"{p}_2k.gltf"))
        for rel, inc in g.get("include", {}).items():
            get(inc["url"], os.path.join(base, rel))
    for name, url in FONTS.items():
        get(url, os.path.join(A, "src", name))


if __name__ == "__main__":
    main(sys.argv[1])
