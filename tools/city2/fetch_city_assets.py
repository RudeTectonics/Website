"""
Fetch the Phase 2 city's third-party inputs (Poly Haven, CC0 1.0) into ASSETS (python3, standard library).
They are offline render inputs and are never committed.

    python3 fetch_city_assets.py ASSETS_DIR
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "master"))
from fetch_assets import files, get, main as fetch_master  # noqa: E402

HDRIS = {"belfast_sunset_puresky": "4k", "kloppenheim_06_puresky": "4k", "industrial_sunset_02_puresky": "4k",
         "qwantani_sunset_puresky": "4k", "industrial_sunset_puresky": "4k"}
# 1k candidates for the sky study (contact sheet of skies; the chosen sky is then fetched at 4k above)
SKY_CANDIDATES_1K = ["belfast_sunset_puresky", "citrus_orchard_puresky", "citrus_orchard_road_puresky",
                     "drackenstein_quarry_puresky", "evening_road_01_puresky", "hilly_terrain_01_puresky",
                     "industrial_sunset_puresky", "kloppenheim_06_puresky", "quarry_04_puresky", "qwantani_dusk_1_puresky",
                     "qwantani_sunset_puresky", "rocky_ridge_puresky", "rosendal_park_sunset_puresky",
                     "scythian_tombs_puresky", "syferfontein_0d_clear_puresky", "table_mountain_1_puresky",
                     "table_mountain_2_puresky", "wasteland_clouds_puresky"]
TEXTURES = ["cliff_side", "aerial_rocks_02", "dry_ground_rocks", "aerial_grass_rock", "coast_sand_01", "asphalt_02",
            "marble_01", "red_sandstone_wall", "rock_face_03" if False else "gray_rocks", "metal_plate", "sparse_grass"]
MODELS = {"rock_face_01": "2k", "rock_face_02": "2k", "namaqualand_cliff_02": "2k", "coastal_cliff_01": "1k",
          "crystalline_iceplant": "1k", "street_lamp_02": "1k", "shrub_01": "1k", "wild_rooibos_bush": "1k",
          "grass_medium_02": "1k", "island_tree_03": "1k"}


def main(A):
    fetch_master(A)  # HDRI 02, concrete/paving textures, the master-scene plants, fonts
    for h, res in HDRIS.items():
        get(files(h)["hdri"][res]["hdr"]["url"], os.path.join(A, "src", f"{h}_{res}.hdr"))
    for h in SKY_CANDIDATES_1K:
        get(files(h)["hdri"]["1k"]["hdr"]["url"], os.path.join(A, "hdri_c", f"{h}.hdr"))
    for t in TEXTURES:
        f = files(t)
        for key, maps in (("diff", ["Diffuse"]), ("nor", ["nor_gl"]), ("rough", ["Rough", "rough", "arm"]),
                          ("disp", ["Displacement"])):
            m = next((m for m in maps if m in f), None)
            if m:
                get(f[m]["2k"]["jpg"]["url"], os.path.join(A, "tex", t, key + ".jpg"))
    for p, res in MODELS.items():
        g = files(p)["gltf"][res]["gltf"]
        base = os.path.join(A, "ph", p, res)
        get(g["url"], os.path.join(base, f"{p}_{res}.gltf"))
        for rel, inc in g.get("include", {}).items():
            get(inc["url"], os.path.join(base, rel))


if __name__ == "__main__":
    main(sys.argv[1])
