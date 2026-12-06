# PARALLAX — Phase 1.1 Test Report

What was tested, how, and what the results were. Everything here was measured in the cloud development container:
headless Chromium with **SwiftShader software rendering**, no GPU and no physical device. Anything not listed as
tested was not tested.

## 1. Method

| Item | How |
|---|---|
| Build | `npm run build`: TypeScript strict typecheck, then the Vite production build |
| Screenshots | Playwright, 1280 × 720, medium tier, after `?autoplay&skip`; the camera is placed by script at each viewpoint and the frame captured after 4–5 s of settling. Opening frames are captured by seeking the opening clock |
| Baseline ("before") | The Phase 1 commit `cfcbff6`, built and served separately and captured at the same camera positions. Phase 1 used the morning-to-night progression, so the time of day differs by design |
| Functional tests | A Playwright script driving the real UI: keyboard, wheel, pointer, panel, index, visits, reduced motion, mobile emulation |
| Performance | `renderer.info` summed over every render pass of a frame (scene, shadows, water reflection, bloom, output), at each viewpoint, for both builds |

## 2. Regression screenshots: 13 viewpoints

Before/after pairs are in `documentation/screenshots/phase-1-1/` (renders of this project only; no reference
images).

| # | Viewpoint | Phase 1 | Phase 1.1 | Verdict |
|---|---|---|---|---|
| 01 | Opening: the slit | Sunrise line grazing the wall | A vertical line of sunset light in darkness; the drawing of the city starts from it | Improved; matches the new state A |
| 02 | Opening: the Threshold | Midday sky, title over the monoliths | Dusk; the boulevard, trees and water framed between the monoliths | Improved |
| 03 | Opening: the reveal | Bare plaza, sundial, block towers | The boulevard at dusk: water channels, grown trees, lit towers, people | Much improved |
| 04 | Boulevard | Bright noon, cloud-ball trees | Sunset, grown trees, lit interiors | Improved, but **dim in the foreground** (shaded by the western blocks); see §5 |
| 05 | Board-formed concrete close-up | Morning grazing light | Tie holes, joints and macro-variation in cool shade | Improved material; less dramatic light |
| 06 | Glass towers from below | Flat window grid | Interior-mapped rooms, tenancy-zoned lighting | Improved |
| 07 | Forum plaza | Noon, few capsule figures | Sunset sky, umbrella pines, groups of articulated figures | Improved |
| 08 | Pedestrian level | Capsule figures | Articulated figures walking, standing, seated | Improved; not photoreal |
| 09 | Reflecting pool | Choppy reflections | Calmer reflections of the lit city | Improved |
| 10 | Museum | Full night, dark shell | Blue hour (−4.7°), lit cut, stronger façade lights, reflections | Improved |
| 11 | Javits: exterior | (not present) | Corner glass volume, steel frame, crown, canopy, lit at dusk | New |
| 12 | Javits: atrium | (not present) | Terraces, escalators, roof trusses, people; simplified | New; labelled *simplified* |
| 13 | Javits: rooftop | (not present) | Terrace, pavilion, planting, olive trees, people; simplified | New; labelled *simplified* |

## 3. Functional tests

Final build, `?quality=low`, 1280 × 720 unless noted.

| Check | Result |
|---|---|
| Loads to the entry screen | Pass |
| The opening starts in state A | Pass |
| Skip control visible during the opening | Pass (see note 1) |
| Skip (Space) hands over at the end of the opening: z = −112, eye level 1.68 m, explore FOV 50°, route mode | Pass |
| Wheel down walks forward (target +45 m, settles at +44.7 m) | Pass (see note 2) |
| Wheel up walks backward (target −27 m, settles at −26.4 m) | Pass (see note 2) |
| W key walks forward | Pass |
| Drag to look | Pass |
| Index lists the Javits Center as a professional project | Pass |
| Javits panel shows the reconstruction label, verified facts, contributions, project team and sources | Pass |
| No personal contact details in the panel | Pass |
| Visit Atrium, visit Rooftop, visit Exterior, then leave focus back to the boulevard | Pass |
| No console errors, failed requests or HTTP errors during the run | Pass |
| Reduced motion: the camera holds still within a composition | Pass |
| Mobile (iPhone 13 emulation): loads, skips, opens the Javits panel without errors | Pass |
| Screenshot runs at all 13 viewpoints: console | No errors |

Notes:

1. In the first run this check and the two wheel checks failed. Investigation showed they were artefacts of
   software rendering, not defects. The skip control appears after 1.5 s of *opening* time. The app also caps each
   frame step at 1/15 s, so at SwiftShader's 1–3 frames per second, 1.5 s of wall time is well under 1.5 s of
   opening time. For the same reason, 3.5 s of wall time is only a fraction of a second of walking. The checks were
   rewritten to wait for opening time, and to read the walk target and wait for the walk to settle. All three
   then passed.
2. Wheel input sets the walk target at once; the camera eases to it (`MOVEMENT.smoothTime`).

## 4. Performance

### 4.1 Per-frame rendering cost

