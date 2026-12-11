# PARALLAX — the museum ("From Imagination to Reality")

The site's main flow, from 9 December 2026. It replaces the city and journey (`site/city.html`, kept and unlinked;
"Do not return to the previous virtual-city concept").

## The sequence

1. **Threshold** (`#gate`): the name, *From imagination to reality*, and two buttons: enter with sound or in silence.
   There is also a discreet *Skip the film*. The film and the pavilion load behind it.
2. **Opening film**, 10.6 s, monochrome: `tools/film/opening_v2.py`, with the EDL in `documentation/museum/edl_v2.json`.
   - Eleven beats of 0.4–1.6 s each:
     1. A breath of black.
     2. Studio and glazing.
     3. A silhouette at the trestle table.
     4. The hand.
     5. Graphite macro.
     6. The desk composition.
     7. Low across the paper.
     8. The hand against the window light.
     9. Rapid strokes.
     10. The completed page.
     11. One last horizontal line, slowed to a third so the camera stays with it.
   - The face is never in close-up: the over-the-shoulder shot is cropped below it, and the opening's face close-up is
     left out.
   - The film ends on the line with no fade. Sound: `tools/film/sound/v2_*.py`.
3. **The line**, 8.2 s, real time (`site/src/museum/main.ts`, `lineFrame`):
   - 0–1.2 s: the film's paper fades to the void. The line, drawn in WebGL over the film's own line (same position and
     tilt), stays.
   - 1–2.6 s: it thins and becomes the base of the pavilion's north wall, the first floor/wall intersection.
   - 1.3–5.6 s: the camera pulls back and up along a spline while the floor perimeter, the corners, the ceiling, the
     portals and their reveals, the skylights, the bench, and the wing and its frames beyond the portal are drawn in
     order. The lines come from `museum.json`, exported by the same Blender script that renders the rooms, so they lie
     exactly on the render.
   - 5–6.6 s: materialisation. The render appears first as graphite (tone, edges and diagonal hatching from its own
     luminance), revealed as an uneven wash rather than a cross-fade.
   - 5.9–7.4 s: concrete, stone and light take their colour; the lines fade.
   - 7.4–8.2 s: stillness. Then the interface fades in.
4. **The pavilion**: double height (9 m), 14.4 × 18 m.
   - Board-formed concrete with tie holes, warm honed limestone floor.
   - A central linear skylight throws a blade of sun across the floor and up the north wall; wall-washing slots along
     both side walls.
   - Three portals: FORWARD = ARCHITECTURE, LEFT = ART, RIGHT = VISION. Discreet cast-style signage over each, and a
     compass at the bottom.
5. **Architecture wing**: one long gallery wall (24 m) washed by a continuous skylight slot, with seven frames, one per
   project in the portfolio.
   - The frames' picture areas are blank paper in the render. The graphite studies are multiplied into them in WebGL,
     so the gallery's light falls on the drawings.
   - The visitor sees the whole wall first, then approaches a frame, then moves along the wall.
6. **Art and Vision wings**: rooms of the same construction, three frames each.
   - Art: reserved for the owner's artwork (honestly labelled).
   - Vision: The Cube (an installation concept, rendered for this site) and two reserved frames.

## Navigation

- **Scroll or swipe:** vertical walks forward or back; horizontal goes to Art or Vision in the pavilion, or along the
  wall in the Architecture wing.
- **Keys:** arrows or W A S D; Esc goes back.
- **Compass:** current place and direct selection.
- **Signs:** clickable.
- **Top bar:** Selected Works (the project index), About, Services, Contact, Sound.
- **Text version:** `#/text`, which is also the fallback without WebGL.
- **Routes (shareable, plain names so they survive hosts that pass only `#name`):** `#pavilion`, `#architecture`,
  `#architecture-ID` (at a frame), `#art`, `#vision`, `#works-ID` (a project, open), `#about`, `#services`, `#contact`,
  `#text`. The older `#/works/ID` form is still read.

## A project (stages A–G, one system for every project)

