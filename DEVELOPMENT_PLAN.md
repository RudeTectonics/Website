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
| Geometry | **Procedural, data-driven generators** now, with **GLB/GLTF** models slotting in per project later | No external assets yet. Generators keep the language coherent. GLB replaces a generator just by setting `model` on a project |
| Textures | **Procedural canvas textures** (albedo, roughness, normal, emissive) generated at load | Zero download, no licensing questions, crisp at any scale. Photographic scans can replace them later (see the asset register) |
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
config/                 experience.ts (site constants, timings) · environment.ts (the dusk: every light and atmosphere
                        parameter by solar elevation; the journey) · quality.ts (tiers + adaptive resolution)
core/                   Experience.ts (state machine, loop) · Pipeline.ts (renderer, composer, grade) · math.ts · events.ts
lighting/               solar.ts (sun position, sundial geometry) · TimeOfDay.ts (dusk sky, sun/afterglow, HDRI IBL, fog)
materials/              textures.ts (procedural maps) · library.ts (shared PBR materials, interior levels) · uv.ts ·
                        surface.ts (shader layers: macro variation, interior-mapped glazing)
architecture/           kit.ts (merged-geometry builder) · generators/* (one file per family) · registry.ts
city/                   masterplan.ts (axis, chapters, parcels, routes) · City.ts · landscape.ts (grown trees, planting) ·
                        people.ts (articulated figures) · wireframe.ts (opening's drawn city) · streetlights.ts ·
                        context.ts (distant skyline, mountains) · signage.ts
camera/                 Route.ts · CameraRig.ts (follow, look, transit) · Input.ts · OpeningSequence.ts
content/                projects.ts (all project data and registration) · portfolio.json (normalised portfolio registry)
                        · narration.ts (owner-supplied cues; empty)
museum/                 collections.ts (galleries model) · installations/cube.ts (reserved framework)
audio/                  AudioEngine.ts (buses, zones, narration, captions) · synth.ts (procedural sound)
ui/                     Shell.ts and components · styles.css
```

**Data flow.** `masterplan` defines the space, `projects` fill the parcels, `registry` turns a project into geometry
(a generator or a GLB), and `City` assembles everything. `CameraRig` walks the routes. Route progress drives
the solar elevation (`config/environment.ts` → `TimeOfDay`), the audio zones and the UI chapter.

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

`boot → entry (choose sound) → opening (≈42 s, skippable) → explore ⇄ (panel | index | settings | transit)`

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
| **1.1 Visual engine refactor, cinematic opening, Javits pilot** | One dusk (sunset → blue hour) with HDRI light; interior-mapped glazing; Salk concrete and macro variation; grown trees and designed planting; articulated people; new opening (states A–E); portfolio registry (20 projects); data-driven registration; Javits Center reconstruction with exterior, atrium and rooftop | **Built, awaiting review (see `PROJECT_STATUS.md`, `PHASE_1_1_TEST_REPORT.md`)** |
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

Debug URL parameters (development aid, harmless in production): `?skip` (skip the intro), `?at=0.62`
(boulevard progress), `?quality=low|medium|high`, `?hour=17.5` (force the solar hour), `?nohud`.
