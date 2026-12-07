# Final review: everything that needs the owner

One list of every decision and test that is yours. The live site, `main`, DNS, `CNAME` and GitHub Pages settings are
untouched. Nothing is published until you approve the release.

## A. Decisions

| # | Decision | Current default | Where it changes |
|---|---|---|---|
| 1 | **Brand.** RudeTectonics is the working brand | RudeTectonics | `site/src/config.ts` → `BRAND.wordmark` (every visible use reads it); preview others with `?brand=NAME` |
| 2 | **Each project: publish or not.** 20 records | all `pending`: shown in previews with an "awaiting approval" note | `site/src/content/publication.json` → `projects.<id>.publish` = `approved`, `pending` or `hidden` |
| 3 | **Each project: your role category.** designed / managed / contributed / conceptual / third-party | all `unconfirmed` (nothing shown) | same file → `involvement`. Only you can set this; I have not guessed any |
| 4 | **Release mode.** Hide every project not yet approved | `show_pending: true` (preview) | same file → `show_pending: false` |
| 5 | **About text**, biography, contact details | factual placeholder, no contact details | `site/src/ui.ts` (About panel) |
| 6 | **Artworks** for the six gallery slots | blank canvases, listed as placeholders | `site/public/art/art.json` (or `art/art.json` in a built copy; no rebuild needed). Add the image, title, artist, year, medium, credit, and set `status: approved` |
| 7 | **Location of the 40 ft cube** (reserved, `app/src/museum/installations/cube.ts`) | not placed | your call; the Court is large enough |
| 8 | **Opening footage** (elderly architect at a café). Higgsfield or a similar service | not commissioned; the interim opening is the glide in, with the wordmark and the quote | needs a spend approval: see `LAUNCH_REPORT.md` |
| 9 | **The city in the browser** (critical issue 1 below): rerender the far-field panorama with the towers and the cloudy sky | site shows the precinct without downtown | about $0.15–0.30 of GPU, from the $4.57 left of the authorised $5 test. Needs your go-ahead |
| 10 | **Release** | not published | your final approval |

## B. Device tests (you run these; about 15 minutes)

What has been tested: headless Chromium with software WebGL (SwiftShader) in this container, an iPhone 13 profile and
a Pixel 7 profile (emulated, same software renderer). **Not tested on any real GPU, real phone, Safari, Edge or
Windows.** The Windows launcher has been reviewed but not run (no Windows or PowerShell here).

1. **Radeon 880M laptop, Chrome and then Edge.** Unzip `RudeTectonics-preview.zip`, double-click
   `START_RUDETECTONICS.bat`, click **Performance** (bottom right), **Start test**, wait 28 s, **Copy results**, paste
   them to me. Then walk around: W A S D, drag to look, and try to walk through the gallery glass.
2. **iPhone, Safari.** Open the preview URL I give you (or the published candidate). Try the circle (bottom left) to
   walk, swipe to look, the dots to move between places, and Performance.
3. **Android, Chrome.** The same.

Pass marks: average at least 30 fps on the 880M at 1080p; no walking through walls or glass; the text version opens;
sound stays off until you press it.

## C. Critical issues (fix or accept before release)

1. **The browser version has no downtown and an older, clear sky.** Its far-field panorama was rendered before the
   city and the cloudy sky were set up, so from the forecourt you see the precinct, sea and headland only, while the
   GPU stills show the full skyline (`documentation/screenshots/launch/gpu/blender_vs_threejs_arrival.jpg`). Fix: one
   new 8K panorama with depth from the city bundle (decision 9), then re-stage the site. Estimated 10–20 GPU minutes
   plus about half a day of work.
2. **No real-device measurements** (section B).
3. **Portfolio approvals and role categories** (decisions 2–4).
4. **About and artworks are placeholders** (decisions 5–6).
5. **The interim opening** is the camera glide with the wordmark and the quote, not yet the sketch-to-reality sequence
   or the café footage.
6. **Tower windows in the stills** use a uniform random lit pattern that still reads as computer-generated at 4K.

## D. Publishing (only after your approval)

`npm run site:build` writes `dist-site/` (with `CNAME`). The current live build is the Phase 1 app. Publishing means
deploying `dist-site/` instead; the mechanism (GitHub Pages from a branch, or an Actions workflow) is your choice. No
workflow has been added or enabled.

**Rollback:** every phase is on `claude/gracious-bell-8w3rmi`, and `main` is unchanged. To undo a release, redeploy the
previous build. Earlier commits on the branch remain available with `git log`, and any of them can be checked out.