| Stage | What happens |
|---|---|
| A | Hover: the drawing lifts in the light; the wall label appears beside the frame |
| B | Select: the camera approaches the frame (its close-up render), then the picture leaves the wall and opens to the screen over a charcoal room |
| C | Sketch to photograph in four overlapping stages, each swept by a soft noise front: **lines** (construction lines fade, true edges firm up) → **shadows** (the photograph's tonal masses as a graphite wash) → **textures** (its full detail in grey) → **colour** |
| D | The photograph alone, contained in the screen |
| E | A translucent charcoal panel, about a third of the width on the right (a bottom sheet on phones): name, location, type, verified facts, concept, description, the owner's own role, the credited architects, images. It can be hidden |
| F | Further photographs and drawings from the portfolio (thumbnails; ← → keys) |
| G | Back: the photograph returns to graphite, shrinks into its frame, and the camera returns to where the visitor was |

The project data is `site/public/museum/projects.json`.
- Facts come from the owner's Portfolio and Project List (via `app/src/content/portfolio.json`).
- Each project lists the owner's own responsibilities and credits the architects of record named in public sources,
  so no project reads as independently designed.
- Values stated only in the Project List are labelled as such.

## Pipeline

| Step | Tool | Output |
|---|---|---|
| Rooms | `tools/museum/museum.py` (Blender 5.3, Cycles CPU, ~10 min a view at 2560×1440, 96 spp) | beauty PNG, 16-bit view-space depth, `museum.json` (cameras, frame rectangles, architectural lines) |
| Web | `tools/museum/export_web.py` | JPEG (full and half), depth sampled on a 256×144 grid packed into RG bytes, `museum.json` |
| Studies | `tools/museum/sketch.py` | graphite study layers (sketch, lines, tone) registered pixel-for-pixel to the photograph, plus stroke JSON (kept in `/home/user/parallax_private/museum/sketches/`) |
| Studies, web | `tools/museum/pack_study.py` | `sketch.jpg` + `layers.png` (red lines, green tone) ≤ 3072 px (the strokes are vector-rendered at 2x, so they hold up), `photo.jpg` ≤ 2048 px (a 2x upsample of a ~1600 px original; registered in uv space): Javits 2.7 MB instead of 9.5 MB |
| Film | `tools/film/opening_v2.py`, `tools/film/sound/v2_build.py` | `site/public/film2/opening_{1080.webm,1080.mp4,720.mp4}`, `site/public/museum/sound/` |

**In the browser** (`site/src/museum/engine.ts`):
- Each render is rebuilt as a mesh from its depth and camera (a "plate"). From its own camera it is the render, pixel
  for pixel; nearby, it has true parallax.
- Walking between rooms is one camera spline, with the two plates drawn into their own targets and blended by weight
  and per-triangle confidence.
- Graphite lines are screen-space ribbons clipped at the near plane, drawn progressively.
- The sketch-to-photo viewer is one shader.

## Privacy

- Portfolio photographs, drawings and the studies made from them live in `site/public/museum/private/`. It is
  git-ignored and goes only into the private preview.
- Contact details are not in the site. The Contact sheet says they will be added by the owner before publication.

## Tests

`node site/tests/museum.cjs http://localhost:5190/ OUT` (software WebGL): 19 checks, all passing on 9 December 2026.
- The line sequence held at seven moments.
- The pavilion and both wings; the Architecture wall.
- Stages A–G, with stage C held at six moments, plus image and drawing (F), panel folding, and the return (G).
- Moving along the wall; the four sheets.
- Deep links in the new and old forms; a phone; the text version; no page errors.

The earlier city's suite (`site/tests/functional.cjs`) now runs against `city.html`.

Screenshots: `documentation/screenshots/museum/`. Views that show the owner's portfolio photographs are kept out of git.

## Known limits

- Portfolio images are low resolution (about 75 dpi originals). The studies are drawn at 2× from them.
- The studies of Mercedes-Benz Stadium and Beverly Hills High School read as blotchy tone, and the interiors as scratchy.
  The Javits corner study is the reference standard; the others are to be refined before they are called finished.
- Depth is quantised to about 2.4 cm at 12 m. That is invisible at the small parallax used, but it would show in
  larger free moves.
- Art: three frames reserved for the owner's artwork. Vision: The Cube (rendered for this site) and two reserved frames.
- Contact details are not included.
- Not yet tested on real phones or GPUs; the frame rate measured here is that of a CPU rasteriser.

## 10 December 2026: the exhibition revision

- **Archive.** The earlier city, journey and their assets are kept, isolated from the museum:
  - `site/city.html` and its sources;
  - public files in `archive/city-public/`;
  - its own build, `vite.city.config.ts` (`npm run city:dev`, `npm run city:build`).
  The museum's build fell from 122 MB to 45 MB.
- **Replaceable film.** `site/public/film2/film.json` names the film files and where the film's final graphite line
  lies. To swap the film, run `tools/film/replace_opening.sh NEW.mp4`: it encodes the three web versions and runs
  `tools/film/measure_line.py`, which finds the line by the darkness centroid along the longest near-horizontal edge.
  The live line is rolled to the film line's tilt and the view shifted onto its height, for any window shape under
  object-fit cover; both ease away as the camera leaves. Checked at 16:9 and 900×760.
- **Transition, 9.2 s.**
  - An eye-level horizon and construction rays toward the vanishing point come first.
  - Pencil lines overshoot by weight and lighten along each stroke.
  - Graphite shading spreads outward from the vanishing point.
  - Restrained watercolour washes bleed down from the skylights: the room's hues are only hinted, nothing is muddy,
    there is granulation in the paper's tooth, the edges darken where a wash dried, and the pencil shows through.
  - Then the photograph.
- **Architecture.**
  - Deep transverse concrete beams, with the sun falling between them in broken strips.
  - Shadow gaps at the wall base; dark bronze portal linings.
  - Art: lime plaster over polished concrete, one deep light well, a single bench.
  - Concepts & Houses: board-formed concrete over oak, with white massing models on an oak table.
  - The Architecture wing has slender beams over the gallery wall.
- **The right wing is Concepts & Houses:** signs, compass and route `#concepts` (`#vision` still read).
- **Plates** take their texture in screen space (uv·w / w), so triangles that bridge a depth step no longer smear at
  the portal edges.

**Blocked:** the owner's folder `C:\Users\gb3st\OneDrive\Desktop\Test` (projects, photography, sketches, artwork,
reference images) is not reachable from this cloud session. These wait for it:
- categorising the projects;
- the larger Architecture wall;
- real works in Art and Concepts & Houses;
- the study of the reference drawings and museum interiors.

