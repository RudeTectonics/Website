# PARALLAX — Phase 1.2 Test Report

What was tested, how, and what the results were. Everything here was measured in the cloud development container:
headless Chromium with **SwiftShader software rendering**, no GPU and no physical device. Anything not listed as
tested was not tested.

## 0. Verdict on the visual quality gate

**The Phase 1.2 target, professional architectural-visualisation quality that "feels like architecture itself, not a
video game", has not been reached.** The world is substantially better than Phase 1.1. These improvements are
visible in every viewpoint:

- licensed CC0 trees, rock and ground cover instead of procedural cards;
- scanned PBR materials;
- board-formed concrete with joints and tie holes as real geometry;
- Cycles-baked ambient occlusion;
- terrain with mountain ranges;
- terraced houses built into the slope;
- the corrected Javits entrance.

Judged honestly against built-project photography and offline archviz renders, it still reads as a well-lit real-time
scene. The gaps are listed in §5, and §7 sets out the workflow that would close them.

## 1. Method

| Item | How |
|---|---|
| Build | `npx tsc --noEmit -p .` (strict) then `npx vite build` from the repository root; `dist/CNAME` checked after every build |
| Screenshots | Playwright, 1280 × 720, high tier (`?quality=high`), after entering and skipping the opening. The camera is placed by script at each viewpoint and the frame captured after 5 s of settling. Opening frames are captured by seeking the opening clock |
| Baseline ("before") | The Phase 1.1 final commit `9f557d3`, built and served separately, at its reviewed medium tier. Phase 1.2's medium and high tiers draw the same geometry and differ only in shadow and reflection resolution (§4). The master plan changed, so the "before" camera stands at the equivalent place in the Phase 1.1 layout rather than at identical coordinates. Where Phase 1.1 had no such place (downtown street, hillside, panorama), it shows the nearest Phase 1.1 view of the procedural context. Opening frames compare the Phase 1.1 opening (states A–E) with the new sequences at the corresponding moment |
| Functional tests | A Playwright script driving the real UI: entry, opening, skip, wheel, keys, drag, district bar, flights, Escape, keys 1–4, index, Javits panel, reduced motion, mobile emulation. Camera motion is sampled offline at exactly 60 Hz from the same functions the app runs, so smoothness does not depend on SwiftShader's frame rate |
| Performance | `renderer.info` summed over every render pass of two frames (scene, shadows, water reflection, bloom, output), at each viewpoint, at the high, medium and low tiers. Per-object and per-pass breakdowns on the boulevard |

## 2. Visual regression: 14 viewpoints

Before/after pairs (`<view>_before_after.jpg`, left = Phase 1.1, right = Phase 1.2) and the plain Phase 1.2 frame
(`<view>.jpg`) are in `documentation/screenshots/phase-1-2/`. They are renders of this project only, with no reference
images.

| # | Viewpoint | What changed | Still short of the bar |
|---|---|---|---|
| 01 | Opening I, abstraction | Black passage of board-formed concrete; a line of light at the foot of the wall; the slot of sky ahead | The concrete reads only in the light line; the far end of the passage is legible too early |
| 02 | Opening III, threshold | Meridian Court: Cycles AO on the wings, travertine-like court, water line on true north, mountains in the gap | The wing façades read as panelled boxes; the court floor is uniform |
| 03 | Opening IV, revelation | Over the cascades: canals, double avenues of Poly Haven trees, Javits on the left, downtown and the eastern ranges | Tree crowns read as clusters of cards at this distance; the far city is flat |
| 04 | Projects Boulevard | Dusk walk: real trees, reflecting canals, lamp pools on the paving, the boulevard axis to downtown | The paving is a large, plain expanse and reads as asphalt: **a regression** from Phase 1.1's jointed stone paving. No people, no small-scale life |
| 05 | Distant skyline | Downtown silhouette against the ranges, amber at the horizon | Skyline massing is believable, detail is not |
| 06 | Downtown street | Twelve Blender towers (lofted curtain walls, lobbies) among infill | **Infill façades are procedural checkerboards and read as a game** |
| 07 | Hillside house | Stone-terraced house cut into the 30° slope; chaparral and pines on the hills | The house reads as an object on the slope rather than part of it; the ground cover is sparse at this range |
| 07b | Hillside road | Hillside Drive among the houses | Same as 07 |
| 08 | Panorama | From the top of Hillside Drive: the whole master plan, museum water, downtown | The ordinary city fabric is pale and uniform from above |
| 09 | Concrete close-up | Formwork joints, tie holes, reveals as geometry, AO-correct after the corner-domain bake | Real board-formed concrete has richer tonal variation per pour |
| 10 | Landscape | Jacaranda avenue, gravel, lawn, shrubs, wind | Grass is a texture, not blades; no leaf litter or edge detail |
| 11 | Plaza | Paving, lamps, water edge, trees in their beds | Large plain surfaces again |
| 12 | Javits entrance | Corrected: the glass cube at the south end of the 11th Avenue frontage, canopy and down-lights (see `ARCHITECTURAL_MODELING_STANDARD.md` §6) | Approximate reconstruction; the space frame is simplified |
| 13 | Museum | The museum across still water at blue hour, reflections, warm reveals | The massing is still a placeholder volume for an approved design |
| 14 | Navigation | `14_navigation_arrivals.jpg`: the four district arrivals from the functional run, the bar marking the current district; `14_navigation_mobile.jpg`: the compact bar at 390 × 844 | The Projects arrival faces a large plain expanse of paving (see 04) |

