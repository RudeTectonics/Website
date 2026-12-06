# PARALLAX — Project Status

**Phase 1.3: imagination to reality — a drawing film, particle typography that draws the city, the
sketch-to-reality engine (Javits first) and a photographed permanent sunset. Built on the development branch, not
deployed. See `PHASE_1_3_TEST_REPORT.md` and `PHASE_1_3_PRODUCTION.md`.**

| | |
|---|---|
| Development branch | `claude/gracious-bell-8w3rmi` (Phase 1 to 1.3 commits) |
| Production branch | `main`, **unchanged** (still at `5b14e38 Update CNAME`) |
| Live site (parallaxla.com) | **Unchanged.** It still serves the original root `index.html`. Nothing has been published. |
| `CNAME` | Unchanged at the repository root (`parallaxla.com`). The build copies it into `dist/CNAME` and fails if it is missing. |
| DNS, GitHub Pages settings, deployment workflows | Not touched; the deploy template stays inactive |
| Last updated | December 2026 |

## Current direction (December 2026)

Development of the procedural real-time city stays **suspended**. The master cinematic directive replaces the
opening: one shared master scene in Blender (`tools/master/`), one recorded entrance camera, and a film that runs
from a pencil line on a sketchbook page to the rendered city and hands over to the interactive camera with no
jump. See `PHOTOREAL_PIPELINE_FEASIBILITY.md` for the pipeline choice.

**Done (proof of concept, low resolution, CPU only, nothing deployed):**

- Master scene of the arrival plaza: the meridian wall (board-formed panels and tie holes), pool, sundial with its
  gnomon at 34.05°, three glass buildings, the distant city, CC0 planting, the sunset HDRI and sun lamp.
  `tools/master/master_scene.py`, camera in `tools/master/entrance_camera.json`.
- The drawing computed from that scene through that camera (visible edges, construction lines, formwork, hatching,
  notes). `tools/master/drawing.py`.
- Shot 07, the sketchbook: the pencil draws the wall's top edge and the camera ends square to the page, which is
  then exactly the entrance frame (0 px offset).
- Shots 08–12: inside the drawing, the seven stages to the Cycles frame, the quote once, the hold. The film is
  `lab/handoff/assets/poc.mp4`; stills in `documentation/screenshots/master-poc/`.
- The interactive handoff lab (`npm run lab`, never part of the production build): measured continuity in
  `documentation/master/HANDOFF_TEST.md`.
- Storyboard and production plan, the method study for the architect and the café, costs and GPU scripts:
  `documentation/master/`, `tools/master/runpod/`.

**Waiting for you:** the method for the architect and the hand (and approval of any spend), approval of the
drawing and transformation direction, whether narration exists, and authorisation of a GPU rental for final
renders. No paid service has been used.

## Phase 1.3 summary

| Workstream | State |
|---|---|
| Opening film (A–C) | Built offline with Blender Cycles (`tools/cinematic/`): first line on tracing paper, three 2-second drawing shots, the tower sketch becoming its dusk render, a fall to the handoff colour. **No hand**: a procedural hand is forbidden and a real one could not be filmed, licensed or rendered here; the shots are framed on the graphite point. Filming specification in `PHASE_1_3_PRODUCTION.md` §9.2 |
| Identity and particles (D–E) | P A R A L L A X and the statement, fragmenting into graphite dust (GPU, 42k–140k particles) that travels to the city's own edges and draws it |
| Revelation (F) | A wavefront turns the drawing into white model, materials and light; the sky rises from the dark; the wide view (FOV 44°, about 45 % sky) descends to eye level in 7.5 s |
| Sketch to reality | Data-driven engine: drawing, white model, materialising, real; departure latch, hysteresis, rate limit, reset on replay; independent of asset loading. Javits registered (geometry unchanged) |
| Atmosphere | Photographed CC0 sky (Poly Haven, Industrial Sunset), graded in the shader; sun held at 3–4° (permanent sunset), brighter than Phase 1.2; directional fog |
| Materials | Calm cast concrete (stain blotches removed), travertine paving in running bond, darker ordinary city |
| People | Still removed (no realistic source approved) |
| Audio | Film soundtrack synthesised from the stroke timeline; graphite dust in the real-time opening; city ambience. No narration written. Sound only after the visitor chooses it |
| Tests | `PHASE_1_3_TEST_REPORT.md`: functional suite, verification screenshots with Phase 1.2 comparisons, performance at three tiers |

### How to preview Phase 1.3

`npm install` then `npm run dev`. A private browser preview was supplied in the conversation. It is not a
publication of the site. It ships the H.264 film only, decoded in the page because the preview host serves no
binary files.

### Phase 1.3 known issues

