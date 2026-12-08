# Launch candidate: report

Branch `claude/gracious-bell-8w3rmi`. The live site, `main`, DNS, `CNAME` and GitHub Pages settings are untouched.

## Master production pass, 8 December 2026

Directive: the master creative direction and the approved 12-panel storyboard. All reference folders (246 images) were
viewed and catalogued; they stay private, outside the repository. Money: `EXPENDITURE.md`. Assets and licences:
`ASSET_REGISTER.md`. What needs you: `LAUNCH_CHECKLIST.md`. Images: `documentation/screenshots/prod/`.

**The city (Blender, `tools/prod/`).**
- **Base:** the Phase 3 city with its plaza, the meridian wall, the sundial and the 40 ft cube, plus the glass museum
  precinct. The Phase 3 museum concept A was removed from the production scene; its scripts are unchanged.
- **Meridian (440 m), the tower drawn in the opening:**
  - a twisting rounded-triangle glass shaft with nine white blade fins;
  - the fins splay into arches at the ground and gather into a split crown.
- **Further towers:** five sculptural towers (twist, blade, swell, needle, twins) and the 720 m "Filament" supertall
  replace rectangular slabs. That brings the principal sculptural towers to about 40 %.
- **Hillsides:** 480 further houses on the terrain, facing downhill. They are the project's own Phase 2 designs,
  re-used.
- **Palms:** about 3,000 Mexican fan palms (procedural) along downtown streets, the coast, the hillside roads and in
  gardens, plus 727 garden trees.
- **Arrival garden** (Japanese-inspired; storyboard 07):
  - water and ground: a reflecting pond with stepping stones, a raked-gravel dry garden, moss mounds;
  - planting and stone: CC0 pines, ornamental trees, jacarandas and moss-covered rocks;
  - built elements: a board-formed wall with a slot window, uplights and palms behind it, stone paths, a bench,
    low warm lights.

**GPU session 2** (RunPod, RTX 4090, Secure cloud at $0.89/h; community capacity was unavailable).
- **Previews:** 10 compositions at 960 × 540 / 128 spp, twice: a volumetric cloud deck rendered as a hard-edged slab
  and was removed.
- **Finals:** eight 4K finals at 256 spp with OIDN, 111–147 s each:
  - garden arrival;
  - café plate;
  - Meridian from its base;
  - downtown aerial;
  - hillside residences;
  - coastal palms at blue hour;
  - museum exterior;
  - gallery interior.
- **Panorama:** an 8K far-field panorama with depth for the browser (141 s).
- **Café sequence:** 144 frames at 1920 × 1080 / 128 spp.
- **Grade:** every still is graded with `grade.py` (colour noir: cool shadows, warm lights, restrained halation,
  vignette, grain).

**The opening (storyboard 01–06).**
- **Notebook:** `notebook.py` draws the architect's page from the Meridian's real geometry:
  - yellow tracing paper and multi-pass graphite strokes with overshoot;
  - hatching and white-pencil highlights;
  - studies, calculations and handwritten notes.
- **Café** (`cafe.py`, Cycles), four shots in 6 s:
  - behind the architect, the city through a frameless glass façade (a rendered plate of the real city from that
    window);
  - over the shoulder;
  - a raking macro of the pencil;
  - overhead of the page.
- **Transition:** the graphite turns into luminous lines in darkness, and a virtual camera carries the drawing from
  the page into the garden view, where the lines settle exactly on the real tower. The film then dissolves into the
  arrival still.
- **Sound** (`film.py`): synthesised and quiet (café room tone, the pencil following the real pen path, a warm swell,
  water and wind). The film plays muted until the visitor turns sound on.
- **Limitation:** the architect is a modelled stand-in. From behind he reads as a figure, but not as a real person up
  close. See the checklist.

