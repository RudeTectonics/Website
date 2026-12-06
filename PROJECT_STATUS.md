# PARALLAX — Project Status

**Phase 1: cinematic architectural prototype. Built on the development branch, not deployed.**

| | |
|---|---|
| Development branch | `claude/gracious-bell-8w3rmi` |
| Production branch | `main`, **unchanged** (still at `5b14e38 Update CNAME`) |
| Live site (parallaxla.com) | **Unchanged.** It still serves the original root `index.html`. Nothing has been published. |
| `CNAME` | Unchanged at the repository root (`parallaxla.com`). The build copies it into `dist/CNAME` and fails if it is missing. |
| DNS, GitHub Pages settings | Not touched |
| Last updated | December 2026 |

## 1. What Phase 1 delivers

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
