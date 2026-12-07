# Blender (Cycles) vs three.js — the Phase 3 hero district

Deliverable 11 of §17. The same district and the same cameras in the offline path tracer and in the real-time page
`lab/p3/`. The rule of §14 applies: the page shows only the real-time scene. No Cycles frame is laid over it or
used in its place.

Images (Cycles on the left, three.js on the right):

- `documentation/screenshots/p3/realtime_compare_H1.jpg`, `_H2`, `_H3`: the three hero compositions
- `realtime_compare_atrium.jpg`, `realtime_compare_ramp.jpg`: the museum interior
- `realtime_aerial.jpg`: the real-time page only (no Cycles frame from that camera)

The ZIP's `14_realtime/` folder holds the same images, the original screenshots and the benchmark log.

## Set-up

| | Cycles | three.js |
|---|---|---|
| Scene | `hA.blend`: Phase 2 city plus the Phase 3 plaza, museum A and interior, six towers, residences | `p3_hero.glb`, exported by `tools/p3/export3.py`: the same objects, the terrain resampled to an 18 m grid; 1,405,821 triangles; meshopt-compressed |
| Cameras | `H1`, `H2`, `H3`, `atrium`, `ramp` | The same positions, targets and lenses (from `scene.json`), plus `aerial` |
| Sky and sun | ambientCG EveningSky 037B; the photographed sun separated out and replaced by a sun lamp of measured irradiance | The same photograph: a 2048 px background with the sun and a 1024 px sun-less environment (PMREM); a directional light of the same irradiance and direction (peak-to-lamp error 0.08°) |
| Materials | Node materials with ambientCG maps, lit window interiors, Fresnel glass | PBR recipes from the same materials and maps at the same tile size; glass as physical transmission; lit ceilings and windows from a world-position hash |
| Planting | All Phase 2 plant instances (about 1 M) and the 40 grove jacarandas | 6,202 instances of 7 prototypes. The 40 grove trees keep the jacaranda (68,691 triangles). The boulevard jacarandas and the hillside trees use far versions of the island trees, simplified to about 1,000 triangles. The hillside shrubs are not exported |
| Water | Glass-like water with refraction | One planar mirror for the plaza's pools; other water reflects the sky map |
| Light indoors | Path-traced: the sky is occluded by the building | The environment map lights every surface; it is cut to 30 % while the camera is inside the museum (a stand-in for light probes) |
| Atmosphere | Height-dependent aerial perspective from a position pass | Exponential fog (1/9 km) |
| Post | AgX; a small glow above radiance 6 | Values clamped to 24, bloom above 12, AgX; exposure 0.62, matched to the Cycles hero frame |

## Measurements (this container: 4 vCPU, no GPU)

All real-time figures are from **SwiftShader**, a software WebGL that runs on the CPU. They show what the page draws
and that it works. They do **not** show the frame rate on a GPU. The Radeon 880M has not been tested; the procedure
is in `REALTIME_TEST_PROCEDURE.md`.

Real-time page at 1280 × 720, pixel ratio 1, served from a local server. "Triangles" and "draw calls" count every
pass of one frame: shadow map, basin mirror, transmission, main and post. The frame time was measured on H1 only
(`bench=8`, the median and 90th percentile of 8 frames); the other views were captured as single frames.

| View | Load (ms) | Draw calls | Triangles per frame | Mean pixel difference vs Cycles (0–255) | Mean brightness, Cycles / three.js |
|---|---|---|---|---|---|
| H1 | 714 | 5,952 | 52.3 M | 39.3 | 112 / 139 |
| H2 | 704 | 6,478 | 51.8 M | 46.9 | 94 / 129 |
| H3 | 668 | 5,134 | 52.3 M | 36.3 | 113 / 138 |
| atrium | 642 | 7,120 | 23.5 M | 26.2 | 60 / 83 |
| ramp | 765 | 3,336 | 14.7 M | 32.3 | 62 / 89 |
| aerial | 639 | 2,630 | 44.4 M | — | — |

| | Cycles (CPU, this container) | three.js (SwiftShader, this container) |
|---|---|---|
| Time per frame, H1 | 163–186 s render at 1600 × 900 and 48 samples (adaptive, denoised), plus a separate position pass and the develop step | 11.3 s median, 23.2 s at the 90th percentile, at 1280 × 720. A GPU is many times faster, but that was **not measured** |
| Download | — | 37 MB: GLB 18.4 MB, sky images 10.2 MB, plant prototypes 3.8 MB, textures 3.9 MB, JavaScript 0.69 MB (175 kB gzipped) |
| Load | — | 0.64–0.77 s from the page start to the first frame, from a local server (download time not included) |

The 880M target is 60 fps (16.7 ms per frame). With about 52 M triangles and 6,000 draw calls per frame in the hero
views, that target is unlikely without the reductions listed under "What the comparison shows" (merged static
meshes, levels of detail for the towers, a lighter transmission pass). This is a judgement, not a measurement.

**Reductions made during this phase** (hero view H1, per frame, all passes):

| Step | Triangles | Draw calls | Median frame (SwiftShader) |
|---|---|---|---|
| First export | 416 M | 6,097 | 88 s (measured while renders were running) |
| Water merged into one mirror; boulevard jacarandas substituted; shadows only from the grove and buildings | 154.6 M | 5,989 | 20.9 s |
| Mirror only for the plaza's pools and without distant planting; far tree versions | 52.3 M | 5,952 | 11.4 s |
| Exposure match and indoor light (no geometry change) | 52.3 M | 5,952 | 11.1 s |
| Two-sided opaque materials (the final build) | 52.3 M | 5,952 | 11.3 s |

## What the comparison shows

1. **Geometry and framing transfer exactly.** The museum, the atrium, the towers and the basin land on the same
   pixels in both images.
2. **The sun and the basin now behave.** The visible sun is the photographed sun in the atrium, with a small glow
   and one reflection in the basin. An earlier build had a large bloom around the sun that veiled the whole frame;
   it read as a glowing sphere and was removed by clamping before the bloom. Another build drew the museum wings
   see-through: some generated meshes are wound inward, and their outer faces were culled. All opaque materials are
   now two-sided, as in Cycles.
3. **The real-time frame is flatter and brighter than Cycles.** The causes:
   - no bounce light, so faces in shadow are lit only by the environment map;
   - no ambient occlusion, so corners, the undersides of the wings and the tree canopies lack depth;
   - shadows are hard, from one 4096² map;
   - fog in place of the height-dependent aerial perspective.
4. **Interiors are the weakest.** Even with the indoor cut, the atrium and the ramp are flat. A real-time interior
   needs a light-map bake (the sun does not move in these scenes) or light probes, and screen-space ambient
   occlusion.
5. **The draw-call count is high** (about 2,600–7,100 per frame). Most come from the many separate building meshes
   and the transmission and mirror passes, which draw the scene again. Merging static meshes by material is the next
   step before measuring on the 880M.

## Running the page

```bash
npm run lab:p3
```

Open `http://localhost:5183/`. Keys 1–6 choose a view, T starts the guided path, WASD/QE walk, dragging looks. Query
parameters: `view`, `tour=1`, `hud=0`, `bench=N`, `shadows=0`, `bloom=0`, `exposure`, `pr`. The page writes its
measurements to `window.__p3`.

The scene's binary files (about 37 MB) are generated by `tools/p3/export3.py` and are not committed. The Phase 3 ZIP's
`realtime/` folder is a complete build to serve locally.