**The site.**
- **Opening:** the film plays while the world loads, with Skip available. The quote appears once, over the luminous
  lines. The film resolves into the live 3D garden and the "RUDETECTONICS — Enter the experience" frame
  (storyboard 12); `?film=0` keeps the earlier camera-glide opening.
- **Arrival garden in the browser:**
  - baked light from the garden lamps;
  - Cycles-rendered tree impostors (simplified tree meshes break up);
  - CC0 rocks and plants;
  - the pond reflects the city panorama.
- **Far field:** rendered from the production city, so the downtown skyline, the Meridian and the cloudy sky are in
  the browser.
- **Living sketch layer:** the architect's hand-drawn strokes are anchored on the real Meridian tower and draw
  themselves after Enter, then settle to a faint presence. Regulating lines overshoot the museum's volumes near the
  museum. It uses one draw call per group and fades with distance; reduced motion shows it static.
- **Measured** (SwiftShader software rendering, 1280 × 720, pixel ratio 1):

  | Tier | Draw calls | Triangles | Median frame |
  |---|---|---|---|
  | High | 127 | 855 k | 468 ms |
  | Low | 121 | 342 k | 189 ms |

  This is not a GPU measurement.

---

## Production pass, 7 December 2026

Everything that needs your decision or a test is in **`LAUNCH_CHECKLIST.md`**. Money spent is in `EXPENDITURE.md`
(**$0.43** of the authorised $5). Assets and licences are in `ASSET_REGISTER.md`.

**GPU test (RunPod, RTX PRO 4500 Blackwell, $0.72/h; pod deleted).**
- **Test A:** the same scene, camera and settings (1600 × 900, 64 samples) took 211 s on the CPU and 16.7 s on the
  GPU, about 12.7 times faster.
- **Test B:** 10 previews and 8 look tests, then six 4K finals (3840 × 2160, 256 samples, adaptive sampling,
  OpenImageDenoise), each taking 97–204 s:
  - hero entrance at dusk;
  - museum exterior;
  - gallery interior;
  - blue-hour coast;
  - the site's arrival station;
  - the upper room.
- The images are in `documentation/screenshots/launch/gpu/`:
  - `gpu4k_*.jpg`: the six finals;
  - `before_after_*.jpg`;
  - `testA_cpu_vs_gpu.jpg`;
  - `blender_vs_threejs_arrival.jpg`.
- **Sky:** the clear sky was replaced by a photographed cloudy evening sky (ambientCG EveningSky 040B, CC0) through
  `tools/launch/gpu/look.py`. The dusk version keeps the photograph's sun 0.8° above the horizon. The blue-hour version
  puts it 1.5° below.
- **Gallery:** the gallery is furnished with four Poly Haven CC0 sculptures on travertine plinths. It also has six
  colour-field canvases, which are generated **placeholders**, not the owner's work. A face-index bug had put the
  paintings on the wrong side of the canvases; it is fixed.

**Site.**
- **Collision.** Walking now stops at walls and glass, slides along them, follows floors, climbs steps up to 0.45 m
  and never enters water. A test walks into the gallery wall and stops 0.4 m in front of it.
- **Floors.** The interiors have reflection probes, and the gallery floor has a clear coat. The ceiling light
  strips now reflect in the floor.
- **Touch.** Touch screens get a walking stick (bottom left).
- **Performance panel.** Open it with `?perf` or the **Performance** link. It shows live fps, frame time, resolution,
  tier, draw calls, triangles, load time and GPU. **Start test** runs a 28 s tour of the seven places and reports
  average, minimum and 1 % low fps and frame-time percentiles; **Copy results** copies the report.
- **Brand.** RudeTectonics everywhere, set in one place.
- **Quote.** It now appears once, in the opening. The text version shows it only when it replaces the 3D site.
- **Portfolio approvals.** `site/src/content/publication.json` holds, for each project, whether to publish it and your
  role category, plus a release switch.
- **Art.** Gallery art slots are read at run time from `art/art.json`, so works can be added without a rebuild. Empty
  slots are blank canvases, listed as placeholders.
