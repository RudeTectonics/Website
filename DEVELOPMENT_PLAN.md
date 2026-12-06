# PARALLAX LA — Development Plan

The living technical plan. Read it together with `DESIGN_BIBLE.md` (creative direction), `ASSET_REGISTER.md`
(assets needed) and `PROJECT_STATUS.md` (what is done).

---

## 1. Repository and deployment safety

| Item | Finding (Phase 1 review, 2026-12-05) | Rule |
|---|---|---|
| Production branch | `main` (repository default) | Never merge or push to it without the owner's approval |
| Live content | `index.html` (the text "hello"), `CNAME`, `README.md` | Preserved byte-for-byte at the repository root |
| Custom domain | `CNAME` = `parallaxla.com` | Never edited or deleted. The build copies it into `dist/` |
| GitHub Pages | Enabled (`has_pages: true`). The source settings could not be read from the dev environment (that API path is blocked), but the history points to *deploy from branch `main`, root* | Do not change Pages settings without approval |
| Development branch | `claude/gracious-bell-8w3rmi` | All Phase 1 work goes here |

**Why the app lives in `app/` and not at the root.** If this branch were ever merged by accident, a legacy
"deploy from `main` root" Pages site would keep serving the untouched root `index.html` instead of a broken
source-only page. Production deployment is a separate, deliberate step (§7).

## 2. Technology decisions

| Decision | Choice | Reason |
|---|---|---|
| Rendering | **Three.js r187** (WebGL 2) | Mature, no runtime fees, full control over a cinematic pipeline, GLTF support, works on static hosting |
| Language | **TypeScript** (strict) | Long-lived codebase that future agents extend safely |
| Build | **Vite 8** | Fast, static output, relative base `./` so `dist/` runs from any static host or sub-path |
| UI framework | **None (vanilla DOM + CSS)** | The interface is nearly invisible: a few overlays. React or R3F would add weight and a second render loop with nothing gained for Phase 1. R3F stays an option if interiors grow complex |
| Geometry | **Phase 1.2: Blender (bpy) scripts → glTF** (`tools/blender/`), meshopt-compressed, `PX_<role>` materials, Cycles-baked AO. The ordinary city and the terrain stay procedural | Architecture as real geometry (joints, reveals, mullions) that can be reviewed and rebuilt from code; no paid tools |
| Textures | **Phase 1.2: photographic CC0 PBR sets** (Poly Haven, ambientCG), 1K JPEG, in metres; procedural façade maps for the ordinary city | Realism; redistributable. KTX2/Basis not yet (encoder unavailable in the build environment) |
| Vegetation | CC0 Poly Haven plants → LOD0/LOD1/8-view impostor, instanced, wind in the vertex shader | Real plants at a web budget |
| Terrain | Deterministic height function, 500 m tiles streamed at three levels of detail, photographic splat | Metropolitan scale with hills and mountains, no download |
| WebGPU | **Evaluated, not adopted** in Phase 1.2: WebGL 2 stays the renderer | `three/webgpu` would require porting every custom shader chunk (`onBeforeCompile`) to TSL, and support is still uneven across browsers and mobile GPUs; nothing visible in this phase needs it. Revisit when the shader layer is rewritten |
| Sky and light | Preetham `Sky`, astronomical sun, PMREM environment regenerated as the sun moves | Correct, coherent light on every material |
| Water | `three/examples` `Water` (planar reflection) on medium and high quality, glossy env-mapped fallback on low | Real reflections of the museum at night |
| Post | MSAA HDR render target → Unreal bloom → OutputPass (ACES) → film grade (vignette, grain, fades) | Cinematic but restrained |
| Audio | **Web Audio, procedurally synthesised** (wind, water, city, drone and bell pads, reverb) | Placeholder-free atmosphere without licensing, and fully mixable. Owner recordings slot into the same buses |
| Fonts | `@fontsource` Jost and Cormorant Garamond, bundled | No third-party requests at runtime |
| Hosting | Static `dist/` (GitHub Pages) | Owner requirement |

No paid services, API keys or servers are used.

## 3. Source architecture (`app/src/`)

