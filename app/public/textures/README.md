# Textures

Photographic PBR material library (CC0, Poly Haven + ambientCG), one folder per material role.
Regenerate with `python3 tools/assets/fetch_textures.py` (raw downloads are cached outside the repo,
in `$PARALLAX_TEX_CACHE` or `~/.cache/parallax-textures`). `manifest.json` records source, asset id, URL,
authors, license, physical tile size (`tileSize_m`, `estimated: true` where the site gives none) and
any grading or remapping applied.

Per role (`<role>/`):

| file         | colour space | content |
|--------------|--------------|---------|
| `color.jpg`  | sRGB         | albedo |
| `normal.jpg` | linear       | tangent-space normal, OpenGL convention (+Y up) — `normalScale` stays positive |
| `orm.jpg`    | linear       | R = ambient occlusion, G = roughness, B = metalness (glTF/three.js packing: use as `aoMap`, `roughnessMap`, `metalnessMap`) |
| `height.jpg` | linear       | optional grayscale displacement (`stone_natural`, `terrain_rock`) |

Roles: `concrete_cast`, `concrete_paving`, `travertine`, `granite_dark`, `stone_natural`, `timber`,
`plaster_white`, `metal_brushed`, `asphalt`, `terrain_grass`, `terrain_rock`, `terrain_forest`,
`terrain_gravel`, `lawn`, `water_normal` (procedural FFT ripples, normal only).

All maps tile seamlessly. Set `RepeatWrapping` and repeat = surface size in metres / `tileSize_m`
(UVs are authored in metres). Colour maps are up to 2K; normal/ORM maps are 1K (512 for terrain ORM)
to keep the library under 14 MB. Roughness was remapped only where the source value was implausible
for the finish (noted per role in the manifest). The procedural fallback in `app/src/materials/textures.ts`
remains available. See ASSET_REGISTER.md.