- **Draw calls and triangles.** The art costs 4 draw calls: **96 draw calls, 826 k triangles** (desktop high tier;
  92 before). The scene files are unchanged.
- **Windows preview.** `RudeTectonics-preview.zip` (6.5 MB) contains:
  - `START_RUDETECTONICS.bat`, which starts a PowerShell server limited to this computer (nothing to install) and
    opens the browser;
  - `README.txt`;
  - the built site, including `CNAME`.

  Built by `tools/windows/package.sh`. **It has not been run on Windows.**
- **Tests.** The functional test now has **41 of 41** checks passing, against 29 before. The new checks cover:
  - brand;
  - quote not repeated;
  - art slots;
  - the performance panel and test;
  - collision;
  - eye height;
  - the touch stick on a Pixel 7 profile.

**Not done, honestly stated.**
- The browser version still lacks the downtown towers and the cloudy sky. Its far-field panorama predates them; this
  is critical issue 1 in the checklist.
- The sketch-to-reality opening and the café footage are not built. The opening is still the glide-in.
- Frosted-glass hotspots and light-map seams are unchanged.
- The sculptures appear only in the stills, not in the browser.
- No real device has been measured yet.

---

## What was built

A new site in `site/` (three.js), separate from the Phase 1 app in `app/`. Run it with:

```bash
npm install
```

```bash
npm run site:dev
```

Then open `http://localhost:5190/`. `npm run site:build` writes a static build to `dist-site/`, which includes `CNAME`.

1. **Opening.** The camera glides in low over the water to the forecourt (22 s). The wordmark appears, then the
   quote, once. A Skip button and any reduced-motion setting cut straight to the forecourt.
2. **The precinct.** Interconnected glass volumes on a stone plinth by the sea:
   - a clear glass gallery with an upper box cantilevered above it;
   - a glass link to a concrete court open to the sky;
   - a 20 m frosted lantern and a low frosted pavilion;
   - a 186 m reflecting pool and a timber deck at the sea wall;
   - board-formed concrete walls, a meadow and gravel forecourt, trees and grasses.