```
main.ts                 bootstrap: capability check → UI shell → Experience (or the accessible fallback)
config/                 experience.ts · environment.ts (the dusk by solar elevation) · quality.ts (tiers, adaptive resolution)
core/                   Experience.ts (state machine, loop, navigation, dusk by district) · Pipeline.ts · math.ts
lighting/               solar.ts · TimeOfDay.ts (dusk sky, sun/afterglow, HDRI IBL, fog, shadows)
materials/              textures.ts (procedural maps) · library.ts · uv.ts · surface.ts (macro variation, interior glazing)
world/   (Phase 1.2)    heightfield.ts (terrain height, house platforms, road benches, obstacles for flights) ·
                        Terrain.ts (streamed tiles) · assets.ts (GLB loading, dequantisation, role materials, AO) ·
                        materials.ts (role materials from the PBR sets) · textures.ts (PBR set loader) ·
                        Boulevard.ts · Downtown.ts · Hillside.ts · fabric.ts (the ordinary city) ·
                        Vegetation.ts (LOD + impostor instancing, wind) · planting.ts
architecture/           kit.ts (merged-geometry builder) · generators/museum.ts (in use) · other generators (fallback)
city/                   masterplan.ts (districts, routes, parcels, chapters) · routePath.ts (the one route geometry: camera, grading, road) · City.ts (assembly) · streetlights.ts · signage.ts
camera/                 Route.ts (arc-length routes) · Flight.ts (planned flights) · CameraRig.ts · Input.ts ·
                        Intro.ts (Phase 1.3 opening D–F: identity, particles, revelation, descent)
fx/      (Phase 1.3)    Materialize.ts (reveal layer in every material, sketch lines, sketch-to-reality controller) ·
                        ParticleField.ts (GPU particle field, seven states) · EdgeCapture.ts (the city's lines as
                        particle targets)
content/                projects.ts · destinations.ts (navigation registry) · portfolio.json · narration.ts (empty)
museum/                 collections.ts · installations/cube.ts (reserved)
audio/                  AudioEngine.ts · synth.ts
ui/                     Shell.ts (HUD, district bar, panels, index, text edition) · Film.ts (opening film player) · styles.css
tools/blender/          offline asset scripts (see its README) · tools/assets/ (CC0 downloaders, sky encoder)
tools/cinematic/        (Phase 1.3) offline drawing film: Blender Cycles + numpy + ffmpeg (see its README)
```

**Data flow.** `masterplan` defines the districts, routes and parcels; `heightfield` the ground; `projects` fill the
parcels (a GLB, or a generator); `destinations` lists where the interface can take the visitor; `City` assembles
the world and streams the terrain. `CameraRig` walks the routes and plans flights (`Flight`) over the obstacle height
field. Position drives the solar elevation (`config/environment.ts` → `TimeOfDay`), the audio zones and the UI.

**Expansion paths (no restructuring needed):**
- *New project*: add an entry to `content/projects.ts`. A professional project also needs a `portfolio.json`
  record, viewpoints and a disclosure; follow `ARCHITECTURAL_MODELING_STANDARD.md`.
- *New typology*: add a generator in `architecture/generators/` and register it.
- *New neighbourhood*: add a route and parcels to `masterplan.ts`. Side streets are generic.
- *Real model*: set `model: 'models/<name>.glb'`. The model is lazy-loaded by distance, and the generator stays as a
  stand-in while it loads.
- *Museum collections and interiors*: `museum/collections.ts` models galleries and works. Interiors arrive in Phase 3
  as separately code-split scenes.

## 4. Experience state machine

`boot → entry (choose sound) → opening (film 16 s + real time 20.5 s, skippable) → explore ⇄ (panel | index | settings | transit)`

- **Explore**: the camera follows a route at progress *s* with a critically damped spring (natural acceleration).
  Input changes the target *s*. Look offsets ease back toward the path direction only while the visitor moves.
- **Transit**: a smooth eased flight between two camera poses (project approach, index jump, side-street entry and
  return). With reduced motion it becomes a cross-fade cut.
- **Time**: boulevard progress maps to solar phase (sunrise = 0, sunset = 1). Side streets inherit the phase at their
  junction.

## 5. Quality and accessibility strategy

- **Tiers** (`low`, `medium`, `high`) are chosen from the device class and GPU, and can be overridden in Settings or
  with `?quality=`. They control pixel ratio, shadow-map size, MSAA, water reflections, bloom, vegetation and figure
  counts.
- **Adaptive resolution** scales the render resolution between 60 % and 100 % of the tier target from the measured
  frame time.
- **Progressive loading.** The core city builds behind the entry screen, the museum precinct and distant context build
  in a second pass, and GLB models (future) load lazily by distance.
