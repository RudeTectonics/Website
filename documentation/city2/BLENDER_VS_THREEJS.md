# Blender (Cycles) vs three.js — the hero perspective

Deliverable 14 of the Phase 2 directive. The same scene drawn from the same camera in the offline path tracer and in
the real-time engine, to measure the gap honestly before any decision about the interactive experience. The
directive's rule applies: *do not conceal inadequate real-time rendering behind a static Blender image that fades
away when the visitor begins moving.* The lab page therefore shows the real-time scene alone; no Cycles frame is
laid over it.

Image: `documentation/screenshots/city2/compare_hero.jpg` (Cycles above, three.js below).

## Set-up

| | Cycles | three.js |
|---|---|---|
| Scene | `c6.blend`, complete | `lab/city2/assets/city2_hero.glb`, exported by `tools/city2/export_web.py`: plaza, museum, downtown, hillside and cliff houses, terrain resampled to an 18 m grid |
| Camera | `hero`: eye 1.65 m, 24 mm lens (73.7° horizontal), lens shift 0.06 | Same position, direction and FOV; the shift is reproduced with `setViewOffset` |
| Sky and sun | Poly Haven Belfast Sunset (Pure Sky) 4k, rotated to the solstice azimuth; sun lamp; true-size sun disc | The same HDRI at 1k, rotated by the same rule (sun centroid to the sun azimuth); directional light with a 4096² shadow map |
| Materials | Cycles node materials: window grids with lit interiors, Fresnel glass, box-projected Poly Haven textures, cover-map terrain | Each reduced to one PBR value (colour, metalness, roughness, transmission). **No textures, no lit windows** |
| Planting, people, cars | ~1 M instanced plants, 1,255 trees, 110 people, 212 cars | **None exported** |
| Atmosphere | Height-dependent aerial perspective from a world-position pass, controlled glow | Exponential fog (1/14 km) |
| Tone mapping | AgX, Medium High Contrast | AgX; exposure 0.4, matched to the Cycles frame's mean brightness |

## Measurements (this container: 4 vCPU, no GPU)

| | Cycles | three.js |
|---|---|---|
| Time per frame | 66.7 s render (48 samples, adaptive, denoised) + 10.7 s data pass + develop | 785 ms (median of 10) on **SwiftShader**, a software WebGL on the CPU. A GPU is many times faster, but this was **not measured**: no GPU is available here |
| Geometry | Full scene | 411,877 triangles exported; 1.24 M drawn per frame (main and shadow passes); 76 draw calls; 27 geometries; 8 textures |
| Download | — | GLB 2.0 MB (meshopt; 14.1 MB before), HDR 1.2 MB, JavaScript 652 kB (165 kB gzipped) |
| Load (local server) | — | 132 ms to first frame after download |
| Difference | — | Mean absolute pixel difference 42.7 / 255 against the Cycles frame |

## What the comparison shows

1. **Geometry and framing transfer exactly.** The towers, museum, atrium and pool land on the same pixels in both
   images (tower tops agree to within a pixel). The camera specification is reliable.
2. **The look does not transfer by itself.** Without baked textures, lit windows, planting and the aerial
   perspective, the real-time image reads as a white massing model under a sky. It is *not* photographic, and should
   not be described as such.
3. **The gap is in materials and light, not in the engine's capacity.** Four pieces of work close most of it:
   - baked texture atlases for the façades (window grids and lit interiors as emissive maps) and the terrain (the cover
     map and rock textures);
   - instanced planting from the same point sets (one `InstancedMesh` per species, with level-of-detail impostors
     beyond about 300 m);
   - a light-probe or lightmap bake for the plaza and museum, so shadowed faces get bounced light;
   - the same height fog as the Cycles develop step (a small custom shader).
4. **Measure on a real GPU before deciding.** The target machine (AMD Radeon 880M, integrated) has not been tested.
   Its performance should be measured, not assumed. The test page is ready (below), and running it on the
   architect's own machine costs nothing.

## Running the page

```bash
npm run lab:city2
```

Open `http://localhost:5181/`; add `?hud=0` to hide the overlay and `?exposure=` to change the exposure. The page
writes its measurements to `window.__city2`.
