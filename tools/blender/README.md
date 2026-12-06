# PARALLAX — offline asset pipeline (Phase 1.2)

The architecture and landscape of the city are built **offline** by the Python scripts in this folder, using
Blender's `bpy` module, and exported as compressed glTF to `app/public/models/`. The site loads those files and
gives them its own materials, so the scripts deliver geometry, material roles and baked ambient occlusion.

## Requirements

- Python 3.11+ with the `bpy` wheel (Blender as a Python module, 4.x or 5.x). A local install of Blender
  works too: `blender -b -P script.py -- args`.
- `@gltf-transform/cli` (MIT), used for welding and meshopt compression. Point `GLTF_TRANSFORM` at its binary,
  or let `pxkit` fall back to `npx @gltf-transform/cli@4`.
- Network access to polyhaven.com / ambientcg.com only for `tools/assets/` (downloads, all CC0).

## Scripts

| Script | Output | Notes |
|---|---|---|
| `meridian_court.py` | `models/site/meridian_court.glb` | The arrival: passage, spring, court, wings, stair, cascades, gnomon. Set `PX_PREVIEW=<dir>` for three Cycles previews |
| `javits.py` | `models/javits/javits.glb` | Approximate reconstruction (see `ARCHITECTURAL_MODELING_STANDARD.md` §6) |
| `towers.py [--only T05] [--preview DIR]` | `models/downtown/T*_near.glb`, `T*_far.glb`, `manifest.json` | Twelve downtown towers |
| `residences.py [H1,H2] [--render] [--samples N] [--noexport]` | `models/residential/H*.glb`, `H*_far.glb`, `manifest.json` | Six hillside houses on a 30° slope, with `terrainCuts` the terrain honours |
| `vegetation.py [ids] [--skip-impostor] [--no-export]` | `models/vegetation/*`, `manifest.json` | Converts Poly Haven CC0 plants: LOD0/LOD1, 8-view impostor atlas, `_wind` weights |
| `../assets/fetch_textures.py [--only role,role]` | `textures/<role>/{color,normal,orm}.jpg`, `manifest.json` | Downloads and packs the CC0 PBR sets |
| `../assets/fetch_polyhaven.py ids…` | local cache | Poly Haven downloader used by `vegetation.py` |

Shared modules: `pxkit.py` (scene, meshes, AO bake, export, optimise, preview), `pxframe.py` (coordinate
helpers, formwork-panelled walls with joints and tie holes as geometry, stairs), `pxarch.py` (towers: lofted
curtain walls, lobbies, fitted subdivision for AO).

## Conventions

- **Units and axes:** metres. Scripts author in Blender's Z-up frame; `pxframe.b(x, y, z)` converts the city's
  frame (x east, y up, z south) to Blender, so the scripts read in city coordinates. glTF export is +Y up.
- **Material roles:** every material is named `PX_<role>`; the app replaces it with its role material
  (`app/src/world/materials.ts`). Roles: `concrete_cast`, `concrete_paving`, `travertine`, `granite_dark`,
  `stone_natural`, `plaster_white`, `timber`, `asphalt`, `lawn`, `planting_soil`, `metal_alu`,
  `metal_silver_panel`, `metal_dark`, `metal_bronze`, `glass_interior` (interior-mapped glazing),
  `glass_clear` (transparent), `glass_dark`, `light_warm`, `light_cool`, `water`, `planting`.
- **UVs:** the app recomputes UVs in metres in object space, so texture scale is consistent across assets.
- **Ambient occlusion:** baked with Cycles into the colour attribute `AO` (exported as `COLOR_0`). The app
  moves it to its own attribute and applies it to indirect light only. Use `domain="CORNER"` and then
  `pxkit.clean_ao()` for assemblies of intersecting boxes: corners buried inside another member bake black and
  would otherwise smear dark blotches across visible faces.
- **Coplanar faces:** never let two faces coincide; inset masses behind cladding (0.3 m in the court) or push
  boxes apart by a few millimetres.
- **Draw calls:** join objects before export (`pxkit.join`), so a building is one primitive per material.
- **Compression:** `pxkit.optimize_glb` welds and applies meshopt (decoded by three.js's `MeshoptDecoder`).
  KTX2/Basis texture compression is not used: the `toktx` encoder could not be installed in the build
  environment.

## Rights

The scripts and their outputs are part of this repository. Third-party inputs are CC0 only and are listed with
their authors in `ASSET_REGISTER.md`. Never feed private reference material (the portfolio, photographs) into
an exported asset.