- **Reduced motion** follows `prefers-reduced-motion` and can be toggled. It removes camera bob, idle drift and grain,
  and replaces flights with fades.
- **Keyboard**: every function has a key. Labels and controls are real buttons, there is a visible focus ring, Escape
  closes overlays, and changes of chapter are announced in an `aria-live` region.
- **Fallback.** Without WebGL 2, or on a fatal error, an accessible text edition of the city (chapters and projects)
  is shown. It is always available from the Index.

## 6. Phases

| Phase | Scope | State |
|---|---|---|
| 1. Foundation and cinematic prototype | Architecture, opening sequence, Meridian Wall, True North and sundial, camera, boulevard, representative buildings, controls, the morning-to-night light, museum exterior, identity and UI | Complete; reviewed by the architect |
| 1.1 Visual engine refactor, cinematic opening, Javits pilot | One dusk (sunset → blue hour) with HDRI light; interior-mapped glazing; Salk concrete and macro variation; grown trees and designed planting; articulated people; new opening (states A–E); portfolio registry (20 projects); data-driven registration; Javits Center reconstruction with exterior, atrium and rooftop | Built; superseded by 1.2 |
| 1.2 World engine, master plan, cinematic navigation | Metropolitan master plan (Projects Boulevard, Downtown, Hillside, Museum); terrain; Blender asset pipeline; photographic materials; CC0 vegetation; new five-sequence opening; flights and the district bar; Javits entrance corrected; placeholders and procedural people removed | Built; superseded by 1.3 |
| **1.3 Imagination to reality** | Drawing film (Blender Cycles, no hand); particle typography that draws the city; sketch-to-reality engine (Javits first); photographed permanent sunset; calmer concrete, travertine paving; production document `PHASE_1_3_PRODUCTION.md` | **Built, awaiting review (see `PHASE_1_3_TEST_REPORT.md`)** |
| 2. Project integration | The remaining 19 portfolio projects (after the architect approves the registry and supplies models or imagery), real projects replace placeholders, project experiences, richer signage, expand neighbourhoods, material realism (scanned textures) | Planned |
| 3. Museum and art | Museum interiors (code-split scene), gallery navigation, artwork integration, experimental installations | Planned |
| 4. Advanced immersion | Owner narration, sound design with recorded stems, interactive interiors, more transitions | Planned |
| 5. AI integration | Controlled generation workflow (draft → review → approve), new neighbourhoods, personalised Cube | Planned. **Needs server-side design (§8)** |

## 7. Deployment (requires owner approval, not done)

`npm run build` produces `dist/` with `index.html`, hashed assets and **`CNAME` copied from the root**.

Recommended production path: **GitHub Actions → Pages** using a workflow like
`documentation/deploy/pages-workflow.yml.template` (left inactive on purpose). Switching the Pages source from
"branch" to "GitHub Actions" is a settings change that **needs the owner's approval**. Alternative with no settings
change: commit the contents of `dist/` to the root of `main` at release time. This also needs approval and is less
clean.

## 8. Future server-side needs (identified, not built)

- **The Cube personalisation** (Phase 5): consented visitor input → AI generation of imagery, sound and text. This
  needs a server or edge function to hold API keys (never in the client), a privacy notice, explicit consent, data
  minimisation and deletion.
- **AI content workflow**: generation jobs and a review queue. It can stay offline (agents open pull requests with
  `status: "draft"` content, and the owner approves by merging) until a CMS is justified.
- **Analytics**, if ever wanted: privacy-respecting and cookie-free, with owner approval.

## 9. Dependencies

Runtime: `three` 0.187.0, `@fontsource/jost`, `@fontsource/cormorant-garamond`.
Development: `vite`, `typescript`, `@types/three`. QA uses the Playwright and Chromium already present in the
development container (not a project dependency).

## 10. Developer commands

```bash
npm install
npm run dev        # local dev server (http://localhost:5173)
npm run build      # typecheck + production build to dist/
npm run preview    # serve dist/
```

Asset rebuilds (offline; see `tools/blender/README.md`): `python tools/blender/meridian_court.py`, `javits.py`,
`towers.py`, `residences.py`, `vegetation.py`, `python3 tools/assets/fetch_textures.py`.

Debug URL parameters (development aid, harmless in production): `?skip` (skip the intro), `?autoplay`, `?at=0.62`
(boulevard progress), `?quality=low|medium|high`, `?hour=17.5` (force the solar hour), `?nohud`.