## 3. Functional tests

Final run on the committed code (Playwright, SwiftShader, 1280 × 720, plus a 390 × 844 mobile emulation):

**30 of 30 checks pass.**

| Check | Result | Measured |
|---|---|---|
| loads to entry screen | Pass | 14.1 s (SwiftShader, includes shader warm-up) |
| opening: continuous camera (no hitches) at 60 Hz | Pass | max speed 7.8 m/s, max accel 3.0 m/s² at 52.00 s, max turn 6.8°/s |
| opening: ends exactly on the walking hand-off pose | Pass | pos err 7.1e-15 m, angle err 0.0e+0 rad |
| skip control visible during opening | Pass |  |
| district bar hidden during the opening | Pass |  |
| skip hands over at the head of the boulevard, eye level, adaptive FOV 55–66° | Pass | {"z":-61.88163119842593,"y":1.68,"fov":58,"mode":"route"} |
| district bar: PROJECTS / DOWNTOWN / RESIDENTIAL / MUSEUM, bottom centre, no button backgrounds | Pass | {"labels":["PROJECTS","DOWNTOWN","RESIDENTIAL","MUSEUM"],"hidden":false,"cx":640,"bottom":20,"bg":"rgba(0, 0, 0, 0)"} |
| scroll down walks forward | Pass | s 157.6 → target 202.6 → arrived 202.1 |
| scroll up walks backward | Pass | s 202.1 → target 175.6 → arrived 176.1 |
| W key walks forward | Pass | 176.1 → 181.6 |
| drag to look | Pass | yaw 0.00 → -1.12 |
| no head bob while standing | Pass | y range 0.000 m |
| fly to downtown: 3–6 s, passes through no geometry, smooth | Pass | duration 5.60 s over 2336 m, 0 segment hits, path 2442 m, max accel 451 m/s² (ideal quintic 450), max jerk 815 (ideal 836) (336 samples at 60 Hz) |
| arrive at downtown: walking again, bar shows it as current | Pass | {"mode":"route","route":"downtown","current":"downtown"} |
| fly to residential: 3–6 s, passes through no geometry, smooth | Pass | duration 5.30 s over 2070 m, 0 segment hits, path 2180 m, max accel 448 m/s² (ideal quintic 448), max jerk 854 (ideal 879) (318 samples at 60 Hz) |
| arrive at residential: walking again, bar shows it as current | Pass | {"mode":"route","route":"residential","current":"residential"} |
| fly to museum: 3–6 s, passes through no geometry, smooth | Pass | duration 3.67 s over 609 m, 0 segment hits, path 797 m, max accel 341 m/s² (ideal quintic 341), max jerk 918 (ideal 964) (221 samples at 60 Hz) |
| arrive at museum: walking again, bar shows it as current | Pass | {"mode":"route","route":"boulevard","current":"museum"} |
| fly to projects: 3–6 s, passes through no geometry, smooth | Pass | duration 4.00 s over 904 m, 0 segment hits, path 1018 m, max accel 367 m/s² (ideal quintic 366), max jerk 910 (ideal 952) (241 samples at 60 Hz) |
| arrive at projects: walking again, bar shows it as current | Pass | {"mode":"route","route":"boulevard","current":"projects"} |
| Escape interrupts a flight | Pass |  |
| keyboard 1–4 selects a district | Pass |  |
| index lists Javits as a professional project and no placeholder studies | Pass |  |
| Javits panel: approximate reconstruction label, facts, sources | Pass |  |
| no personal contact details in the panel | Pass |  |
| no console errors, failed requests or HTTP errors | Pass |  |
| reduced motion: the camera holds still within a composition | Pass | reduced=true 0.04,9.69,74.29 vs 0.04,9.69,74.29 |
| reduced motion: district navigation is a cut, not a flight | Pass | transit seen: false, z -1000 |
| mobile: district bar fits the screen, portrait FOV wider | Pass | {"left":42.7421875,"right":347.2578125,"w":390,"fov":66} |
| mobile: navigation without errors | Pass |  |

