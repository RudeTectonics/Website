# Phase 3 — asset and rendering pipeline evaluation (§03)

What was checked before any Phase 3 modelling, what was found, and what it means for the pipeline. Nothing was
purchased and no account was created.

## 1. Rendering

| Option | Status here | Decision |
|---|---|---|
| Blender 5.x Cycles (Python module `bpy`, CPU) | Available and used since Phase 2. 4 vCPU, no GPU: a 1600 × 900 frame at 48 samples takes several minutes | Used for every offline render in Phase 3 |
| Cycles on a rented GPU | Not used (no paid services without authorisation). The RunPod scripts from the master proof of concept still apply | Proposed only after the architecture is approved (§20) |
| three.js (WebGL 2, the existing stack) | Available. Measured here only on SwiftShader (software WebGL on the CPU) | Kept, as required. The Phase 3 real-time scene is built on it (`lab/p3/`) |
| Unreal Engine, Unity, other engines | Not evaluated in depth. They would replace the stack, which the directive does not allow without approval | Not proposed |

**Hybrid pipeline.** The same Blender scene is the source for both paths. Offline: Cycles. Real-time: a scripted
export (`tools/p3/export3.py`) writes the geometry with metre UVs, a material recipe per material, the shared CC0
texture maps, instanced planting and the same sky photograph. The three.js page rebuilds the materials from those
recipes. Changes made in the scene therefore reach both renderers, and neither image is passed off as the other.

## 2. Asset libraries

Checked from this environment (outbound network through a proxy). "Reachable" means the API or download
answered. Licences come from each library's own licence page.

| Library | Licence | Result | Used for |
|---|---|---|---|
| ambientCG | CC0 1.0 | Reachable (API v2 and downloads) | 15 scanned PBR texture sets at 2K (concrete, travertine, limestone, granite, plaster, metals, wood, rock, asphalt, tiles, paving stones). Three EveningSky HDRI photographs with unclipped suns |
| Poly Haven | CC0 1.0 | Reachable (used since Phase 2) | Sky photographs Qwantani and Belfast. Tree and plant models (jacaranda, island trees, shrubs, grass, ice plant). Rock textures |
| Sketchfab, Fab, BlenderKit, Quaternius | Various | Blocked from this environment or account required | Not used |
| Scanned people, cars | — | No CC0 source of realistic quality was found | People are procedural stand-ins, clearly labelled. No cars were added in Phase 3 |

**Not used, by rule:** generated or purchased human footage (§15), AI-generated images presented as architecture,
Google Earth geometry or imagery, and the architect's private reference images. Those images remain outside the
repository.

## 3. Licence verification

- **ambientCG:** every asset is CC0. The fetch script reads download links from ambientCG's own API, so no file
  name is guessed: `tools/p3/fetch_p3_assets.py`.
- **Poly Haven:** every asset is CC0. Fetched by `tools/city2/fetch_city_assets.py` (Phase 2).
- **Committed third-party files:** only the downsized texture copies in `lab/p3/assets/tex/` and the decimated
  plant prototypes in `lab/p3/assets/protos/`. Both are CC0 and both are listed in `ASSET_REGISTER.md` §2.6.
  Full-resolution inputs stay out of the repository.

## 4. Sky and sun findings that shaped the look (§09)

A sunset sky is convincing only if the visible sun, the light on the buildings and the reflection in the water
agree. Each candidate sky was analysed by `tools/p3/sky3.py` (sun centroid, peak radiance, integrated irradiance of
the sun's pixels).

| Sky | Sun elevation in the photograph | Peak radiance | Usable as the sun? |
|---|---|---|---|
| ambientCG EveningSkyHDRI037B | 1.0° | 32,000 | Yes: an unclipped sun with a real halo, behind thin cloud |
| ambientCG EveningSkyHDRI040B | 0.8° | 2,049 | Dim (a sun behind cloud). Its lamp energy is 0.07 |
| ambientCG EveningSkyHDRI032B | 5.9° | — | Yes. Re-aimed to 2.1° for the third sunset study |
| Poly Haven Qwantani Sunset | 6.1° | 60,000 | Yes. Re-aimed to 2.1° (Belfast's solar alignment, below) |
| Poly Haven Belfast Sunset (Phase 2) | — | 29 (clipped) | No: the sun is clipped, so its irradiance cannot be measured |

- **Belfast's solar alignment** means the sun low on the hero axis at about 2°. Its own photograph is clipped, so
  Qwantani's sky is **re-aimed** to that elevation. The rotation is a turn about the vertical, which puts the sun
  on the solstice azimuth, followed by the smallest tilt that lowers the sun to 2.1°. The horizon therefore tilts
  by at most the 4° change in elevation, and only toward the sun.
- **One sun, not two.** Camera rays see the photograph, including its sun. Every other ray sees a copy with the sun
  removed, and a sun lamp of the measured irradiance stands in for it. Water and glass therefore show exactly one
  sun. No glowing sphere is added.
- **A convention error was found and fixed.** Blender's equirectangular mapping is u = 0.5 − atan2(y, x)/2π. The
  first Phase 3 sky code used the opposite sign, which put the sky's sun 180° away from the lamp. A panorama test
  found it (the sun was at column 279, azimuth 298°). Every render in this phase was made after the fix.
- **Physical consequence at 1° elevation.** Horizontal ground receives almost no direct sun, and the museum shades
  the whole plaza. Golden light reaches only the towers above the shadow line, and the vertical faces in the strip
  of light that passes through the atrium. The renders show this; it was not "corrected".
