# PARALLAX — Phase 1.3 Test Report

Branch `claude/gracious-bell-8w3rmi`. Nothing was merged into `main`, published to parallaxla.com, or changed in
DNS, `CNAME` or the GitHub Pages settings. Design intent: `DESIGN_BIBLE.md` Part V. How it was made:
`PHASE_1_3_PRODUCTION.md`.

## 0. Summary

| Requirement | Result |
|---|---|
| New opening: imagination → sketch → geometry → material → reality | Built: a 16 s drawing film (Blender Cycles), then typography, particles and the city's revelation in real time, ending exactly on the walking pose |
| A — first line by a realistic hand | **Not met as written.** No hand is shown: a procedural hand is forbidden and a real one could not be filmed, licensed or rendered (production document §9.1). Alternative delivered: photographic macro of the graphite point; filming specification for the real shot in §9.2 |
| B — 2-second drawing shots | Built: plan, line crossing, perspective sketch, each 2 s |
| C — drawings become reality | Built: one camera, sketch → linework → clay → material → dusk render, with drawing sheets passing in parallax |
| D — P A R A L L A X and the statement, disintegrating | Built (real time) |
| E — dispersion and reconstruction of the city | Built: the dust travels to the city's own edges, captured from the wide view |
| F — grand revelation, settling to eye level | Built: wavefront reveal, sky rising from the dark, 7.5 s descent |
| Reusable GPU particle system, 7 states | Built (`fx/ParticleField.ts`) |
| Proximity sketch-to-reality engine (4 states, latch, hysteresis, reset, replay; data-driven; separate from loading) | Built (`fx/Materialize.ts`); Javits is the first building. All behaviours tested (§2) |
| Permanent sunset, brighter, photographed clouds | Built (CC0 HDRI sky, sun held at 3–4°) |
| FOV 55–65°, 35–50 % sky | Walking FOV 55–66° (adaptive; 58° at 16:9). Wide opening view at 44° with about 45 % sky |
| Salk concrete, glass, water | Concrete corrected this phase (§3.2); glass and water as Phase 1.2 with the new sky |
| Realistic vegetation | CC0 scanned trees (unchanged); middle-distance trees still read as card clusters in places |
| People realistic or removed | Removed |
| Javits approximations documented | `ARCHITECTURAL_MODELING_STANDARD.md` §6.3–6.5; geometry unchanged, no entrance geometry invented |
| Navigation, 3–6 s interruptible flights | Passed (§2) |
| Audio: graphite, dust, ambience; no narration | Built; nothing invented; sound only after the visitor's choice |
| Verification screenshots with Phase 1.2 comparisons | `documentation/screenshots/phase-1-3/` (§3) |
| Private preview link | Supplied in the conversation |

## 1. Method

- Headless Chromium (Playwright) with SwiftShader, the only renderer available in the build environment: software
  rendering at roughly 1–2 frames per second. The app caps a frame's time step at 1/15 s, so behaviour over time is
  checked from state (targets, clocks, seeked timelines), not from wall-clock waits.
- The opening and every flight are also sampled offline at 60 Hz for continuity and smoothness.
- Screenshots at 1280 × 720, quality "high", unless noted.
- Performance: `renderer.info` over two frames per viewpoint, every pass included (scene, shadows, water reflection,
  bloom, output). Frame times under SwiftShader are relative only.

## 2. Functional tests — 37 of 37 passed