1. The hand is absent (see above).
2. The two-skyscraper reference and the GIFs mentioned in the directive were not attached, so no comparison with them
   was possible.
3. Downtown infill façades remain procedural; distant fabric reads hazy.
4. All performance figures come from software rendering; real GPUs and phones are unverified.

## Phase 1.2 summary

| Workstream | State |
|---|---|
| Pipeline | Done: Blender (`bpy`) scripts in `tools/blender/` author the architecture and convert vegetation; Cycles bakes ambient occlusion; GLB with meshopt compression; 15 CC0 PBR texture sets and 17 CC0 Poly Haven plants and rocks, every one listed with author and source in `ASSET_REGISTER.md` §2.2. KTX2 not used (encoder unavailable). WebGPU evaluated and **not adopted** (`DEVELOPMENT_PLAN.md`) |
| Master plan | Done: A Projects Boulevard (first after the opening; Javits; reserved sites, no invented buildings), B Downtown (twelve Blender towers, navigable street), C Hillside Residential (east of the opening's view; six terraced houses in a 30° slope; mountains), D Museum (the culmination across still water). `DESIGN_BIBLE.md` Part IV |
| Dusk | Done: permanent dusk, deep blue zenith, amber horizon, graded with solar elevation along the walk |
| Opening | Done: five sequences (Abstraction, Suspense, Threshold, Revelation, Handoff), 52 s, one arc-length camera spline with a monotone distance profile. It hands over exactly to the walking pose. Skip, replay and reduced-motion stills. No narration written |
| Navigation | Done: permanent district bar (PROJECTS / DOWNTOWN / RESIDENTIAL / MUSEUM) at the bottom centre. Flights of 3–6 s plan around terrain and buildings and can be interrupted (Escape, or choosing another destination, which arrives through a short fade). Cuts in reduced motion. Keys 1–4. Destination registry in `app/src/content/destinations.ts` |
| Materials | Done: board-formed concrete with joints, tie holes and reveals as geometry; scanned stone, timber, metals; interior-mapped and clear glass; water with planar reflection |
| Landscape | Done: CC0 trees with LOD, impostors, instancing and wind; hill palette of pines and chaparral; rocks |
| People | **Removed.** The procedural figures lowered every view. Realistic people need an approved CC0 or paid source (`ASSET_REGISTER.md` §3) |
| Javits | Entrance corrected: the glass cube moved to the south end of the 11th Avenue frontage; assumptions tabled in `ARCHITECTURAL_MODELING_STANDARD.md` §6 |
| Tests | `PHASE_1_2_TEST_REPORT.md`: 14 viewpoints with before/after pairs, functional suite, per-pass performance at two tiers, limitations, alternative workflow |

### How to preview Phase 1.2

```bash
npm install
npm run dev
```

The binary assets are in `app/public/` and are rebuilt with the scripts listed in `tools/blender/README.md`. A
private browser preview link was supplied in the conversation; it is not a publication of the site.

### Phase 1.2 known issues

1. The visual target (photography-grade archviz) is not reached: procedural infill façades downtown, large plain
   paving, middle-distance trees that read as card clusters, no people. See the test report §5 and §7 for the
   recommended offline-render route.
2. Heavy first load: about 47 MB of models and textures, all loaded up front; per-district streaming is designed,
   not built.
3. All measurements are from software rendering; real devices are unverified.

### Awaiting the architect's approval

- The quality route for the next phase (test report §7: offline renders, Gaussian splats, or paid pixel streaming).
- A source for realistic people (CC0 MakeHuman-based or a paid scanned library).
- Everything still listed under Phase 1.1 below (portfolio records, project order, Javits imagery, narration).

## Phase 1.1 summary

| Workstream | State |
|---|---|
| A. Repository audit, reference analysis, project inventory | Done: `VISUAL_REFERENCE_MATRIX.md`, `PROJECT_INVENTORY.md`, `app/src/content/portfolio.json` (20 records from the architect's Project List and Portfolio; nothing invented; discrepancies recorded) |
| B. Unified sunset → blue-hour environment | Done. One configuration (`app/src/config/environment.ts`): the walk runs from about 5.5° solar elevation at the Meridian Wall to about −7° (blue hour, never full night) at the Museum. CC0 HDRI image-based light, authored dusk sky with drifting cloud, warm 2700–3500 K interiors |
| B. Materials | Done: macro-variation against tiling on every large surface; interior-mapped rooms behind glazing (ceilings, back walls, light fittings, tenancy-zoned occupancy) instead of flat lit panels |
| C. Landscape | Done: recursively grown trees (canopy, pine, olive, maple; spindle cypress), three variants per species, wind; grasses and shrubs in designed beds |
| C. People | **Improved, not photoreal.** Articulated procedural figures (walking, standing, seated, in groups) replace the capsules. Licensed photoreal people were not available without a paid library; see `ASSET_REGISTER.md` §3.1 |
| C. Water and atmosphere | Done: calmer planar reflections, exponential fog graded with the sky, stars appearing in blue hour |
| D. New opening (about 31 s, states A–E) | Done: the slit in darkness → the city drawn in lines of light from the slit → the sundial and the Threshold → release to the boulevard at dusk → PARALLAX title and handoff. Skip (button, Space or Enter), reduced-motion version, deterministic timing |
| E. Javits Center pilot | Done as an **approximate reconstruction**: exterior, atrium (simplified), rooftop (simplified); info panel with sourced facts, contributions as a team member, project team, sources. See `ARCHITECTURAL_MODELING_STANDARD.md` §6 |
| E. Data-driven registration | Done: a project is registered in `app/src/content/projects.ts` (parcel, reserve, viewpoints, disclosure, portfolio record) without engine changes |
| F. Tests, measurements, documents | Done: `PHASE_1_1_TEST_REPORT.md`, before/after screenshots in `documentation/screenshots/phase-1-1/` |

Superseded from Phase 1: the morning-to-night progression, the 48 s sunrise orbit, the Hall Study and Drum Study
placeholders (their site is now the Javits Center). `DESIGN_BIBLE.md` Part III records the new rules.

### How to preview Phase 1.1

```bash
npm install
npm run dev
```

New debug parameter: `?elev=2` fixes the solar elevation in degrees (−7.5 to 60) instead of following the walk.
The others are listed in §2 below. A private browser preview link was supplied in the conversation; it is not a
publication of the site.

### Awaiting the architect's approval before any publication

- The 20 portfolio records and the Javits text: facts, the wording of contributions, the project team list.
- Which projects to model next, and in what order (`PROJECT_INVENTORY.md` proposes one).
- Photographs and drawings for the Javits panel (none is shown until approved and licensed).
- A licensed scanned-people library, if photoreal figures are wanted (paid; needs approval).
- Narration (none written).

### Phase 1.1 known issues

1. The boulevard at sunset is in the shade of the western blocks and reads dim on the first approach; the sunlit
   faces are on the far sides of the buildings.
2. Javits: the exhibition halls, ballroom and meeting rooms are not modelled; the atrium and the roof are
   simplified and labelled so. Heights and spans are estimated.
3. People are articulated but not photoreal (no faces, simple clothing).
4. Performance on a real GPU, Safari, real touch devices and screen readers is unverified (see the test report).

---

# Phase 1 record (December 2026)

## 1. What Phase 1 delivered

| Area | State |
|---|---|
| Technical architecture (Three.js r187, TypeScript, Vite, static output for GitHub Pages) | Done |
| Opening sequence: darkness, sunrise through the wall's slit, orbit around the wall and sundial, title, handoff to walking (about 48 s, skippable) | Done |
| The Meridian Wall (54 m board-formed concrete, 18 cm E–W slit) and the astronomical sundial (latitude 34.05° N) | Done |
| The Threshold (paired monoliths) | Done |
| The boulevard, about 1.06 km due north along True North: Skyline, Arcade, Forum, Garden, Museum, plus the Residential Lane | Done (placeholder architecture) |
| Representative buildings: 18 placeholder studies, generated from a shared kit and material palette | Done, every one labelled "Placeholder study" |
| Movement: scroll or swipe to walk, drag to look, WASD and arrow keys, run, journey slider, travel to any chapter or project, focus view | Done |
| Time of day tied to the walk: sunrise at the wall, noon in the Forum, sunset in the Garden, night at the Museum (computed sun for the equinox in Los Angeles; moon and stars at night) | Done |
| Museum exterior at night (reflecting pools, lit cut, cube lantern) | Done. Interior is Phase 3. |
| Visual identity and UI: monochrome, Jost and Cormorant Garamond, entry, HUD, labels, project panel, index, settings, text edition | Done |
| Procedural soundscape (wind, city, water, drone, bells) with ambience, music and narration buses, captions | Done. **Narration is not supplied** (no narration was invented). |
| Accessibility: keyboard operation, focus management, reduced motion, captions, text edition, no-WebGL fallback, 44 px targets | Done (see §3 for what was tested) |
| Quality tiers (low, medium, high), adaptive resolution | Done |
| Documents: DESIGN_BIBLE.md, DEVELOPMENT_PLAN.md, ASSET_REGISTER.md, PROJECT_STATUS.md, inactive deploy template | Done |

## 2. How to preview

```bash
npm install
npm run dev       # http://localhost:5173
```

```bash
npm run build && npm run preview
```

Debug parameters (append to the URL): `?skip` skips the opening; `?at=0.5` starts halfway along the
boulevard; `?hour=18.5` fixes the solar time; `?quality=low|medium|high`; `?nohud`; `?stats` shows FPS and
draw calls; `?autoplay` enters without the welcome screen.

## 3. Verification: what was actually tested

All testing was automated, in headless Chromium with **SwiftShader software rendering** in the cloud
development container. No real GPU and no physical device were available.

| Check | Result |
|---|---|
| `npm run build` (TypeScript strict typecheck, then Vite production build) | Pass, no errors |
| `dist/CNAME` present and identical to the root `CNAME` | Pass |
| Root `index.html` and `CNAME` on the development branch; the `main` branch itself | Unchanged (verified with git). Only `README.md` gained a section on the development branch. |
| Console errors and warnings, failed requests, HTTP 4xx/5xx: full opening, tour of all 7 chapters, UI flows, desktop and mobile | None |
| Opening sequence frames at 2, 6, 7, 10, 12, 14, 18, 20, 30 and 40 s | Renders as designed: darkness, slit of light, reveal, title |
| Each chapter at its solar time (07:05 Meridian → 20:07 Museum night), on the low and medium tiers | Renders. Screenshots were reviewed. |
| Entry screen → enter with sound (Web Audio context reaches `running`) → skip with Space | Pass |
| Walk with the W key, the mouse wheel and drag-to-look | Pass (wheel direction corrected during QA) |
| Labels → project panel (shows "Placeholder study" and "To be supplied" fields) | Pass |
| Index (I key) with keyboard Tab order; settings (sliders, switches, quality); Esc closes | Pass |
| Text edition through the skip link | Pass |
| WebGL unavailable: falls back to the text edition with an explanatory note | Pass |
| Mobile layout (iPhone 13 viewport emulation, 390 × 664): entry, HUD, labels, bottom-sheet panel, index, settings | Pass (visual review) |
| Links | The only link is the in-page `#text-edition` skip link. No broken links. |
| Bundle | 780 KB JS (207 KB gzip) + 13 KB lazily loaded GLTF loader + about 224 KB of self-hosted fonts. `dist/` is 1.4 MB in total. No other network requests. |

## 4. Not verified yet (needs a real device or human review)

- **Real-GPU performance.** The SwiftShader frame rates are not meaningful. Target: 60 fps on the medium tier for a
  recent laptop, 30 fps on the low tier for a recent phone. Check with `?stats`.
- **Safari (macOS and iOS) and Firefox.** Only Chromium was tested. iOS Safari audio unlock and WebGL2 behaviour
  especially need a check on a real device.
- **Real touch input** (only emulated), trackpad inertia, and gamepad (not supported).
- **Screen readers** (VoiceOver, NVDA): the structure and labels are in place, but they were not tested with
  assistive technology.
- **Listening.** The soundscape runs without errors, but the mix, levels and character need a human ear.
- **Long sessions** (memory over time).

## 5. Known issues and limitations

1. Concrete and stone textures repeat visibly on very large façades (most noticeable on the museum at night).
   This needs macro-variation or supplied photographic textures.
2. The trees are stylised clusters. They read well at a distance but look soft up close.
3. The figures are deliberately abstract capsules with no faces or detail.
4. The low tier has no planar water reflections, so night water uses a faint warm sheen instead.
5. The causeway to the museum reads as a dark path at night (dark granite under moonlight). This is
   intentional for now and open to review.
6. The museum interior, galleries and the Cube are data models and interfaces only (Phases 3 and 5).
7. All 18 buildings are placeholder studies. Replacing them with the architect's projects is the main content task.

## 6. Waiting on the architect

- Opening narration (audio and transcript with cue times)
- Real projects: models, imagery, drawings and text for each project, and which placeholder each one replaces
- Review of the city framework: the wall, the threshold, the museum shell, the chapter order and the time-of-day mapping
- **Deployment approval** (see §7)

## 7. Deployment (not done; requires explicit approval)

The live site keeps serving the original page until you decide otherwise. When you are ready:

1. Review the prototype from the development branch (§2).
2. Approve publishing.
3. Approve the one GitHub Pages settings change: **Source → GitHub Actions**. Then the template at
   `documentation/deploy/pages-workflow.yml.template` can be activated through a reviewed pull request into `main`.
   DNS does not change. The `CNAME` file travels with the build.

## 8. Next steps (proposed)

1. Real-device performance pass, plus fixes for Safari and iOS.
2. Texture macro-variation; richer close-range foliage.
3. Phase 2: replace placeholders with supplied projects (GLB pipeline ready), project detail views and approaches.
4. Phase 3: museum interior and galleries.
