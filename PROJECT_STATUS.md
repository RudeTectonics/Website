# PARALLAX — Project Status

**Phase 1.1: visual engine refactor, new opening and the Javits Center pilot. Built on the development branch, not
deployed.**

| | |
|---|---|
| Development branch | `claude/gracious-bell-8w3rmi` (Phase 1 and Phase 1.1 commits) |
| Production branch | `main`, **unchanged** (still at `5b14e38 Update CNAME`) |
| Live site (parallaxla.com) | **Unchanged.** It still serves the original root `index.html`. Nothing has been published. |
| `CNAME` | Unchanged at the repository root (`parallaxla.com`). The build copies it into `dist/CNAME` and fails if it is missing. |
| DNS, GitHub Pages settings, deployment workflows | Not touched; the deploy template stays inactive |
| Last updated | December 2026 |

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