## 11 December 2026: the monumental revision

- **Scene:** `tools/museum/museum3.py` replaces `museum.py`, which is kept. It writes routes, signs and line cameras into
  `museum.json`; the site reads them.
  - **Atrium of Light:** 28×34 m, 18 m high, white lime plaster, a lantern of white baffles and four corner light slits.
  - **Architecture:** five vaults with crown slits, 48×24 m, and thin black frames sized to each drawing.
  - **Concepts & Houses:** a curved wall under a luminous fin ceiling, with an oak floor.
  - **Art:** the wabi-sabi courtyard open to the sky.
- **Opening:** P A R A L L A X in Jost 100, very widely spaced. It erodes on entering (SVG filter), then the quote
  appears once on black.
- **Film v3:** `tools/film/opening_v3.py`, skyline in `tools/film/skyline_v3.py`, encodes with
  `tools/film/encode_v3.sh`. It is 16.5 s of black-and-white 16 mm look, cut about every 3 s.
- **Score:** `tools/film/sound/v3_*.py`. It uses VSCO 2 Community Edition (CC0 1.0; courtesy credit to Versilian
  Studios and Ivy Audio) with a physical bowed-string model. Accents fall on every cut, the line is held by a solo
  violin, and it dissolves into the room tone.
- **Requirements:** see `CHECKLIST.md`.
