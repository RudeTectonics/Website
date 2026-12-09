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
| 8 | **The architect in the opening**: real or AI-generated footage of an elderly architect (grey hair in a bun, glasses, black shirt, bracelets), composited into the existing café plate | a modelled stand-in figure, seen from behind and in soft focus | needs a spending approval for footage or an AI video service; the plate, shot list and notebook frames are ready |
| 9 | **The city in the browser** | done on 8 Dec: the far field is rendered from the production city | — |
| 10 | **Release** | not published | your final approval |
| 11 | **The opening film** (40 s, from your three films) and its soundscape | in the preview | your review; the source footage's licence terms (AI service) are yours to confirm |
| 13 | **Portfolio images in the journey** (seven works, from your PDF) | in the private preview only, not in git | approve their publication (and the project teams' credit lines) before release |
| 14 | **Online project photographs** (Wikimedia Commons) | not possible: the hosts are blocked here | allow commons.wikimedia.org and upload.wikimedia.org in this environment's network settings if you want them |
| 12 | **The name** PARALLAX everywhere (it was RudeTectonics) | done 8 Dec | `site/src/config.ts` → `BRAND.wordmark` |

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

Resolved on 8 December: the browser now shows the downtown skyline and the cloudy sky (a new far field rendered from
the production city), and the opening is the café-and-notebook film with the graphite-to-light transition.

0. **The live world is at blue hour; the film ends at sunset.** The handoff blends the two over ~5 s; a sunset
   re-render of the far field and light maps would make it seamless (about $0.50–0.80 of GPU; needs approval).
1. **(Superseded by the PARALLAX film: the architect is now the film's.) The architect was a stand-in figure.** From behind and in soft focus he reads as an architect at a table, but up
   close (head, hands) he is visibly a modelled mannequin, not a person. The fix is real footage of a performer, or
   AI video from a service such as Higgsfield, composited into the same café plate. **Needs a spending approval**
   (not authorised); the shot list, plate and notebook frames are ready for it.
2. **No real-device measurements** (section B). All frame times are from software rendering.
3. **Portfolio approvals and role categories** (decisions 2–4).
4. **About and artworks are placeholders** (decisions 5–6).
5. **Far-field tearing:** the panorama is a displaced sphere; around thin towers it can show small floating fragments
   when the visitor walks far from the arrival.
6. **Garden ground in the browser** reads as grey gravel rather than moss under the dusk light maps, and the
   real-time garden is sparser than the 4K stills (trees are impostor cards; ground cover is simplified).
7. **Draw calls rose from 92 to 127** (high tier; 121 low) with the garden and the sketch layer; triangles 855 k (high),
   342 k (low). Still well inside a 30 fps budget on integrated GPUs by estimate, not by measurement.
8. **Tower windows in the stills** use a uniform random lit pattern that still reads as computer-generated at 4K.

## D. Publishing (only after your approval)

`npm run site:build` writes `dist-site/` (with `CNAME`). The current live build is the Phase 1 app. Publishing means
deploying `dist-site/` instead; the mechanism (GitHub Pages from a branch, or an Actions workflow) is your choice. No
workflow has been added or enabled.

**Rollback:** every phase is on `claude/gracious-bell-8w3rmi`, and `main` is unchanged. To undo a release, redeploy the
previous build. Earlier commits on the branch remain available with `git log`, and any of them can be checked out.