| Area | Check | Result |
|---|---|---|
| Load | Entry screen, low tier | PASS, 25.6 s including software shader compilation |
| Opening | Continuous camera at 60 Hz | PASS: 135 m of travel, peak acceleration 13.3 m/s² against 13.8 for an ideal quintic, peak turn 5.3°/s |
| Opening | Ends exactly on the walking pose | PASS: position error 7 × 10⁻¹⁵ m, angle error 0 |
| Sketch engine | Javits registered with its drawing | PASS: 40 000 line segments |
| Sketch engine | Far (400 m): lines only | PASS: M = 0.00 |
| Sketch engine | Approach: drawing → white model → material | PASS: M = 0.14 at 150 m, 1.00 at 20 m |
| Sketch engine | Departure latch | PASS: still 1.00 after walking back to 400 m |
| Sketch engine | Reset (replay) | PASS: back to 0 |
| Sketch engine | Hysteresis (unlatched): a 12 m step back holds the state | PASS: 0.616 → 0.616 (this test found a bug, fixed in this phase: the state rose when receding) |
| Particles | Every particle has a letter home and a city-edge home | PASS: 42 000 / 42 000 / 42 000 (low tier) |
| Opening UI | Skip visible; district bar hidden | PASS |
| Handoff | Skip lands at the head of the boulevard, eye level, FOV 55–66° | PASS: z −61.9, y 1.68, FOV 58° |
| District bar | Four labels, bottom centre, no button backgrounds | PASS |
| Walk | Scroll forward and back, W key, drag to look, no head bob | PASS |
| Flights | Downtown 5.6 s, Residential 5.3 s, Museum 3.7 s, Projects 4.0 s | PASS: no geometry crossed (ray-cast along the path), acceleration and jerk within the ideal quintic |
| Flights | Arrival: walking again, bar shows the district | PASS (all four) |
| Flights | Escape interrupts; keys 1–4 select a district | PASS |
| Content | Index lists Javits as a professional project, no placeholders; panel labelled "approximate reconstruction", facts and sources; no personal contact details | PASS |
| Errors | No console errors, failed requests or HTTP errors | PASS |
| Reduced motion | Camera holds still within a composition; navigation is a cut | PASS |
| Mobile (iPhone 13 emulation) | Bar fits; portrait FOV 66°; navigation without errors | PASS |

**Film (separate browser test):** the film loads (16.0 s), plays when the visitor enters, drives the opening's clock,
and hands off on the dark to the typography with no flash (film layer hidden, typography at +0.6 s); no errors.