Notes on method:

- SwiftShader renders this scene at about 1–2 fps, and the app caps a frame's time step at 1/15 s. Walking checks
  therefore read the rig's target (the input) and wait for the camera to arrive (the response), instead of
  waiting a fixed wall-clock time.
- Camera smoothness is computed from the motion functions sampled at exactly 60 Hz.
  - A flight is smooth if its peak acceleration along the path is within 25% of the ideal quintic ease
    (5.77 × path length / duration²) and its peak jerk is within 2× of the ideal.
  - A fixed cap would fail long flights that are perfectly smooth.
- Collisions: every segment of the sampled flight path, about three frames long, is ray-cast against the actual
  scene meshes.

### 3.1 Walkable routes: eye height over the real ground

A separate probe walks every route in 2 m steps. It refines the terrain around each point first, as the
experience does while walking. Then it ray-casts down from the eye to the mesh below, and checks 0.5 m horizontally
for walls:

| Route | Length | Eye above the surface below | Walls within 0.5 m |
|---|---|---|---|
| Boulevard (court, grand stair, boulevard to the museum) | 1,166 m | 1.52–1.68 m on level ground (the lowest is where the basalt forecourt of the museum stands 0.16 m proud); 1.32–2.25 m on the stair (the eye follows the flight's true pitch over the treads and its two landings) | none |
| Hillside Drive | 1,171 m | 1.58–1.64 m | none |
| Downtown | 1,118 m | 1.56–1.58 m | none |

### 3.2 Defects found by these tests and fixed in this phase

| Defect | Cause | Fix |
|---|---|---|
| After the grand stair, the walking eye passed about 2 m **under** the boulevard paving for about 40 m, and the Projects arrival was 0.5 m below ground | The route's heights were interpolated with the same Catmull-Rom spline as its plan, which carried the stair's descent past its foot | `city/routePath.ts`: plan and height separated; height is a monotone cubic over horizontal distance, which cannot overshoot; the route follows the stair's real pitch (53 risers, two landings, 27.06 m) |
| The downtown walk bulged up to 29 m out of a 24 m street at its corners, through buildings | Centripetal Catmull-Rom through right-angle corners with 280–440 m legs | Corners eased within 14 m of the junction (`corner` on the route definition): at most 7.9 m off the street's centre line |
| Terrain grading and the road surface of Hillside Drive could drift from the walking line | `heightfield.ts` re-implemented the old route spline | One shared sampler (`sampleRoute`) for the camera, the grading and the road mesh |
| One-frame jolts in the opening (13.8 m/s² at 19.15 s and 38.5 s) | The arc-length table interpolated across spline knots, where three.js's parameterisation changes rate | A whole number of table divisions per spline segment, in the opening and in flights; measured peak now 3.0 m/s², equal to the pacing profile itself |
| Flights could last 2.2–6.5 s or longer | The duration formula | Clamped to the brief's 3–6 s |
| The Residential arrival faced an empty dark slope, with no house in view | The arrival point was chosen on the plan, not by what it shows | Arrival moved to s = 470 m: over the roof terraces of the second house, the city and downtown beyond. The point was chosen by computing which route positions frame a house within the route's own gaze, then rendering the candidates |
| High-end phones were given the medium tier, which now draws the same 9 M triangles as high | Tier rules written before Phase 1.2's geometry | All phones get low until medium is made lighter (`config/quality.ts`) |
| Wheel and drag did nothing when the pointer was over a floating label (the Javits label sits at screen centre on arrival) | Labels intercepted the events | Wheel on the window, except over scrolling panels; drags may start on a label, and a drag does not open it |
| Blotchy dark patches on the court concrete | Cycles AO baked per vertex across intersecting boxes; buried corners baked black | Corner-domain bake and `clean_ao` (`tools/blender/pxkit.py`) |
| Shards hanging from trees in the wind | meshopt quantised positions fed to the wind shader in the wrong space | Positions and normals dequantised at load (`world/assets.ts`) |

## 4. Performance

### 4.1 Per-frame rendering cost

Per frame, all passes included: shadows, the water's planar reflection, the scene, bloom and output. Measured at
each viewpoint after 2.5 s of settling, at the three quality tiers.

| Viewpoint | High: calls / triangles | Medium | Low |
|---|---|---|---|
| 04 Projects Boulevard | 1,215 / 8.98 M | 1,215 / 8.98 M | 583 / 2.95 M |
| 05 Distant skyline | 860 / 6.93 M | 881 / 6.94 M | 417 / 2.35 M |
| 06 Downtown street | 334 / 1.39 M | 355 / 1.39 M | 303 / 1.03 M |
| 07 Hillside house | 1,042 / 4.13 M | 1,042 / 4.16 M | 406 / 1.49 M |
| 07b Hillside road | 941 / 4.80 M | 941 / 4.77 M | 474 / 1.78 M |
| 08 Panorama | 775 / 6.00 M | 775 / 6.01 M | 425 / 2.46 M |
| 09 Concrete | 656 / 6.28 M | 656 / 6.28 M | 324 / 2.24 M |
| 10 Landscape | 866 / 8.19 M | 866 / 8.16 M | 443 / 3.03 M |
| 11 Plaza | 850 / 5.16 M | 850 / 5.13 M | 424 / 2.10 M |
| 12 Javits entrance | 358 / 5.55 M | 358 / 5.56 M | 194 / 1.94 M |
| 13 Museum | 806 / 3.66 M | 806 / 3.63 M | 400 / 1.26 M |

Shader programs: 105–108 (Phase 1.1: 109–112). Textures resident: about 198.

**Where the cost goes** (high tier, boulevard): the water's planar reflection re-renders the scene inside the main
pass and accounts for 3.46 M of the 8.98 M triangles (39%) and 565 of the calls. The rest is the shadow map and the
view itself. Vegetation is the largest single contributor: the full-detail trees near the eye (up to 17,000
triangles each) and about 300 mid-distance trees at about 2,000 triangles each.

**Medium draws the same geometry as high.** It differs only in shadow-map and reflection resolution. Only the
low tier removes geometry: no reflections, a 1,024 shadow map, and shorter vegetation distances.

Against Phase 1.1 on the boulevard, the medium tier costs about 2.7× the draw calls and 4.3× the triangles
(Phase 1.1: 449 / 2.09 M). The low tier costs 2.3× and 4.6× (Phase 1.1: 257 / 0.64 M).

### 4.2 Frame time, loading and weight

| | Phase 1.1 | Phase 1.2 |
|---|---|---|
| Frame time under SwiftShader, high / medium / low (boulevard) | — / 1,510 / 830 ms | 3,684 / 2,688 / 974 ms |
| Frame time under SwiftShader, high / medium / low (museum) | — / 712 / 335 ms | 1,705 / 1,282 / 535 ms |
| Load to first explorable frame, local server, high / medium / low | — / 5.4 / 3.8 s | 22.3 / 21.3 / 14.0 s |
| Main JavaScript | 839 KB (227 KB gzip) | 896 KB (244 KB gzip) |
| Models (GLB, meshopt) | — | 31 MB (vegetation 19.5 MB, towers 5.8 MB, houses 3.3 MB, Javits 1.6 MB, court 1.1 MB) |
| Textures (JPEG/WebP) | — | 14 MB |
| Whole `dist/` | 2.8 MB | 47 MB |

**These frame times are not meaningful as absolute numbers.** SwiftShader runs the GPU's work on the CPU, roughly
two orders of magnitude slower than a real GPU. Use them only as relative cost. The load times include shader
compilation in software and asset decoding, and come from a local server: over a real connection the 47 MB
download comes first.

### 4.3 Assessment

- **Desktop with a discrete GPU** (the automatic choice is "high" on non-Intel desktops with 4 or more cores):
  about 9 M triangles and 1,200 calls per frame is within reach of a current discrete GPU. It is too much for
  integrated graphics at 60 fps. **This is an estimate, not a measurement.**
- **Laptops with integrated graphics** (automatic choice: "medium") get the same geometry as high. They would
  probably be better served by "low", or by a lighter medium. This needs measuring on a real device with `?stats`
  before choosing.
- **Phones** get "low": 1.0–3.0 M triangles. That is plausible on recent devices, but the 47 MB download is the
  bigger problem. Before this measurement, recent high-end phones were given "medium". They are now given "low"
  (`config/quality.ts`) until medium is made lighter.

Next levers, in order of effect:

1. Render the water reflection with lower-detail trees, swapping the full models for their LOD1 in the reflection
   pass only (estimated saving about 0.7 M triangles), and cull small vegetation from it.
2. Make medium a real middle tier: shorter LOD0 distance, a lower reflection resolution or reflections only near
   the canals.
3. Stream assets per district (the destination registry already lists the asset groups), and compress textures with
   KTX2 once an encoder is available.


## 5. Known limitations (honest list)

1. **Visual quality bar not met** (see §0). The main gaps, in order of visibility:
   - procedural infill and fabric façades;
   - large untextured expanses of paving;
   - vegetation that reads as card clusters at middle distance;
   - no people;
   - a real-time lighting model with one shadowed sun and image-based ambient, with no global illumination
     beyond baked AO.
2. **People.** The previous procedural figures were removed, because they lowered the quality of every view. Realistic
   people need either a CC0 scanned or MakeHuman pipeline, which requires the architect's approval of the source and
   its licence, or a paid scanned library, which needs authorisation. None is in this build.
3. **WebGPU evaluated, not adopted.** three.js r187's WebGPU renderer needs the node material system. Moving this
   engine's custom shaders (concrete, terrain, sky, water, wind) would be a rewrite with no visual gain on its own, and
   WebGPU is not available in every target browser. WebGL2 stays; the decision is recorded in `DEVELOPMENT_PLAN.md`.
4. **No KTX2/Basis texture compression.** The encoder (`toktx`) could not be installed here. Textures are JPEG and
   WebP, which cost more GPU memory than necessary.
5. **Load weight.** `dist/` is about 47 MB: models 31 MB (vegetation 19.5 MB) and textures 14 MB. That is heavy for
   a first visit on a mobile connection. Streaming per district is designed (the destination registry lists asset
   groups) but not implemented: everything is resident after load.
6. **Cycles was used for AO baking and previews, not for an offline-rendered opening.** The opening is real-time.
7. **All measurements are SwiftShader.** Frame times are not representative of a GPU. Real-GPU, Safari, iOS and
   Android, touch and screen-reader behaviour are unverified.

## 6. Not verified (needs a real device or a person)

- Frame rate and memory on real GPUs (integrated laptop, discrete desktop, recent iPhone and Android).
- Touch gestures on real hardware, and Safari/WebKit rendering.
- Screen readers (VoiceOver, NVDA) with the district bar and the announcements.
- Network loading time over real connections (the measured load uses a local server).

## 7. If the bar must be reached: the alternative workflow

The current hybrid path (Blender-authored GLB, CC0 PBR, real-time WebGL) can still go further, through custom façade
modules, scattered ground detail and approved human assets. It will not reach photography-grade archviz in a browser on
ordinary hardware. Three routes would, in rising cost:

| Route | What it is | Quality | Cost and approval needed |
|---|---|---|---|
| A. Offline-rendered keyframes and paths | Render the opening, the district flights and fixed viewpoints in Cycles (or Unreal) as video and equirectangular panoramas. The real-time world stays for free exploration and fades into the renders at the authored moments | Highest for the cinematic parts; exploration stays at the current level | Free software (Blender), large video files, needs render time; no paid services |
| B. Gaussian-splat captures of renders | Render each district densely offline, train 3D Gaussian splats, and stream them in the browser (three.js splat viewers exist). Free movement inside each captured volume, with near-render quality | Very high within each volume, limited outside it | Free tooling exists, but needs GPU training time (a paid GPU instance needs authorisation) and file sizes of tens of MB per district |
| C. Pixel streaming | Unreal Engine with Lumen GI running on cloud GPUs, streamed as video | Top real-time quality | **Paid** per-hour GPU service and an ongoing subscription. Needs explicit authorisation; not proposed without it |

The recommendation is **A, then B for the boulevard and the museum**. A needs no paid services and fits static hosting
on GitHub Pages; B needs approval only if a rented GPU is used.
