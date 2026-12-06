# Master cinematic: storyboard and production plan

Status: **planning document + low-resolution proof of concept (Shots 07–12).** Nothing here is final, and nothing
is published. The film plays only on the lab page (`npm run lab`), never on the production site.

The master rule: **one shared master scene.** The drawing, the Cycles frames and the interactive three.js city all
come from `tools/master/master_scene.py` and one camera, `tools/master/entrance_camera.json`. The drawing is
computed from that scene's geometry; it is not painted or generated.

## 1. The entrance camera (the frame everything converges on)

| Parameter | Value | Source |
|---|---|---|
| Position (Blender, x east / y north / z up) | (−3.0, 0.0, 1.65) m, eye height 1.65 m | `entrance_camera.json` |
| Heading / pitch / roll | 5° east of north / 0 / 0 | same |
| Lens | 24 mm on a 36 mm-wide sensor, sensor fit horizontal | same |
| Field of view | 73.74° horizontal, 45.75° vertical (16:9) | `entrance_camera.derived.json` |
| Lens shift | Y +0.05625 of sensor width: the horizon sits 40 % up the frame, verticals stay vertical | same |
| Horizon | row 432 of 720 (648 of 1080) | computed and checked in the rendered passes |
| North vanishing point | (565.3, 432.0) at 1280 × 720 | computed; the hero line runs into it |
| three.js | position (−3, 1.65, 0), rotation.y −5°, off-axis projection (`projectionMatrix.elements[9]` = 0.2 at 16:9) | `lab/handoff/main.ts` `MasterCamera` |

## 2. Storyboard (target running time about 62 s before the interactive handoff)

| Shot | Duration | Content | Method | State |
|---|---|---|---|---|
| 01 World beyond the glass | 4 s | From inside the café: the frameless glazing, and the evening city beyond, slightly soft | Cycles: café set (to build) + the master scene seen through the glass | Not started (Phase D) |
| 02 The architect | 5 s | Elderly architect (70–80), seated, in profile against the glass; nearly monochrome café light, warm evening outside | Footage method to choose (§4 and `HUMAN_AND_CAFE_METHOD.md`) | Not started — needs approval |
| 03 The table | 3 s | Dark timber table, sketchbook, pencils, cooling coffee; daylight from the glass | Cycles, same café set | Not started |
| 04 Hand macro | 3 s | The hand holding a graphite pencil; the graphite meets the paper | Footage method to choose; the page itself is replaced by our drawing | Not started — needs approval |
| 05 The perspective | 5 s | The drawing on the page, Da Vinci-like: construction lines, horizon, vanishing point, notes in the margin; geometrically the entrance view | **Built:** `drawing.py` (from the master scene); the page is rendered in Blender | PoC exists (page) |
| 06 Rhythm | 6 s | 1–2 s inserts: eraser, pencil turned, a ruled line, the eye, a hatch | Mixed: Cycles inserts + footage inserts | Not started |
| 07 The continuous line | 4.2 s | The pencil draws the top edge of the meridian wall; the camera follows it down onto the page until the page fills the frame — no cut, portal or glitch | **Built:** `sketchbook_shot.py` (Cycles): the camera ends exactly square to the page, and the page frame equals the entrance frame | PoC rendered (720p, 20 spp) |
| 08 Inside the drawing | (continuous) | The page has become the frame: same horizon, same vanishing point, same camera | **Built:** the last sketchbook frame and the first flat drawing frame have 0 px offset (edge correlation 0.965) | PoC |
| 09 The city draws itself | 5.8 s | The wall's joints and tie holes, the facades, the skyline, the trees, the hatching appear in drawing order | **Built:** `drawing.py` stroke timeline | PoC |
| 10 Graphite to reality | 9 s | Seven stages: line → hatching → clay → materials → sunlight and shadow → colour and reflections → atmosphere. Each travels north along the meridian like the continuous line. No wireframe, neon or particles | **Built:** `poc_film.py` from Cycles passes of the same camera | PoC |
| 11 The quote | 4.5 s (inside 10–12) | "Architecture is not meant to grab our attention but to seduce our emotions." — **once**, quiet, Cormorant Garamond Light Italic | **Built** in the PoC; to be timed to narration if the owner supplies one | PoC — see §5 |
| 12 Handoff | 1.5 s hold | The final film frame is the first interactive frame; control is given with no jump | **Built:** `lab/handoff/` (projected Cycles frame → live three.js) | PoC, measured |

## 3. Production phases (from the directive) and where each stands

| Phase | Scope | State |
|---|---|---|
| A Audit | Repository, tools, reusable assets | Done (audit in chat; `PHOTOREAL_PIPELINE_FEASIBILITY.md`) |
| B Master scene | Plaza, wall, pool, sundial, glass buildings, city, vegetation, camera spec | Done at preliminary quality (`tools/master/`) |
| C Pencil-to-city PoC | Shots 05, 07–12 at 1280 × 720 | Done as a low-resolution proof (this commit) |
| D Café and human | Shots 01–04, 06 | **Waiting for a method decision and approval** |
| E Final renders | 4K masters on a rented GPU | Not started — needs approval of spend |
| F Integration | Lab handoff → production intro; reduce the quote to one appearance site-wide | Lab done; production integration not started |
| G City expansion | Further districts | Not started (deliberately: the plaza benchmark comes first) |

## 4. What the proof of concept does *not* yet have

- **No person and no hand.** The pencil moves by itself in Shot 07 (Phase D supplies the hand).
- **No sound.** The planned soundscape (graphite on paper growing into the city's evening: distant traffic, water in
  the pool, footsteps on stone) is not made. No narration exists; none will be written for you.
- **Preliminary render quality.** CPU Cycles at 128 samples, 1280 × 720. The distant city is simple boxes with lit
  windows, the foreground is sparse and there are no people. It is not photoreal and should not be described as such.
- **Live real-time scene ≠ Cycles.** The interactive scene uses real-time materials. The handoff hides this by
  starting on the Cycles frame and relaxing to the live view only as the visitor moves (measured in §6 of
  `tools/master/README.md`).

## 5. The quote — the "exactly once" rule

The PoC film shows the quote once. The production site currently has it in three other places
(`app/src/config/experience.ts`, the particle typography in `app/src/core/Experience.ts`, and the meta description
in `app/index.html`). Those have **not** been changed (the production intro is untouched); Phase F removes them when
the new film is integrated, so the quote appears exactly once on the whole website.

## 6. Decisions needed from you

1. The method for the architect and the hand (Shots 02, 04, 06) — see `HUMAN_AND_CAFE_METHOD.md`.
2. Approval of the drawing style and the seven-stage transformation as a direction (watch the PoC video).
3. Whether a narration exists. If it does, the quote is timed to it; if not, it stays silent text.
4. Spend approval for any paid service (none has been used).