Not automated: audio (no audio device in the test browser; the graphite, dust and ambience routing was checked in
code, and the film's soundtrack in its waveform), and real autoplay behaviour on Safari and Chrome on devices.

## 3. Verification screenshots

All in `documentation/screenshots/phase-1-3/`. Where Phase 1.2 had the same view, a `_before_after` image places
Phase 1.2 (left) beside Phase 1.3 (right).

| # | File | What it verifies | Phase 1.2 pair |
|---|---|---|---|
| 01 | `film_A_first_line.jpg` | A: the first line on tracing paper (film still) | — (new) |
| 02 | `film_B_plan.jpg`, `film_B_intersection.jpg`, `film_B_tower_sketch.jpg` | B: the three 2-second drawing shots | — |
| 03 | `film_C_sketch_to_render.jpg`, `film_C_render.jpg` | C: the drawing becoming the tower at dusk | — |
| 04 | `04_identity.jpg` | D: P A R A L L A X and the statement | `01_intro_abstract` |
| 05 | `05_particle_dispersion.jpg` | E: the letters dispersing into dust | — |
| 06 | `06_particles_draw_the_city.jpg` | E: the dust drawing the city's edges | — |
| 07 | `07_revelation.jpg`, `07b_grand_view.jpg`, `07c_descent.jpg` | F: the wavefront and the sky rising; the composed wide view (about 45 % sky); the descent | `03_revelation` |
| 08 | `08_clouds.jpg` | The photographed sky and the low sun through the trees | — |
| 09 | `09_skyline.jpg` | The downtown skyline from the boulevard | `05_distant_skyline` |
| 10 | `10_hillside.jpg`, `10b_panorama.jpg` | Hillside house; the panorama over the city | `07_hillside`, `08_panorama` |
| 11 | `11_concrete.jpg` | Cast concrete after the correction (§3.2) | `09_concrete` |
| 12 | `12_landscape.jpg` | Planting along the boulevard | `10_landscape` |
| 13 | `13_public_space.jpg`, `13b_boulevard.jpg` | Plaza and water; the boulevard's travertine paving | `11_plaza`, `04_projects_boulevard` |
| 14 | `14_javits_sketch.jpg` | Javits as a graphite drawing | — |
| 15 | `15_javits_white_model.jpg`, `15b_javits_materializing.jpg` | White model; materials arriving | — |
| 16 | `16_javits_real.jpg` | Javits real | — |
| 17 | `17_javits_entrance.jpg` | The entrance cube and canopy (geometry unchanged) | `12_javits_entrance` |
| 18 | `18_navigation_flight.jpg`, `18b_navigation_approach.jpg`, `18c_navigation_arrival.jpg` | A flight to Downtown: take-off, approach, arrival (arrival captured by the functional suite at the low tier) | — |
| 19 | `19_museum.jpg` | The museum across the still water | `13_museum` |

Views 14–16 are taken from the entrance plaza with the state held by `materialize.force()`; in the walk the same
states follow from distance.

### 3.1 What the screenshots show

- **Better than Phase 1.2:** the evening is brighter and warmer, with real clouds (08, 09, 13b); the paving reads as
  stone slabs instead of a grey field (13b); the concrete no longer shows stains (11); the opening now tells one
  story from line to city (01–07), and the wide view gives the skyline presence (07b).
- **The sketch-to-reality states read clearly** (14–16): graphite lines, a white model, then glass and panels.
- **Still short of the target:**
  - Shaded concrete keeps a cool blue cast from the sky light (11).
  - The plaza in front of Javits is a large plain surface; the composition of 14–16 is mostly paving.
  - Downtown infill blocks are procedural grids, visible in 18b.
  - Middle-distance trees read as clusters; the hillside shrubs as dark dots (10, 19).
  - The particle drawing of the city (06) is faint at this exposure.
  - The 1280 × 720 software renders have no anti-aliasing beyond the tier's settings, so edges are harsher than on
    a GPU.

### 3.2 Corrected during verification

- **Cast concrete showed large blotches** on long walls (also present in Phase 1.2, more visible under the brighter
  light). Isolated by elimination (normal map, reflections, baked AO, shadows): the cause was the photographic
  albedo, whose stains are larger than its tile. Fix: contrast reduced toward the texture's mean, softer normal map,
  partial AO, a warm tint.
- **Javits sketch lines were nearly white** and vanished against the bright sky and pale paving. Now dark graphite.
- **Hysteresis raised the state** of an unlatched building when the visitor stepped back. Fixed and tested.
- **The opening's descent was abrupt** (peak 19.5 m/s²). Lengthened from 6.2 to 7.5 s (13.3 m/s²).

## 4. Performance

### 4.1 Per-frame cost (calls / triangles, every pass)

| Viewpoint | High | Medium | Low | Phase 1.2 medium |
|---|---|---|---|---|
| 04 Projects Boulevard | 1,193 / 8.96 M | 1,193 / 8.96 M | 582 / 2.94 M | 1,215 / 8.98 M |
| 05 Distant skyline | 858 / 6.92 M | 858 / 6.92 M | 417 / 2.35 M | 881 / 6.94 M |
| 06 Downtown street | 351 / 1.50 M | 351 / 1.51 M | 319 / 1.14 M | 355 / 1.39 M |
| 07 Hillside house | 1,057 / 4.42 M | 1,057 / 4.42 M | 408 / 1.73 M | 1,042 / 4.16 M |
| 07b Hillside road | 955 / 4.81 M | 955 / 4.84 M | 474 / 1.78 M | 941 / 4.77 M |
| 08 Panorama | 788 / 6.03 M | 788 / 6.05 M | 438 / 2.50 M | 775 / 6.01 M |
| 09 Concrete | 656 / 6.23 M | 656 / 6.30 M | 324 / 2.22 M | 656 / 6.28 M |
| 10 Landscape | 868 / 8.16 M | 868 / 8.19 M | 443 / 3.03 M | 866 / 8.16 M |
| 11 Plaza | 857 / 5.18 M | 857 / 5.21 M | 424 / 2.10 M | 850 / 5.13 M |
| 12 Javits entrance | 358 / 5.55 M | 358 / 5.56 M | 194 / 1.94 M | 358 / 5.56 M |
| 13 Museum | 806 / 3.63 M | 806 / 3.66 M | 400 / 1.26 M | 806 / 3.63 M |

The walking scene costs the same as Phase 1.2. The additions are per-pixel: the reveal block in every material
(a few instructions once the city is real), the 8k sky texture on the high tier (4k otherwise) and the sky grade.
Shader programs rose from 107 to 120–123 (patched variants). The opening adds one `Points` draw of 42 000–140 000
particles and, while the film plays, renders nothing.

### 4.2 Frame time and loading under SwiftShader

| | Phase 1.2 | Phase 1.3 |
|---|---|---|
| Boulevard, high / medium / low | 3,684 / 2,688 / 974 ms | 5,468 / 3,567 / 1,326 ms |
| Museum, high / medium / low | 1,705 / 1,282 / 535 ms | 1,917 / 1,329 / 562 ms |
| Load to first explorable frame, high / medium / low | 22.3 / 21.3 / 14.0 s | 44.9 / 37.6 / 25.9 s |

**These Phase 1.3 timings were taken while the film was rendering in Blender on three of the machine's four cores,**
so they overstate the cost; the geometry figures in §4.1 are not affected. Loading is longer also because of the
edge capture for the particles (one extra render and a CPU edge pass) and the sky texture. None of these numbers
predicts a real GPU.

### 4.3 Weight

| | Phase 1.2 | Phase 1.3 |
|---|---|---|
| Main JavaScript | 896 KB (244 KB gzip) | 927 KB (254 KB gzip) |
| Models (GLB) | 31 MB | 31 MB (unchanged) |
| Textures | 14 MB | 14 MB |
| Sky and light (`env/`) | 1.4 MB | 4.0 MB (8k and 4k sky JPEGs, 1k HDR; the Venice HDR stays for the offline tools) |
| Opening film (`media/`) | — | 17 MB on disk, of which a visitor downloads **one** file: 2.2 MB (VP9 WebM, 1080p), 11 MB (H.264 1080p, where WebM is unsupported) or 3.8 MB (H.264 720p, low tier and small screens) |
| Whole `dist/` | 47 MB | 66 MB (CNAME present) |

The film starts downloading behind the entry screen; if it is not ready to play through within 9 s, the opening
starts at the typography without it.

## 5. Quality gate — honest assessment

| Question | Answer |
|---|---|
| Is the opening an architectural idea rather than an effect? | Yes in structure: every stage is drawn from the project's own geometry (the tower's edges in the film, the city's edges for the dust, Javits's own feature edges for its drawing). |
| Does it reach photographic quality? | The film's paper shots do (Cycles, real lens, light and paper). The real-time city does not yet: downtown infill façades are procedural, the middle distance is hazy, trees in the middle distance read as clusters. |
| Is the hand there? | No (§0). |
| Is the evening brighter and the sky real? | Yes: photographed clouds, low sun, warmer and brighter than Phase 1.2. |
| Is functionality confused with quality? | The tests prove the engine and the navigation behave; they do not prove beauty. The screenshots in §3 are the evidence for quality, and §3.1 lists what still falls short. |

## 6. Limitations

1. No hand in shot A (production document §9).
2. No people.
3. The two-skyscraper reference and the GIFs were not attached to this session; no side-by-side comparison with them.
4. Software rendering only; no real GPU, phone or Safari test. Autoplay with sound depends on the browser.
5. Downtown infill and distant fabric remain procedural.
6. The film is 1080p at 24 fps; 4K was not rendered (render budget on four CPU cores).

## 7. Recommended next steps

1. Film the hand to the specification in the production document §9.2 (one short session), or approve a paid
   footage licence; either replaces shots A–B without other changes.
2. Approve a source for realistic people.
3. Measure on the owner's own devices with `?stats`, then fix the tiers.
4. Register more buildings with the sketch-to-reality engine as they are modelled (one line each).