3. **Navigation.** Seven stations (Arrival, The Pool, Gallery, Court, Upper Room, Lantern, Water's Edge), reached by
   the dots, the arrows, the 1–7 keys or the arrow keys. Moves between stations are eased glides. Drag to look;
   W A S D to walk within the precinct.
4. **Portfolio.**
   - *Selected Work* lists the 20 projects from `portfolio.json`, each with its location, status, figures,
     description, responsibilities and full team credits. Every record carries an "awaiting the architect's
     approval" note.
   - *Art & Objects* shows labelled placeholders.
   - *About* is a factual placeholder.
   - Arriving at the Gallery, Court and Upper Room offers the matching panel.
5. **Text version.** The whole portfolio as plain HTML, from the menu. It is also shown automatically when WebGL
   is missing or the scene fails to load.
6. **Sound** is off until the visitor turns it on (the existing synthesised ambience; no narration).
7. **Responsive.**
   - Phones and small screens get a low tier: a 2K panorama, a half-resolution far mesh, no grasses, a
     quarter-resolution pool mirror, no normal maps and a lower pixel ratio.
   - Portrait screens keep each station's horizontal framing.
   - The pixel ratio adapts at run time to hold about 30 fps.

## How it is rendered (and why it is fast)

| | Phase 3 hero page | Launch site |
|---|---|---|
| Near field | 1.4 M exported triangles, ~900 meshes, real-time sun and shadow map, transmission pass | 6,484 triangles in 42 meshes; **Cycles light maps** (13 maps, 64 samples, diffuse direct and indirect) in place of real-time lights and shadows |
| Far field | the whole city as geometry | **one Cycles panorama** (4096 × 2048) on a sphere displaced by its own distance grid, so distant terrain, sea and headland move with correct parallax |
| Glass | physical transmission (an extra full-scene pass) | a Fresnel reflection shader over the real interiors; indoors it reflects the room, not the sky |
| Frosted glass | — | a small emissive shader matched to the Cycles stills (warm panels, a hotspot at each floor's lamps) |
| Water | planar mirror at full resolution | planar mirror at 1024 px (high tier) or 384 px (low tier); grasses left out of the reflection |
| Download | 37 MB | **6.9 MB** of scene assets; 182 kB of gzipped JavaScript |

## Measured results

All real-time figures are from **SwiftShader**, the CPU WebGL in headless Chromium in this container (4 vCPU, no
GPU). Draw calls and triangles per frame are the same on any device. **Frame times on SwiftShader are not GPU frame
times**; the GPU estimate below is labelled as such.

Measured on 7 December 2026 with nothing else running, against the production build (`npm run site:build`, served
by `vite preview`), `?intro=0&bench=30` (30 frames rendered back to back; the median and 90th percentile), pixel
ratio 1.

| | Phase 3 hero page (view H1) | Launch, desktop high tier, 1280 × 720 | Launch, low tier, 1280 × 720 | Launch, phone, 390 × 844 (low tier) |
|---|---|---|---|---|
| Draw calls per frame (all passes) | 5,952 | **92** | 91 | 85 |
| Triangles per frame (all passes) | 52.3 M | **826 k** | 422 k | 421 k |
| Load to first frame (local server) | 0.64–0.77 s | 0.92 s | 0.88 s | 0.69 s |
| Median / 90th-percentile frame, SwiftShader | 11.3 s / — | 512 / 763 ms | 262 / 307 ms | 85 / 97 ms |
| Scene files | 37 MB | 6.9 MB (build 8.1 MB incl. fonts and code) | same files; the 4K panorama is not fetched | same as low |

Per station (desktop high tier, 1600 × 900): 49–92 draw calls and 823–826 k triangles. Most of those triangles are
counted twice, because the pool mirror draws the scene a second time. Per pass, the far-field mesh accounts for about
262 k, the 23 trees for 161 k, the grasses for 189 k and the buildings for 6.5 k.

**Reduction against Phase 3:** 65 times fewer draw calls and 63 times fewer triangles per frame. On the same software
renderer, the frame is 22 times faster (11.3 s → 0.51 s).

**Not measured: any GPU.** On a Radeon 880M (an integrated RDNA 3.5 GPU) a scene of about 0.8 M triangles in under
100 draw calls, without shadow maps, transmission or post-processing, would normally hold 60 fps at 1080p. That is
my estimate from those counts, not a measurement. The page also lowers its pixel ratio by itself if frames take
longer than 36 ms. The measuring steps are below.

**Functional test** (`site/tests/functional.cjs`, Playwright, against the production build): 29 of 29 checks pass:

- loading on desktop and on an iPhone 13 profile (low tier);
- all seven stations;
- the station bar, the panels, all 20 projects with the approval note, and Escape closing a panel;
- the text version, and the fallback when WebGL is missing;
- sound off by default;
- the opening's wordmark, and Skip;
- no page errors.

## Cycles stills and comparison

Seven Cycles stills (1600 × 900, 64 samples, CPU, 2.7–4.6 min each) were rendered from the same scene file and
station cameras the site uses. Each is shown beside a screenshot of the real-time page from that station. These are
reference images, not part of the site. Images are in `documentation/screenshots/launch/`:

- `cycles_*.jpg`: the stills;
- `compare_*.jpg`: each still beside the real-time screenshot, labelled;
- `realtime_*.jpg`: the opening, the Court, the phone view and a project panel.

| Station | Mean pixel difference, still vs real time (0–255) | Mean brightness, Cycles / real time |
|---|---|---|
| Arrival | 17.7 | 92 / 93 |
| Pool | 40.6 | 101 / 97 |
| Gallery | 43.3 | 127 / 111 |
| Upper Room | 50.4 | 136 / 111 |
| Lantern | 31.1 | 91 / 95 |
| Water's Edge | 35.0 | 93 / 88 |

The differences are measured on the image without the interface bands. For comparison, Phase 3 measured 26–47.
Exterior views match in exposure to within 5 %. Interiors are 12–18 % darker in real time; the reasons are listed
under limitations.

## Remaining limitations

Critical (fix or accept before publishing):

1. **No GPU measurement yet.** Every frame time above is from software rendering. The 880M result decides whether
   anything else needs cutting.
2. **Portfolio publication.** All 20 records are still `not-approved`. The site shows them with an "awaiting the
   architect's approval" note. Approve or hide each record before publishing (`LAUNCH_CHECKLIST.md`).
3. **Wordmark.** RudeTectonics is the working brand (7 Dec); confirm at release.
4. **About and Art & Objects** are labelled placeholders.

Visual (known, not blocking):

5. **The far field is one panorama.** It holds up within about 200 m of the precinct and 15 m above it. The opening
   and every station stay inside that range. Further out, distant hills smear, which is why there is no aerial
   opening. Ridge outlines are slightly jagged at the 512 × 256 depth grid.
6. **Interiors are darker than in Cycles** (12–18 %). In Cycles the polished floor reflects the ceiling and light
   strips; in real time it reflects only the outdoor panorama. The same applies to the granite deck at the Water's
   Edge. Screen-space or baked reflection probes would close the gap.
7. **Frosted glass is procedural**, tuned by eye to the stills. It is smoother than the Cycles version: no lamp
   hotspots on the lantern from close up.
8. **Light maps are baked at 64 samples.** They are denoised when staged, but a faint mottling remains on large
   ceilings, and some UV seams show at box corners.
9. ~~No collision.~~ Fixed on 7 Dec: walls, glass, floors, steps and water are respected.
10. **The sky** comes from a 4K CC0 HDRI. The Cycles stills show slight banding in the clouds.

Process:

11. The 4K panorama (1.3 MB) is the largest single file. On slow connections the 2K version is shown first.

## How to measure on your machine (Radeon 880M)

1. Run `npm run site:dev` (or serve `dist-site/` with any static server).
2. Open `http://localhost:5190/?intro=0&bench=120` in Chrome or Edge.
3. After about five seconds, run `copy(JSON.stringify(window.__launch))` in the developer console and paste the result
   to me.
4. Keep the window visible while it runs.

`frame_ms_median` under 16.7 ms means 60 fps; under 33 ms means 30 fps. Also try `?tier=low`, and walk around with the
interface: the `fps` field updates every two seconds.

## Completion estimate

**Built and tested now (measured):** the launch candidate runs end to end from the production build:

- the opening;
- seven stations with eased moves between them, plus free look and walking;
- portfolio panels and the text version;
- responsive tiers and the no-WebGL fallback.

It passes 29 of 29 functional checks with no page errors.

**Not yet done.** All times below are estimates:

| Step | Who | Estimate |
|---|---|---|
| Measure on the 880M, one iPhone and one Android phone, and fix what that shows | you measure (15 min); I fix | 0.5–2 working days, depending on the result |
| Decisions: wordmark, the 20 publication approvals, About text, art images | you | your time |
| Visual polish: interior reflections, frosted hotspots, light-map seams, collision | me | 2–4 working days, CPU only |
| Optional: higher-sample light maps, an 8K panorama, 4K stills on a rented GPU | me, after your approval of the $5 test (`GPU_REQUEST.md`) | about 1 GPU-hour, under $1 at the listed rates |
| Publication, once you approve it (deployment mechanism, CNAME kept) | me, with your go-ahead | about 1 hour |

A realistic launch is **about one to two weeks of elapsed time**. Most of that is your decisions and the
device tests, not engineering. The site is not complete until the device tests and the publication approvals are
done.