Per frame, all passes included. Medium tier has water reflections and a 2048 shadow map; low has neither the
reflections nor the large shadow map.

| Viewpoint | Phase 1 medium: calls / triangles | Phase 1.1 medium | Phase 1 low | Phase 1.1 low |
|---|---|---|---|---|
| 04 Boulevard | 333 / 1.26 M | 449 / 2.09 M | 195 / 0.47 M | 257 / 0.64 M |
| 05 Concrete | 330 / 1.15 M | 453 / 2.03 M | 190 / 0.49 M | 259 / 0.66 M |
| 06 Glass | 176 / 1.10 M | 278 / 1.97 M | 136 / 0.48 M | 201 / 0.65 M |
| 07 Forum plaza | 181 / 1.25 M | 310 / 2.04 M | 125 / 0.55 M | 205 / 0.67 M |
| 08 Pedestrian | 353 / 1.15 M | 470 / 2.03 M | 204 / 0.49 M | 269 / 0.66 M |
| 09 Pool | 353 / 1.15 M | 474 / 2.03 M | 204 / 0.49 M | 271 / 0.66 M |
| 10 Museum | 100 / 0.98 M | 142 / 1.23 M | 67 / 0.37 M | 89 / 0.39 M |
| 11 Javits exterior | — | 249 / 1.62 M | — | 171 / 0.55 M |
| 12 Javits atrium | — | 443 / 2.09 M | — | 267 / 0.70 M |
| 13 Javits rooftop | — | 305 / 2.03 M | — | 206 / 0.67 M |

Shader programs: 64 in Phase 1, 109–112 in Phase 1.1 (material variants, trees, people, interiors). That
means more compile time at load.

**Optimisation done in this phase.** A per-mesh breakdown showed that grown trees and articulated people were most
of the new geometry: about 1,650–1,750 triangles per figure across about 100 figures, and 850–2,550 per tree. Two
quality settings were added:

- `leafDetail`: fewer, proportionally larger leaf cards.
- `figureDetail`: fewer radial segments on the figures.

Both apply to the low tier only, so the reviewed medium-tier images are unchanged. On the low-tier boulevard,
triangles per frame fell from 923 k to 639 k (−31%) with no visible loss at walking distance (checked by render).

### 4.2 Frame time and loading

| | Phase 1 | Phase 1.1 |
|---|---|---|
| Frame time under SwiftShader, medium (boulevard / museum) | 955 / 515 ms | 1510 / 712 ms |
| Frame time under SwiftShader, low (boulevard / museum) | 470 / 323 ms | 830 / 335 ms |
| Load to first explorable frame, local server, medium / low | 3.9 / 2.2 s | 5.4 / 3.8 s |
| Main JavaScript | 780 KB (210 KB gzip) | 839 KB (227 KB gzip) |
| HDRI (`env/venice_sunset_1k.hdr`, CC0) | — | 1.40 MB (1.10 MB gzip) |
| Whole `dist/` | 1.4 MB | 2.8 MB |

**These frame times are not meaningful as absolute numbers.** SwiftShader runs the GPU's work on the CPU, roughly
two orders of magnitude slower than a real GPU. Use them only as relative cost. The load times include shader
compilation in software and come from a local server (no network latency).

### 4.3 Assessment

In triangles per frame, Phase 1.1 costs about 1.6–1.8× Phase 1 on the medium tier (1.25× at the museum) and about 1.2–1.4× on the low tier (1.05× at the museum). That is within what
current laptop and desktop GPUs handle at 60 fps, but **this is an estimate, not a measurement**. It must be
checked on real devices with `?stats`. Next levers if needed:

- Distance-based culling of figures and understorey.
- Impostor cards for distant trees.
- Excluding small vegetation from the water reflection.
- Compressing the HDRI to an 8-bit RGBE/PNG pair or a smaller 512 px version.

## 5. Known issues found by these tests

1. **Boulevard foreground at sunset is dim** (viewpoint 04). The sun is low in the west, behind the western blocks,
   so the paving and the near tree trunks are in shade. Exposure and sky fill were raised twice in this phase (mean
   frame luminance 29 → 35 of 255). A further fix is compositional (a gap in the western frontage, or a sunlit
   eastern façade to bounce light) and is left for review.
2. Javits exhibition halls, ballroom and meeting rooms are not modelled; the atrium and roof are simplified and
   labelled so.
3. Figures are articulated but not photoreal (no faces, simple clothing); see `ASSET_REGISTER.md` §3.1.
4. The low tier keeps a flat sheen on the water (no reflections), as in Phase 1.

## 6. Not verified (needs a real device or a person)

- Frame rate on any real GPU (laptop, desktop, phone).
- Safari (macOS, iOS) and Firefox; only Chromium was tested.
- Real touch, trackpad inertia, high-DPI displays.
- Screen readers (VoiceOver, NVDA).
- Sound mix and levels by ear.
- Long-session memory behaviour.
- The opening's pacing and emotional effect, which needs human review. The opening is deterministic and was
  checked at sampled frames across 0–31 s.
