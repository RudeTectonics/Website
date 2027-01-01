# PARALLAX — the museum ("From Imagination to Reality")

The site's main flow, from 9 December 2026. It replaces the city and journey (`site/city.html`, kept and unlinked;
"Do not return to the previous virtual-city concept").

## 3 January 2027 (v11): destinations, the installation reworked, models, the swarm

The owner's third brief, taken in full. One bake on an RTX 4090 (850 s at 256 samples; the pod at most $0.33). The GPU
approval was raised by the owner to $7.50 for this round; spend to date is about $6.25. Tests ran in Chromium with a
software GPU (SwiftShader) against the static build: they show function, layout, memory and relative cost, not real
frame rates. No real device was available.

### The Art gallery (baked)
- No stacked paintings: all twelve works of the long wall hang in one row, the gaps even (0.67 m).
- Cathedral on Oak is 12 ft (3.66 m) tall, in its float frame.
- The watercolour by the west door: 3.8 x 2.73 m in a slim float frame, about nine times its former area. It is as
  wide as the wall between the gallery's corner and the opening allows (4.05 m), and it stays under the mezzanine as
  the owner chose. Ten times the area would need 4.5 m.

### Navigation: destination circles (`dest.ts`)
- 61 soft white rings on the floors, checked against the walk grid when the museum loads:
  - the atrium at its quarters, and a place before the plaque and each inscription;
  - the hall down its axis between the tables and along both aisles;
  - the gallery at its quarters;
  - the mezzanine, the bridge and the balcony (upstairs);
  - the antechamber, and seven round the installation;
  - the garden's terrace, walkway, platform and east path;
  - Concepts at its quarters.
- Behaviour:
  - Selecting a circle walks there, up the stair when it is upstairs.
  - A click on the floor goes to the circle nearest the point clicked.
  - A drag anywhere looks all round.
  - The wheel draws the view in or out instead of walking.
  - A swipe on a phone only looks.
  - Circles fade with distance, hide the one the visitor stands on, and brighten under the pointer.

### The installation (`synaptic.ts`, `face_particles.py`)
- The face:
  - It has no border: beyond an uneven inner edge its weight falls away, and particles bleed out past it.
  - Ink drips run down from the lower face and the jaw and keep running.
  - The eyes glow blue, found in the painting by the script.
  - 34,000 particles in `face.bin`, seven floats each.
- Her hair: 720 strands (260 on phones) from the head's edge, carried by a slow swirl round the column, up and down the
  whole room, fading as they go.
- The crow at the base:
  - In pixels, 3.4 cm square, built from simple volumes (body, head, heavy beak, fanned tail, wings, legs). No image is
    used.
  - One half is its surface, dark with a blue-violet sheen. The other is cut away: the section is drawn as a pixel field
    in red with a hatch, the skeleton bright.
  - Architectural fragments fly off the section into the face, turning and dissolving as they arrive: cubes, arches,
    columns, stairs, windows, pediments, beams.
- The column, far more detailed:
  - Four more lines to every flute in 6 cm segments.
  - A ring of its section at every module, with the module's value.
  - Vignola's construction of the entasis beside it.
  - An entablature fragment over the capital (three fasciae, frieze, cornice with dentils), its ends coming apart.
- The notation:
  - Twelve wireframe Platonic solids with their radii.
  - A grid plane behind the face.
  - Construction lines through the eyes and the axis, with ticks.
  - A node-and-arrow diagram.
  - A net of connected points.
  - About 140 fractions, decimals, angles and datums set through the room, a few recomputing.
- Lasers: 30 beams from the wall to the eyes, the capital, the crow or across the room, red, white and cyan. Seven line
  weights from 2 to 28 mm, never thinner than a pixel.
- The chamber (baked): a slot of red light behind a low dark lip runs round the foot of the wall. The wall rises out of
  a red glow that fades upward, with the source unseen (after James Turrell).

### The hall's models (`models.ts`)
- The models:
  - Five interpretive models drawn by the site, each in front of its own project's image. The hall was re-hung for
    this, and the tables and the Javits plinth moved in the bake.
  - They are Mercedes-Benz Stadium (1:350), Longgang (1:300), Zhumadian (1:450), Guangzhou (1:450) and the Javits
    expansion (1:200).
  - Their forms are read from the owner's images of the projects; they are not survey models.
- Made as a model maker would:
  - white massing on a base board with its streets scored in;
  - clear acrylic glass with its mullion grid drawn fine;
  - roof ribs, fins, space frames, petals, the halo board and small trees;
  - floors lit warm behind the glass, with city blocks' windows lit, glowing after dark.
- Each can be selected: the first click brings the visitor to it, the second opens the project.

### The garden (baked)
- The planters stand 6 in (0.15 m) above the water.
- The green wall is now board-formed concrete. The bake lights it as its own group; the site lays the boards over it at
  their real size (150 mm boards in staggered 2.4 m lengths, hairline joints, tie holes on a 600 x 450 mm grid).
- At its foot: a narrow gravel bed with a few low grasses between the uplights.
- The court's light map now covers the whole extended garden. The far planters and the back wall had fallen into the
  low-resolution exterior map in v10.

### The opening (`swarm.ts`)
- The swarm:
  - At the film's hand-over, 320,000 hairlines (90,000 on phones and the low profile) are flung out in every direction
    round the visitor, turning and travelling.
  - Within about a second and a half each folds onto one of the museum's edges, giving up its light as it lands.
  - They are generated on the GPU from their index alone, with no geometry stored.
  - Each is one pixel at under a twentieth of a line's light: as fine as a line can be drawn (a line cannot be
    thinner than a pixel).
  - Against the roughly 250 segments of the drawing, they are about 1,300 times as many on a desktop and 350 times on
    a phone.
- The drawing is finer still (0.22 px half-width) and complete in about 1.6 s (3.0 s before).
- The light comes in from 3.0 to 4.4 s, with the music's release. The sequence lasts 5.0 s (6.4 s before).

### From the owner's inspiration sheets ("use the inspiration")
- The round room lit from above, in the interiors sheet (no. 7), and the shafts falling through the dark (nos. 8, 11).
  The chamber's red cove already answers the room. Fourteen fine shafts of light (seven on phones) now fall from the
  ceiling round the installation, each landing in a soft pool on the floor; they stand still while everything else
  moves. Each destination circle holds a faint pool of light within its ring.
- The hand-drawn sheet's construction lines: over half of the swarm's lines are the museum's own edges drawn long past
  both corners, a little off their place, sliding and shortening onto the true line as a draughtsman's line settles.
  The rest come in loose from anywhere.

### Tests
- Walks (nav2): all pass on the new bake. Up the stair to the mezzanine, over the bridge to the balcony, down to the
  chamber floor, out along the walkway to the platform in the pond, back to the terrace, and up to the mezzanine.
- Destinations (new test): 61 circles, 4 upstairs.
  - Clicking a circle on screen walks there; one on the mezzanine, selected from the gallery floor, is reached up the
    stair.
  - A floor click ends on a circle.
  - The wheel changes the field of view (56 to 70 degrees) and moves nothing.
- Journey (qa3): passes.
  - The tour has 77 stops over 610 m.
  - Look-around works in seven spaces.
  - The plaque's reading view opens and closes.
  - The Javits model, now before the end wall, focuses on the first click and opens its project on the second.
  - The compass reaches all five places.
  - One page load, no errors.
- Memory (mem8, emulated): desktop peak 451 MB (402 before), from the larger garden light map and the walls' own map.
  Phone peak 385 MB (350 before). No context lost.
- Screenshots of every changed room in both modes, the models, the chamber, and the opening at fixed moments. Fixes
  made after looking:
  - a numeral near the balcony filled the corner, huge and mirrored (labels now keep clear and fade up close);
  - the crow read as a white bird (now dark, with a heavier beak and longer tail);
  - the swarm piled into a glare where it landed (each line now fades as it lands);
  - the sun's glint on the calmer water was too strong.

### Known limits (v11)
- The watercolour is about nine times its former area, not ten (the wall's width).
- The face reads as a face from the balcony and the chamber's east side. From the far side it is a cloud of points, by
  design.
- The emulated browser runs at 1 to 5 frames a second, so the swarm's motion and the walks' pace could not be judged
  there. A real device is needed for both.

## 2 January 2027 (v10): the owner's second refinement pass

One brief from the owner (18 points), taken in full. One bake on an RTX 4090 (996 s at 224 samples; the pod at most $0.49; GPU spend to date about $5.92 of the approved $6, so
there is no room for another bake under this approval). Tests ran in Chromium with
a software GPU (SwiftShader) against the static build: they show function, layout, memory and relative cost, not real
frame rates. No real device was available.

### The Architecture hall
- **Removed at the owner's request:** St. Anthony Athletic Complex, Foothill Recovery Outpatient Center, and the two
  other projects that had no image, Tysons Galleria and Penn Street Withdrawal and Recovery Center (`arch_w6`,
  `arch_w9`, `arch_e4`, `arch_e10`). Their frames are gone from the bake; the remaining sixteen wall slots keep their
  names and are spread evenly along the two walls (`museum4.py`, `WEST`/`EAST`).
- **Every image on the walls is a watercolour.** The nine listed projects whose photographs hung as photographs (the
  "several in the back") and the Marriott Marquis now hang watercolours made after those images by
  `tools/museum/watercolour_drawings.py` (photo mode: the image's own edges and colours, no invented geometry; outputs
  `private/projects/*/NN_wc.jpg`, git-ignored, and `photos/marriott-marquis-dc_wc.jpg`). `exhibits.json` gives each
  image a `wc` path; the wall hangs it and falls back to the photograph only if it fails to load. Opened, a project
  still shows its original images. The Marriott's wall credit reads "Watercolour after a photograph by APK, CC BY 4.0,
  Wikimedia Commons" (the licence allows adaptation with credit). Where a project's first image made a weak watercolour
  (aerials, crowds), a stronger one leads: Governors Lake 04, Atlanta United 02, Savannah 02.

### The Art gallery
- The wall's horizontal reveals (construction joints at 3.6 m and 7.2 m) are removed.
- All works much larger: the opener 2.6 m square, the main wall's squares 1.8 to 2.3 m, the stacked pair 1.55 m, the
  Ink Rain trio 2.1 m tall, the long painting 3.8 x 2.85 m, the antechamber's four 1.3 m, the mezzanine's 2.2 and 1.8
  m. Cathedral on Oak stays at 1.83 m (6 ft) and the watercolour at 0.91 m (3 ft), the sizes the owner set in the
  previous brief.
- The works now hang at about twice their listed sizes (36 x 36 in shown at 1.8 to 2.3 m). At the owner's decision
  (2 January 2027) the labels keep the works' real dimensions: the hang's scale is a curatorial choice, the label is
  the object's fact.

### The garden
- The pond runs out past the canopy, 36.7 x 26.4 m, with thirty-six planters on a regular 6 x 6 grid (6.6 x 4.5 m):
  warm-white concrete, a 10 cm rim 8 cm above a bed of gravel, a shadow gap and a concealed line of light at the
  waterline, two uplights and a spot in each (The Dark). A floating walkway runs up the door's aisle to a platform in
  the middle of the water.
- The trees are thin, delicate young olives (`olive.py`: `girth`, `stems`, `leaf`, `spread`): one or two slender stems,
  small leaves, an open crown, 4.4 to 5.3 m tall, uplit.
- The green wall (3.05 m, 10 ft) closes the garden on three sides, washed from below.
- The water (`world.ts`, `waterMaterial`): a deep blue body and a slightly bluer sky in it, and lights in the water, a
  warm glow at the foot of every planter of the grid (read from `world.json`'s new `pond` record), strong in The Dark,
  faint by day; the baked line of light runs round the pond's edge under the water.

### The installation (`synaptic.ts`)
- The white arch the owner saw was the ivory Roman vault (the anamorphic arch went earlier): removed.
- Around the column, 120 glowing strands (aqua, cyan, some copper, as the earlier installation) wind loosely up and
  down it; its lines are brighter.
- 28,000 particles make the column: above the dissolution each keeps arriving out of the air and settling on the
  surface; below it they leave.
- A woman's face, 3.4 m tall, in 30,000 particles beside the column, turned to the balcony: the face of the owner's own
  painting *Ink Rain, Facing* (work_20), converted by `tools/museum/face_particles.py` into `installation/face.bin`
  (703 KB). One half holds; the other disintegrates into the column and the strands. (A public-domain marble head from
  The Met was the first idea; its image host is not reachable from this environment, and the owner's own face is the
  better choice.)
- The drawing come loose from its sheet: glowing datum lines at chosen levels with elevation markers and their values,
  broken level rings about the column, two section cuts across the floor with bubbles and arrows (A-A, B-B), a
  dimension up the column (8.680), the floor's grid with its bubbles, and perspective lines rising from the floor's edge
  toward a point above the capital, fading out before the ceiling.
- Nine draw calls (was six); phones get about half the strands, particles and lines.

### Interface
- The compass: INSTALLATION sits at the foot of the square (on phones as on desktop), the square lifted clear of the
  screen's edge and a phone's home bar.
- The light control is a light bulb in hairline and nothing else: drawn out in The Light, glowing warm in The Dark. Its
  words remain for screen readers and as a tooltip.
- The granite plaque is upright: 2.5 x 4.0 m (the same monumental scale), its text in two columns; the tour's view
  steps back to take in its height.

### Concepts & Houses
Seven of the twelve residences redesigned and re-rendered (`tools/museum/houses.py`, CPU Cycles): desert houses in Palm
Springs, La Quinta and Joshua Tree, a hillside house in Bel Air, the coastal bluff in Pacific Palisades, the canyon pad
in Trousdale, townhouses in Beverly Hills; no generic lawns remain. All twelve are labelled "Conceptual design study";
no client, award or construction is claimed. Plants Poly Haven does not have (Joshua tree, yucca, agave, ocotillo,
barrel cactus) are modelled procedurally; v1 images are kept in `private_backup/concepts_v1/`.

### Tests
- Walks (nav2): all pass. Up the stair to the mezzanine, over the bridge to the balcony, down to the chamber floor,
  out along the new walkway to the platform in the middle of the pond, back to the terrace, and up to the mezzanine.
- Journey (qa3): passes. The tour has 76 stops over 614 m (four fewer, the removed projects); every required stop is
  present. Look-around works in seven spaces (21-22 degrees, nothing opens by accident). The plaque's reading view opens
  and closes. A model focuses on the first click and opens on the second. The compass reaches all five places,
  Installation included at its new place. One page load, no errors.
- Memory (mem8, emulated): desktop peak 402 MB (436 before), phone peak 350 MB (339 before), no context lost.
- Compass layout, desktop and phone (iPhone 13 emulation): INSTALLATION under the square, clear of the edge; the bulb
  glows in The Dark.
- Screenshots of every changed room in both modes (the hall, the hang, the garden, the installation from the balcony
  and the floor, the plaque). The first garden views showed the water's swell breaking reflections into zigzags at this
  size; the swell was halved, and the night water given pool lights and a deeper blue, and checked again.

### Known limits (v10)
- The Governors Lake images are renderings (as their captions say); their watercolours read less well than the others
  (aerials, crowds). The Savannah aerial and some interiors are faint.
- The face reads as a face from the balcony and the chamber's east side; from the far side it is a cloud of points, by
  design.
- No real device was available: phones were emulated.

## 2 January 2027 (v9): rendering upgrade, and the owner's refinement brief

Two briefs from the owner, taken together: the "photorealistic rendering engine upgrade" and "advanced architectural,
artistic, rendering & experience refinement" (15 sections). One bake on an RTX 4090 (669 s, at most $0.32; GPU spend
to date about $5.43 of the approved $6). Tests ran in Chromium with a software GPU (SwiftShader) against the static
build: they show function, layout, memory and relative cost, not real frame rates. No real device was available.

### Rendering audit (before)

three.js 0.187 on WebGL2, one renderer, custom shader materials throughout. Light is Cycles path-traced global
illumination baked into log-encoded 8-bit light maps (WebP), streamed per room; a day bake and an Exhibition (The
Dark) bake per room. Every material tone-mapped itself (AgX) into an 8-bit target: no HDR image, no bloom, no
grading. 4x MSAA on desktop, adaptive pixel ratio. No reflections (the mirror pass was removed on 25 December for
cost); water had a planar reflection in the garden only. Geometry is meshopt-compressed (gltfpack), vegetation is
instanced. Baseline: 91-123 draw calls a frame, 78k-171k triangles, 257-455 MB of textures, peak 456 MB.

### Rendering (implemented)

- **HDR image** (`post.ts`): the world renders linear radiance into a half-float target (4x MSAA on desktop). One
  pass finishes it: bloom from only the brightest light (a six-level mip chain with soft knee and Karis averaging;
  the threshold sits above a lit wall, lower in the dark chamber where the sculpture is the brightest thing), AgX,
  an art-directed grade for each light (The Light: neutral, a breath of warmth in the highlights; The Dark: cooler
  shadows, warmer highlights, a little more contrast, a deeper vignette; contrast that leaves shadow detail alone),
  and a fine dither against banding.
- **Exact colours where they matter**: surfaces authored in display values (plaques, lettering, the granite) pass
  through the exact inverse of the tone curve, so they finish unchanged. The artworks are multiplied in after tone
  mapping, with a depth test of their own and edges resolved to the pixel, so their colours stay as photographed.
- **Reflections** (`probes.ts`): a box-projected cube probe for the room one is in (256 px, half float, mipmapped),
  refreshed one face at a time on desktop. Exceptionally low on the matte floors (about 1% straight down, a few per
  cent at grazing, very soft: no gloss); a soft dark-mirror on the granite; the room in its glazing (faint by day,
  the lit gallery in its own windows at night).
- **Water**: crossing swells as slopes (no repeating texture), Fresnel, the sun's glint by day, underwater light.
- **Depth of field** (desktop): only while a work is in focus and the visitor stands before it.
- **Graphics profiles**: high (desktop), medium (phones and small screens: HDR, lighter bloom, no MSAA, probes
  captured once per room and light), low (the previous path). `?gfx=high|medium|low` overrides; without half-float
  render targets the site falls back to low.

### Rendering (evaluated, not adopted)

- **WebGPU, Babylon.js, React Three Fiber**: no demonstrated advantage for a scene whose light is baked; porting
  some thirty custom GLSL materials to TSL/WGSL would risk regressions for no visible gain. WebGL2 is kept.
- **SSAO/GTAO, real-time shadows**: the baked Cycles light already contains ambient occlusion, contact shadows and
  bounce; screen-space AO would darken it twice. Nothing in the museum moves but the visitor and the installation
  (which is light).
- **KTX2 light maps**: tested with a WebAssembly Basis encoder (`ktx2-encoder`), decoded with three's own
  transcoder and compared in light values. UASTC: 0.7% mean error but 11x the download (1,343 KB against 118 KB
  for one 2048 map); UASTC with RDO: barely smaller, 1.9% error; ETC1S: 2.7x the download and 8% error with
  blotches of up to 1.5 stops in places. GPU memory is within budget, so the WebP light maps stay.
- **More volumetric light**: the existing shafts of sun are kept; more haze would read as fog.

### The owner's refinement brief

- **§1 Granite plaque**: four times its area (4.4 x 2.5 m), 38 mm off the wall, continuous warm backlight (a glow
  that blooms at night), text in the site's light faces (Jost heading, Cormorant Garamond Light) in three centred
  columns of about 55 characters, deeper stone (feldspar crystals, veils, quartz flecks), a polished arris.
- **§2 Inscriptions**: removed from above the portals; each on the wall to the right of its portal as museum wall
  text (gallery name over a hairline, the sentence in light serif, graphite letters, the texts verbatim).
- **§3 Art Gallery**: re-hung with a hierarchy of scale. Display sizes are exhibition sizes; works.json keeps the
  recorded dimensions. Cathedral on Oak at 1.83 m (6 ft) alone on the double-height wall in a float frame (no white
  mat, its wood kept); the watercolour at 0.91 m (3 ft) centred alone on the end wall under the mezzanine; the opener
  1.6 m; the Ink Rain trio 1.45 m high as a close row; Frame Before Form 2.4 x 1.8 m; an intimate scale under the
  mezzanine; the Dali-inspired portrait (8 x 10 ft) kept above. Picture lights open to each work's size.
- **§4 Installation** (`synaptic.ts`): The Architecture of Air rebuilt: a wireframe Corinthian column (24 flutes,
  entasis, two tiers of acanthus, sixteen volutes, abacus with fleurons) dissolving below its middle into measured
  fragments, plan construction and points; a coffered Roman barrel vault with a groin at the column, coming apart at
  one end; an incomplete coffered dome (28 ribs, five rings) cradling the capital, its oculus framing the capital as
  a true circle from the balcony only; connective white lines; small thin numerals (the geometry's own coordinates,
  ratios, angles, golden-ratio powers) legible only up close. Six draw calls. The white arch that aligned from the
  entrance was removed at the owner's request. The new narrative, verbatim; selecting the installation twice opens it.
- **§5 Residences**: see below.
- **§6 Architecture Gallery**: the exhibition drawings re-made in ink and watercolour (`watercolour_drawings.py`;
  fine line hierarchy, sparse hatching, muted washes, white paper left). Photographs and technical plates untouched.
  The outputs are the owner's private material and are not in the repository.
- **§7 Garden**: one continuous reflecting pond; six planters with olive trees (shadow gap at the waterline, warm
  line of light at the base, uplights); a terrace along the glazing and a floating slab to a platform with a bench
  (the walkable route; water and planters block); a 3.05 m green wall with uplights; underwater light; The Dark's
  sky a late evening with orange well up the sky; olive trunks and crowns uplit.
- **§8 Stair**: floating treads on two slender dark steel stringers, warm light under every third tread, slim dark
  bronze handrails on frameless glass in recessed channels.
- **§9 Opening**: the drawing spreads from the film's own last lines as wavefronts from several places at once,
  construction rays rush out and vanish, the complete wireframe holds a moment, then materials and light emerge;
  free at 6.4 s after the hand-over (was 9.6 s); hairlines kept continuous.
- **§10 Music**: "The Line" (`tools/music/piano_score.py`; details in `site/public/museum/sound/score.json`). The
  film's own track (sound design, no music) is replaced: the score starts with the film, its release lands at 19.40 s
  as the wireframe sweeps across the black, and the museum's stems begin at 27.5 s, phase-aligned at the place's mix.
  Piano samples: Salamander Grand Piano V3 by Alexander Holm, CC BY 3.0 (credited in Contact and the text version).
- **§11 Compass**: a hairline square plan of the atrium; ATRIUM at its centre with the light control beneath (a
  faint glow); Architecture north, Art west with the Installation beyond, Concepts east; touch areas widened.
- **§12 Detailing**: exceptionally low floor reflectivity; construction joints in the double-height concrete; the
  existing reveals, shadow gaps, coves and glazing channels kept.

### Tests (Chromium with a software GPU, against the static build; scripts in the session scratchpad)

- Walks (nav2): ground to mezzanine by the new floating stair, bridge, balcony, down to the chamber floor, to the
  garden's slab, to the platform in the pond, along the terrace, back up to the mezzanine: all arrive, levels right.
- qa3: tour of 80 stops (591 m, 291 points on the upper level) including the garden's slab and platform; look-around
  anywhere on screen 21-22 degrees in seven spaces (nothing opens); the plaque's reading view opens and closes; the
  Javits model focuses on the first click and opens on the second; the square compass reaches all five places;
  one page load, no errors. Scroll tour: climbs to 6.44 m and reaches the balcony.
- Works open and close in the HDR path (the viewer reads the finished image); depth of field was verified only as
  code paths, not visually on a moving visitor.
- Memory (mem8, five stops in both lights): desktop profile peak 436 MB (v8: 388), phone profile peak 339 MB (v8:
  313; with the reflection probe it was 434 MB, so phones have no probe); no context lost; one page load.
- Cost per frame (software GPU, relative only): desktop profile 139-203 draw calls, 223k-437k triangles, 0.96-1.44 s
  a frame in this emulator (baseline 91-123 calls, 0.69-1.01 s); default profile 100-200 calls, 0.71-1.06 s.
- Before/after sheets from ten identical viewpoints in both lights (scratchpad `qa/final/before_after_*.jpg`).
- Audio (no sound can be heard here): the score starts with the film (video muted), stays within 30 ms of the
  picture, the stems are scheduled at 27.5 s at the place's mix, nothing restarts through the hand-over.

### Known limits (v9)

- Nothing was verified on a real device or a hardware GPU; frame rates above are an emulator's.
- The new residences (section 5) are produced by a separate, CPU-bound render job; the preview carries them only
  once that job has finished and its results have been reviewed.
- The music was judged from measurements and spectrograms, not by listening; the piano is a good sampled instrument
  (Salamander), not a studio recording. The new sound files total 10.7 MB across both formats (a visitor downloads
  about 5 MB, less than the previous stems).
- Reflections are desktop-only. The green wall is a procedural planted surface in the bake, not modelled leaves.
- Two exhibition drawings (gz_canopy, mbs_skyline) are weaker in the new watercolour style (dense glazing and steel
  lattices are suggested rather than drawn).

## 1 January 2027 (v8): architectural refinement, curatorial content, experience

The owner's brief "Architectural refinement, curatorial content & experience upgrade" (16 sections). Two bakes on an
RTX 4090 (at most $0.19 and $0.22; GPU spend to date about $4.43 of the approved $6). The first bake showed the
mezzanine and bridge floors black: `bake4.py` deleted every upward face above 3.2 m as "roof tops nobody sees". The
upper level's floors are now kept. The stair was built inside out and is now made from its profile's winding.

### Controls (critical items)
- **Look-around anywhere** (§14): after any scroll, the scroll route took the gaze back every frame, so a drag did
  nothing. Only a click on the floor (which leaves the route) restored it, hence "works only over the floor". The
  visitor's own look now rides on the route's gaze (`lookOff` in `main.ts`). Drag threshold 7 px; a drag never
  selects. Tested in the gallery, mezzanine, bridge, balcony, garden, installation and atrium: 21–22° per drag
  everywhere, nothing opened.
- **Faster movement** (§13): walking about 60 % quicker (cruise 2.4–6.5 m/s), the route 5.5 m/s and 2 m a wheel notch,
  arrow keys 2.8 m/s (5.0 with Shift).
- **Wheel jumps** (§13): Architecture, Art, Concepts, the Installation and the Atrium fade out (0.34 s), place the
  visitor at the gallery's composed view and fade back in (0.5 s): about 1 s in total. Sound is continuous and the
  controls are free at once. A work in another room, or more than 28 m away, fades there rather than walking.
  Walking between rooms is unchanged.

### Content
- **About** shows the owner's biography verbatim (`projects.json` → `about`).
- **Biography plaque** (`entrance.ts`) on the atrium's east wall, on the right on the way to the Architecture Gallery:
  - Polished deep black granite, 2.2 × 1.26 m, 30 mm thick, standing 38 mm off the wall.
  - A continuous soft backlight around its edges.
  - The text inlaid in white, in two columns of about 75 characters.
  - The stone has a faint mineral grain and a controlled sheen.
  - Selecting it opens a granite reading view; Escape or Close returns.
- **Inscriptions** above the three gallery entrances: dark bronze letters a few millimetres off the wall, with a fine
  shadow beneath. Architecture over the north portal (0.2 m capitals); Art and Concepts over the side portals (0.16 m).
  Each gallery's name now hangs above its inscription.
- **The Light / The Dark**: the modes are renamed everywhere; the word Exhibition is gone from the interface.
- **The Architecture of Air**: the owner's title, subtitle and curatorial text on the installation's plaque, its
  label and its panel.

### Architecture (`museum4.py`, baked)
- **Art Gallery**:
  - Double height (10.5 m; the courtyard canopy keeps 6.5 m).
  - The glass rises the full height, with a transom where the canopy meets it.
  - A mezzanine 8 m deep at its west end, at 4.8 m, carried on two slender columns.
  - A frameless glass guard with a stainless cap rail, a fine reveal and a line of light in the slab's edge.
  - A two-flight folded-plate stair of white concrete (14 + 14 risers, 171 × 300 mm) with a landing, against the glass,
    with raked glass guards.
  - A glazed door (2.4 m) to the garden.
- **The bridge** leaves the mezzanine through the end wall. It crosses a new 8.6 m antechamber on the drum's axis, with
  two slots of sky along its walls, and lands on a balcony inside the installation chamber 4.2 m from the sculpture's
  axis. It is a 0.22 m deep steel box with frameless glass guards, a line of light in each guard's channel and shadow
  gaps at the edges. The antechamber's drawings are lit from the bridge's soffit.
- **Installation chamber**: 11 m high (36 ft; it was already 9 m, so it now exceeds the brief's "about 20 ft" to take the
  balcony). The sculpture is half as tall again and a fifth broader (`synaptic.ts`), centred at 5.0 m.
  - Burnt orange and muted amber gather low, on the strands converging on its lowest node and on the lower fragments'
    edges.
  - Violet and deep translucent purple gather high, about its two upper nodes, on the upper fragments and on the
    translucent planes there.
  - Teal stays between. The nodes of each family glow in its colour.
- **Garden** (the courtyard outside the Art Gallery):
  - A long rectangular reflecting pond of dark water (36.4 × 3 m), with precise 0.3 m concrete coping and a dark basin.
  - A floating slab crosses it from the door, and a platform reaches into it.
  - Four olive trees in square beds with low concrete walls, under the canopy's openings, each with two flush
    uplights.
  - Three long floating concrete benches, a low wall along the north edge, and paving with joints aligned to the
    mullions.
  - The landscape beyond is pale gravel with twelve more olive trees; the boulders and the dense planting are gone.
- **Olive trees** (`olive.py`): Poly Haven has no olive tree, so they are generated:
  - Two or three fused stems winding round one another.
  - Open crowns of sprig cards with narrow leaves, dark grey-green and silver.
  - Bark and leaves painted with numpy: nothing downloaded, nothing licensed.
- **The pond in the browser**: real planar reflections (sky, building, olives), drawn only while the garden or the Art
  Gallery is underfoot. In The Dark, a warm underwater line glows along both long edges. The olives' uplights are a
  warm wash up the trunk and under the crown, in the plant shader (no extra lights).
- **Architecture Gallery model**: the first table is now a plinth with a massing model of the **Javits Center
  Expansion** (the project on the hall's end wall), at about 1:200. It is read from the project's aerial and street
  photographs (`site/public/museum/private/projects/javits/`):
  - The grey hall with horizontal fins.
  - The upper level with its band of glass.
  - The rooftop terrace, farm plots and glass pavilion with its folded roof.
  - The tall glass corner on 11th Avenue.
  - The existing building to the south as plain context.
  - It is labelled as interpretive, not a survey model. It is lit by its own spot and glows in The Dark.
  - Selecting it walks the visitor to it with a label; selecting it again opens the Javits project.
- **Detailing**: shadow gaps at the mezzanine's walls, a reveal at the glazing's head, stainless rails, the stair's
  folded plate and guards, the door's frame let into the floor, paving joints, plinths set on recessed dark bases.

### Art (§10)
- **The owner's paintings at true size**: 36 in, 0.914 m; they had been shown at about 1.9 m. Hung with varied rhythm
  and height:
  - On the double-height wall: a single, a triptych, a stacked pair and a single.
  - Two on the mezzanine's wall.
  - One on each end wall.
  - Four in the antechamber.
- **The Persistence of the Gaze** (8 × 10 ft): cropped to its canvas, with the paper cup removed by filling that small
  area from the adjacent red field. Hung high on the end wall above the mezzanine (3.05 m high, its width from the
  photograph). It is seen down the whole gallery and face to face from the mezzanine, lit by two crossing spots.
- **New artwork** (the owner's Art folder, uploaded as a zip; originals kept in the git-ignored `private_backup/`): eleven
  images. Four were already in the collection and are not repeated: IMG_0929 = work 01, IMG_0931 = work 03,
  IMG_0936 = work 06, and IMG_0938 = work 08. IMG_0938 is that drawing photographed upside down; the signature, at
  lower right on all the owner's paintings, confirms work 08's orientation. The other seven are works 18–24, prepared
  as the others: colour converted to sRGB, at most 2576 px.
  - Only two needed cropping: *Ink Rain, Facing* (strips of wall at its left and right edges) and *Ochre Dome, Violet
    Shadow* (a grey strip at the paper's edge). The rest were already tight to the work.
  - The works and where they hang:
    - *Frame Before Form* (a large black-and-white canvas): alone before the mezzanine.
    - *Cathedral on Oak* (ink on a tall oak panel): alone under the mezzanine.
    - *Ink Rain, Facing*, *Turning* and *Remembering* (three portraits, acrylic and spray paint): a close row on the
      double-height wall.
    - *Notebook of Cities* (sketchbook pages) and *Ochre Dome, Violet Shadow* (pen and watercolour): small, on the
      mezzanine between its two paintings.
  - Titles, media, descriptions and sizes are written from the photographs and are marked provisional. Sizes are read
    from proportions: "to be confirmed" in `works.json`.
  - 23 works in all. In a close row a plaque that would touch its neighbour sits beneath its work. The plaque atlas
    now holds 70.

### Surfaces and stability (§6, §12)
- **Floor**: the grazing sheen almost removed (no mirror), with a broad soft variation of tone at real scale.
- **Walls "pixelated when moving"**, two causes:
  - The light maps were sampled bilinearly, so their texels showed up close. They are now sampled with a cubic
    B-spline, with `textureGrad` so mip selection stays right at texel borders.
  - A screen-space dither stayed fixed on the screen while the walls moved beneath it, so the grain swam. It is gone;
    the bake dithers when it encodes.
  - Adaptive resolution now steps down only below 30 fps for 4 s (phones floor at 0.85).
- **Foliage**: alpha-tested leaves vanished into smaller mipmaps at a distance. The sprigs are fuller (15 % coverage,
  stable through every mip level) and alpha rises with the mip level in the plant shader.

### Two-level navigation
- **Grid**: the collision grid has a second layer (`grid_up.png`): the mezzanine, the stair's flights and landing, the
  bridge and the balcony. The two layers share the stair's foot.
- **Walker**: stands on a level and keeps to the floor nearest its feet, climbing the stair as the floor leads.
- **Pathfinding**: A* runs over cells × levels; taut paths are traced level to level.
- **Picking**: a click finds the first floor met from above, on either level, bounded by the first solid surface along
  the ray (glass lets it through, to the garden).
- **The scroll route** carries its level: from the gallery it climbs to the mezzanine, takes in its two works and the
  portrait, crosses the bridge to the balcony, and returns down the stair. The garden is now on the route: door, slab,
  platform.
- Context-loss recovery keeps the level.

### Tests (Chromium with a software GPU, against the static build)
- **Navigation, `nav2`**: every walk ends where it should:
  - Ground → mezzanine (eye 1.65 → 6.44 by the stair).
  - Mezzanine → bridge → balcony.
  - Balcony → chamber floor (back over the bridge and down).
  - Chamber → garden slab (through the door) → platform → mezzanine.
  - Picking: a ray from below toward the mezzanine's soffit picks nothing; from the mezzanine it picks the gallery
    floor; the mezzanine floor picks level 1.
- **Tour**: 71 stops over 564 m. Scrolling from the stair stop climbs to 6.44 m, reaches the balcony (x −70) and comes
  back down.
- **Look-around, `qa3`**: works in seven spaces. The plaque's reading view opens (Biography, 8 paragraphs) and Escape
  closes it. The model's first click focuses it, the second opens Javits. Reading view without horizontal overflow on
  desktop and iPhone 13.
- **Memory, `mem8`**: GPU textures 195–305 MB, peak 388 MB (v7: 444); context lost 0; one page load; no errors. This
  covers the atrium, the gallery, mezzanine, bridge, installation, garden with reflections, Architecture, Concepts, and
  The Dark.
- **Wheel jumps**: land at each gallery's composed view with the controls free. Their real-time length cannot be
  measured in the emulator (2–10 fps): by design it is 0.34 s + 0.14 s + 0.5 s.

### Known limits (v8)
- The new works' media and sizes are provisional until the owner confirms them.
- The olive trees are generated, not scanned. Seen close, their crowns are cards.
- The mountain beyond the garden (the landscape's far hill) reads large now that the planting is sparse.
- The pond's reflection is a planar mirror at floor level. It costs a second render at half resolution (a third on
  phones), and only while the garden or the Art Gallery is underfoot.
- The installation chamber is 11 m (36 ft), taller than the brief's "about 20 ft".

## 31 December 2026 (v7): pre-launch refinement

Two briefs in one pass: the light of the owner's "Interior Museum Inspiration" images (30 December), then the
pre-launch brief (stability, movement, the opening, landscape, SYNAPTIC CONVERGENCE, lighting modes, plaques, QA).
One new bake (RTX 4090, 775 s, at most $0.25; GPU spend to date about $4.01 of the approved $6).

### Bugs found, their causes, the fixes

- **A walk that reached its goal could never end, so the work chosen never opened** (`nav.ts`).
  - *Cause:* the walker's look-ahead divided 0 by 0 when the body stood exactly on the goal. The point became NaN,
    the speed NaN, and the arrival test (`speed < 0.3`) was never true. It needs the last step of a walk to land
    exactly on the goal, which happens when a frame takes long (a slower device, or a work's images uploading
    during the walk). Reproduced on the Javits frame from the hall's entrance; the walk froze about 10 m short.
  - *Fix:* no division by zero; a speed that is not a number is reset; a walk that makes no progress for two
    seconds ends where it is, so nothing waiting on it waits for ever.
- **A lost WebGL context reloaded the page, which put the visitor back at the opening film** (`main.ts`).
  - *Cause:* when the GPU driver resets or the browser reclaims graphics memory, the site called
    `location.reload()`.
  - *Fix:* drawing pauses, and when the context returns every texture is refilled in place from its source
    (`gpu.ts`: every texture is registered with the way to remake it). The visitor keeps their position, view,
    lighting mode and any open work. If the context never returns within 10 s, the page reloads but resumes at the
    same place without the film (`sessionStorage`).
- **Graphics memory had grown back to about 650 MB in the atrium** (the cause of most context losses).
  - *Cause:* every plant's colour, normal and roughness maps at 1024 px (386 MB), wall cards drawn at 1600 px, and
    their canvases kept in memory.
  - *Fix:* groundcover and grass maps at 512 px, roughness maps at 256, normal maps at 512 (plants 386 → 127 MB);
    wall cards at 1024 px (1400 for the 7 m end frame) with their canvases freed after upload.
- **Back (or a trackpad's swipe) after closing a work walked the visitor to another room.**
  - *Cause:* opening a work pushes a history entry; closing it only rewrote that entry to the room's address, so
    the next Back stepped to an older address and the hash router walked the visitor there.
  - *Fix:* closing takes its own entry off again; the router ignores the change it causes; an address for the room
    the visitor is already in moves nobody; the page root has `overscroll-behavior: none` (no swipe navigation).

### Light (the inspiration images)

Each room has its own light; the walls stay one pristine matte white and the floor stays non-reflective.
- **Atrium:** one shaft of sun through the lantern (from the west, 64°), striped by the lantern's fins, landing in
  the north-east quarter; the lantern's sky at a quarter.
- **Architecture hall:** a line of sun down the crown slit (from the north, 70°), broken into bars by the fins,
  over the tables and models; the vault dimmer, so the picture lights read as pools.
- **Gallery:** the low garden sun through the glass, warmer; less sky in the slot.
- **Concepts:** the fin grid under glass replaced by a solid ceiling with seven octagonal light wells; pools of sun
  (the largest on the model table), a line of light at the foot of the curved wall, warm spots on the twelve houses.
- Sunbeams are collimated area lights (spread 1.5°) above each opening; measured in Cycles, their irradiance across
  the beam is power / area, so a strength S equals a sun of strength S (`museum4.py`, `sunbeam`).
- **The shafts seen in the air** (`beams.ts`): each opening carried down along its sun is an oblique prism; the eye
  ray is cut exactly against it and against the scene's depth (so the haze stops at what is in front), and the haze
  is gathered in a few dithered steps, broken by the fins' shadows, stirred by slow air. Added after tone mapping.

### Exhibition Mode (the lighting control on the wheel)
- Daylight / Exhibition, beside the installation on the wheel (or the L key). The place, the view and any open work
  stay as they are; the light fades over about four seconds, only once the room's exhibition light is loaded.
- The bake now writes a second, half-size light map per room with the daylight gone (sun, sky, sunbeams, the wells'
  skies) and only the artificial light on: picture lights on every work (gallery and antechamber added), lines of
  light at the walls' feet (atrium, passage, gallery glass, curved walls), the skylight slots as warm linear lights,
  uplights at the courtyard trees, and the white models glowing softly from within (their glow and its spill on
  the tables are baked). The site blends this over 5 % of the daylight; the sky goes to night, the glass and pools
  lose their sky, the plants' sun and sky dim and warm tree uplights come on; the shafts of sun fade out.
- Exhibition maps load only when the mode is chosen and leave the GPU when daylight returns.

### SYNAPTIC CONVERGENCE (`synaptic.ts`)
- The moss garden under the oculus is gone. The drum moved 7 m west and became a dark chamber (charcoal walls, roof
  and floor, no oculus): a thread of warm light at the foot of its wall and the sculpture's own glow (two hidden
  emitters in the bake, teal and amber, so the floor and wall carry it).
- An antechamber between the gallery and the chamber now holds the four drawings that hung in the drum (works 13,
  14, 9 and 15), two a side under their own spots: the light falls away as one walks in.
- The sculpture is original and procedural (fixed seeds): a fractured translucent core with fine outlines;
  filaments routed through seven synaptic nodes so they converge into bundles; incomplete ivory wireframe volumes
  and floor plates; tinted glass layers; copper arcs; an ember-warm nucleus; nodes and drifting particles. Deep teal,
  aquamarine and cyan with copper, amber and ivory. All drawn as light, no bloom pass; every movement is slow and in
  the shaders. Exhibition Mode raises its light by about a third.
- The scroll tour goes through the antechamber, into the chamber and once round the sculpture (13 stops facing it,
  looking up at it), then out; scrolling in the chamber joins that circle. A 2.3 m circle round it is kept clear
  in the walking grid. Its plaque (the owner's text) is on the chamber's wall to the right of the entrance.

### Plaques (`plaques.ts`)
- A plaque beside every work: centre at 1.42 m, 20 cm right of the frame. Only the records' own fields: projects
  (name, location, type, status), listed projects (name, location, type), artworks (title; medium and dimensions),
  houses (title, location, "Conceptual design study"). One atlas, one draw call; legible in both modes.

### The opening
- The drawing now grows: only the film's own axis and floor grid are there at the hand-over; floor edges run out
  from the axis, walls rise, the ceiling closes, then openings, apertures, glazing and the frames' proportions,
  each line drawn in under a second at its own moment (nearest first), overshooting its corner as a drafting line
  does and settling back. Lines condense to about 0.42 px within three seconds; 9.6 s in all (was 12.4); the light
  enters between 3.6 and 8.6 s. If the atrium has not loaded, the drawing waits before the light comes.

### Movement and quality
- The atrium bench is removed (scene and drawing). A walk eases in as it sets off; a look released in motion glides
  on and settles. Adaptive resolution: a device that cannot hold about 38 fps draws fewer pixels until it can.
- The courtyard's planting has three layers: moss, wood sorrel, periwinkle and celandine drifts under the trees and
  along the pools; ferns and soft grasses between; shrubs at the back; a third, multi-stemmed island tree (eight new
  Poly Haven CC0 models). Leaves let the sun through, each plant differs a little in tone, foliage darkens toward
  the ground, far planting takes a trace of the air.

### Phone (1 January 2027)
- In the installation chamber a swipe up goes on round the sculpture, a swipe down goes back, one viewpoint at a time
  (a phone has no wheel); the label says so on touch screens. Gestures are timed by their events' own timestamps, so
  a busy phone no longer takes a quick swipe for a slow drag. The chamber uses the night interface (ivory on dark).
- Measured on an iPhone 13 profile: pixel ratio 1.5, no multisampling, half-size light maps; 303 MB of textures at
  arrival, 428 MB peak; drag to look, tap to walk, the wheel, a work opened and closed by touch, the lighting switch
  and the swipe orbit (about 30° a swipe) all work, with no errors and no reload.

### Tests (Chromium with a software GPU, against a static production build; scripts in the session scratchpad)
- **Stability and memory** (`mem.js`: every room, four Architecture works with their images, two artworks, the
  installation with its scroll orbit, Exhibition Mode on and off, a house; two rounds): no lost context and no
  errors (two three.js deprecation notices). A separate run with a sentinel value on the page (rooms, a work closed
  with the browser's Back, the installation, Exhibition Mode) confirmed the page never reloaded. Texture memory, lighter tier: 368 MB at arrival, 227–330 MB in the galleries, peak 444 MB;
  the second round returns to the first round's figures (no leak). Desktop tier at arrival: 462 MB (was 647).
- **The stalled walk**: reproduced on Javits (froze about 10 m short, the work never opened); after the fix the walk
  arrived and the work opened every time (a direct run and both rounds of the stability run).
- **Back**: while a work is open, Back closes it and the visitor stays in the gallery; after closing, Back leaves the
  museum for the previous page, as a browser's Back does (it no longer walks the visitor to another room).
- **Works** (`works2.js`): the four antechamber drawings and a Concepts house: label on hover, walk, centred, open,
  close; no errors.
- **Installation orbit** (`orbit.js`): 40 scroll steps from the entrance: a full circle at 4.8 m facing the
  sculpture (looking up about 20°), then out through the entrance into the gallery; no errors.
- **Opening**: frames at 0.3–8.6 s after the hand-over: the line drawing grows and resolves into the lit atrium.
- **Wheel** on desktop and an iPhone 13 profile: the lighting control works in both modes; no errors.
- **Not measured here**: real frame rates and real GPU memory limits (the software renderer runs at 3–10 fps); a
  check on a real phone and a mid-range laptop is still worth doing before launch.

## 26 December 2026 (v6.2): the owner's project images

- **Source:** the owner's project folders (`Test.zip`, 15 folders, 98 images).
  - The images are processed to `site/public/museum/private/projects/<key>/NN.jpg` (2048 px) and `NN_t.jpg` (480 px
    thumbnails).
  - That folder is git-ignored: private preview only, never committed.
  - The processing script is kept with the session notes, not in the repository.
- **Folder → exhibit:**
  - Las Vegas Convention Center → West Hall Expansion.
  - Charleston Convention Center → Charleston Coliseum & Convention Center.
  - Charlotte Convention Center → Charlotte Convention Center Expansion.
  - Governors Lake Arena (renderings).
  - Atlanta United Training Facility → Children's Healthcare of Atlanta Training Ground.
  - Courtyard Columbia Place → Courtyard & Residence Inn Washington Downtown / Convention Center (matched by name and
    city).
  - MC Benton Convention Center → Benton Convention Center.
  - 1200 Peachtree.
  - Savannah Convention Center: new, in the former free frame.
- **Added to the further images of projects already shown:**
  - Jacob Javits Convention Center.
  - Zhumadian (renderings, plus two photographs of the completed center).
  - "11" → Longgang International Arts Center (competition renderings; the same timber forms as its portfolio
    plates).
  - Panama Amador (renderings).
- **Not exhibits:** "Interior Museum Inspiration" and "Sketch Handrawn Insipiration" are reference images by others.
  They are not hung.
- **On the wall:** each listed project hangs the one of its images that best fills its frame, cropped about its centre
  within a narrow margin.
  - Charleston and Savannah, which have only landscape images, moved to wide frames.
  - Tysons and Penn Street, both still without images, moved to the tall frames.
- **The record:** all of a project's images open in its record, with thumbnails, captions and arrow keys.
  - Renderings are captioned as renderings.
  - Captions describe only what each image shows.
  - Wording: "Images: the owner's project files" (no claim of who took the photographs); the architect's role is
    still to be added.
- **Wikimedia Commons:** the Commons photographs of Las Vegas and Charleston were replaced by the owner's images. The
  Marriott Marquis keeps its credited Commons photograph.
- **Still without an image:** St. Anthony Athletic Complex, Tysons Galleria, Foothill Recovery and Penn Street.

## 26 December 2026 (v6.1): pristine white, daylight in every room

- **Walls and ceilings:** one smooth matte white throughout (`MUSEUM_WHITE` in `museum4.py`, albedo about 0.88 with a
  hint of warmth).
  - Removed: the board-formed concrete, the trowel texture, the terracotta entrance wall and the graphite end wall.
  - The browser no longer lays any grain over walls.
- **Floor:** white, with a very light gloss that reflects nothing. Its own grain is kept faint, and its baked light
  lifts gently toward the eye at low angles. There is no mirror pass.
- **The Architecture of Air** (the suspended installation in Concepts) is removed. It is not built, labelled or on the
  scroll route.
- **Daylight, a different quality in each room:**
  - **Atrium:** soft top light from the central lantern, with blades of low sun through the corner slits.
  - **Architecture hall:** even top light along the vault from the crown slit. Its last 7 m open wider, so a bright
    wash falls down the white end wall behind Javits.
  - **Art gallery:** low sun through the full-height glass, with the mullions and the courtyard trees drawn across the
    floor.
  - **Moss garden (drum):** the sky through the oculus.
  - **Concepts:** the glowing panel is gone. The deep fin grid is open to the sky under one sheet of glass: the sky
    falls straight down between the fins, and the low sun strikes their faces and is passed on, softened, below.

## Current design: 25 December 2026 (v6)

The v5 section below still describes the engine. This section lists what v6 changed.

### The opening film and the transition

- **The film** (`site/public/film5/`) is the owner's new edit, used exactly as delivered: 19.9 s, 1280×720, 30 fps,
  H.264 with its own soundtrack, not re-encoded. It plays with its sound when the visitor enters with sound.
- **The hand-over** is at 18.70 s, the film's last frame at full strength. The film then fades to black on its own
  (18.70–19.77 s).
- **What the film ends on.** The final lines were measured on that frame (Hough transform, `film5/film.json`): a
  luminous corridor with its vanishing point at (0.518, 0.476) of the frame, the floor's far edge at 0.486, and the
  bright floor axis meeting the bottom edge at 0.488.
- **The transition** (`lineFrame` in `main.ts`). There is no drawing instrument any more.
  - The museum's own wireframe fades in during the film's fade. It is drawn in the same light-on-black line: a crisp
    core inside a soft halo, the film's floor grid continued as a 2.4 m regulating grid. It shares the film's
    vanishing point, horizon and floor axis.
  - The film stays underneath, screen-blended, so its dimming lines add to the museum's and the picture never goes
    dark.
  - The camera starts moving at once, continuing the film's forward glide. It rises from 1.25 m to eye height and
    settles on the atrium's first view (11.4 s).
  - Meanwhile the openings, apertures, glazing and frames are drawn out of the base lines, brisk at first and then
    slower.
  - Daylight then enters the drawn space (5.6–11.2 s). Each surface appears as its light reaches it, the brightest
    first: the sunlit floor, the skylights, the glass. The lines condense to hairlines and fade on the exact first
    interactive view (12.4 s after the hand-over).
- **Sound.** The film's soundtrack plays to its end. The museum's music rises under it from the hand-over: matched to
  the film's level (about 5 dB quieter than the stems) for 3.5 s, then reaching its own level as the room is lit.
- **Tested** headless with a WebM copy of the film (the test browser has no H.264 decoder).
  - The film plays, and the hand-over and drawing run with no page errors.
  - The brightest pixels never fall below 130 of 255 through the hand-over, so there is no black frame.

### Floors, materials and light (re-baked)

- **Floors:** one white polished concrete everywhere, with a matte-satin finish (roughness about 0.42, no clear coat).
  The Architecture hall's limestone is gone.
  - In the browser there is no mirror pass any more, so no mirror floors. The floor has the faintest sheen at grazing
    angles only.
  - World-space concrete detail at two scales gives fine grain and broad tonal variation without visible repeats. A
    softer grain is applied to walls and ceilings. Both are made from the scene's own CC0 textures
    (`world/detail/`).
- **The Art gallery's courtyard side** is now one continuous wall of full-height glass: 3.5 m panes between slender
  fins, the frame let into floor and ceiling.
  - The door, the sill, the granite path along the glass and the stepping stones are gone. A strip of pale raked
    gravel lies along the glass.
  - The courtyard is a garden to look at. The garden visitors walk into is the moss garden under the oculus at the
    gallery's end, which is now the compass's Garden.
- **The sun** is low and warm (24°, late afternoon) and comes from beyond the courtyard. It passes under the canopy's
  edge and through the glass, so the mullions and the courtyard trees cast their shadows across the gallery floor.
- **Glass in the bake.** Cycles treats refractive glass as opaque to light in a bake. Until now no sun or sky came
  through any glazing in the baked light. `bake4.py` now makes glass invisible to light paths while baking.
- **Light-map encoding** uses R0 0.02, which gives finer steps in dark areas.

### Navigation and stability

- **Possible cause of the reported crashes.** The crash could not be reproduced in the software-rendered test browser.
  The likely cause is GPU memory: if the browser loses the WebGL context, the site reloads, which looks like a crash.
  The changes that reduce that load:
  - The mirror pass is removed. It drew the museum twice per frame into a full-size half-float target.
  - Light maps are loaded by room. Every room has its half-size map, and only the room the visitor is in holds its
    full-size map.
  - Pixel density is capped at 1.6.
  - Unreachable clicks now fail at once, using a precomputed map of connected walkable areas. They used to explore the
    whole museum for about 100 ms each.
- **Speed:** walking and turning are about 20–25% quicker.
- **Scroll tour** (`tour.ts`): one curated route through the museum, 436 m with 55 stops.
  - The order: the atrium; the hall's east wall going north; Javits; the west wall coming back; the gallery's paintings
    westward; the moss garden; a pause facing the courtyard through the glass; Concepts round its walls; beneath the
    installation.
  - The route is built from collision-grid paths that keep to the middle of doorways and clear of furniture, rounded
    and resampled every 0.25 m. Scrolling moves the body along it with eased acceleration.
  - Every stop is a detent. The walk settles in front of the work facing it, the work is in focus (its label shows, a
    click opens it), and about one and a half more wheel notches walk on. Scrolling back retraces the route.
  - Dragging still looks around. A click or a key leaves the route, and the next scroll rejoins it at the nearest
    point in plain sight, preferring the passage that runs the way the visitor faces.

### Exhibition imagery

- The owner's portfolio covers seven of the hall's projects. For the other listed projects, openly licensed photographs
  of the completed buildings were searched for on Wikimedia Commons.
- **Three hang**, mounted on the frame's paper with a credit line, and labelled in their records as third-party
  photographs, not the architect's work: Las Vegas Convention Center West Hall (Antony-22, CC BY-SA 4.0, cropped),
  Charleston Coliseum & Convention Center (Armyvet92, CC BY-SA 4.0) and Marriott Marquis Washington, DC (APK,
  CC BY 4.0).
- **The rest show "Image pending"** on the card, the label and the record: Charlotte expansion, Governors Lake (never
  built), St. Anthony, the Atlanta United training ground, Tysons Galleria, Courtyard & Residence Inn DC, Benton,
  Foothill Recovery, 1200 Peachtree and Penn Street. See `site/public/museum/photos/CREDITS.md`.

### QA on 25 December 2026

- First visit, threshold to atrium: no page errors and no black frame.
- Click-forward stress test in every room: no errors, no lost GPU context. Paths take at most 39 ms; unreachable
  clicks take 5–29 ms.
- Collision: as in v5.
- A click on the courtyard stops at the glass.
- Garden: the compass reaches the drum.
- Scroll tour:
  - From the atrium, the hall's works are reached in order.
  - From the gallery entrance, the gallery's works are reached in order, into the drum.
  - From Concepts, its works are reached in order.
- Photograph records: open and close correctly, with credits.
- Phone (iPhone 13 emulation): tap-to-walk, select, open and close all pass.

## Current design: 23 December 2026, the immersive upgrade (v5)

The sections after this one describe earlier designs and are kept as history. This section describes the site as it is
now.

### What changed, and why

- **The museum is real geometry.** Until v4, each room was a set of fixed viewpoints: six-face panoramas over depth
  meshes. They stretched at depth steps, could not be walked between, and picked frames unreliably. The flicker, the
  walls you could not reach and the unselectable projects all came from that design. v5 replaces it with the
  Blender scene itself, exported as glTF with its light baked in Cycles:
  - `tools/museum/bake4.py` builds `museum4.py`'s scene and joins each room into one mesh with its own light-map
    atlas (about 40 px/m indoors, 4096 px maximum).
  - It bakes diffuse, normal and combined passes (256 samples, RTX 4090 on RunPod, about 7 minutes) and denoises
    them with the OIDN library inside bpy (`oidn_bpy.py`), guided by albedo and normal.
  - Moss and rocks are baked per vertex.
  - The light is log-encoded into WebP.
  - It writes `museum.glb`, `veg.glb` (instanced plants), a collision grid (`grid.png`: 0.1 m cells holding clearance,
    floor height and room) and `world.json` (frames, lines, rooms, stations, encode).
  - Output goes to `site/public/museum/world/`: 13 MB in all.
- **Rendering** (`site/src/museum/world.ts`):
  - The light maps are decoded per pixel, then AgX tone mapping and a per-room exposure with eye adaptation.
  - A planar mirror pass reflects into the polished floors and the garden pool. Glass has fresnel sheen, the Concepts
    ceiling is emissive, the sky is a gradient dome, and plants sway in the wind.
  - Light maps load room by room in the order of the visit.
- **Walking** (`site/src/museum/nav.ts`):
  - Eye height is 1.65 m and the body radius 0.32 m, with collision against the grid and sliding along walls.
  - Click the floor to walk an A* path there. Arrows or WASD move, Shift is faster, the wheel steps along, and drag
    looks around.
  - Selecting a work walks the visitor to stand before it at eye level, at a distance where the whole frame fills the
    view. Selecting it again opens its record. Selection and movement never trigger each other.
  - A work leaves focus when the visitor walks on or turns away.
- **Picking:** a ray against the pictures, then the installation's volume. A frame seen from behind, or through a wall
  (judged on the collision grid), cannot be chosen. Each label stands beside its frame, on whichever side has room,
  and never over the work.
- **gltfpack** runs with `-cc -kn -km -kv -vtf -vpf`. Positions stay float: the default 14-bit grid merged mats and
  papers 10 mm apart in the large rooms, so pictures multiplied over a black mat.

### The opening (film → drawing → museum, one timeline)

- **Film:** `site/public/film4/parallax_film.mp4`, a 16.4 s re-cut of the owner's film.
  - Eight shots of mostly 3–5 s, straight cuts, one monochrome grade, no speed-up.
  - It ends on the luminous line. The edit decisions are in `film4/edl.json` and the line's geometry in
    `film4/film.json`.
- **Drawing:** 17 s in real time (`lineFrame` in `main.ts`).
  - The film's line stays where it is and condenses from light into a 0.13–0.35 mm technical-pen ink line. It
    becomes the drawing's axis, from the bottom of the frame to the vanishing point.
  - A drafting pen (SVG, `#pen`) rides the head of the main stroke. The film's frame dissolves under the drawing over
    0.9–4.2 s.
  - The drawing keeps the brief's order: horizon, grid, floor, walls, ceiling, openings, apertures, glazing,
    proportions. Line weights follow the same hierarchy.
  - Its pace eases out, brisk at first and then slower and slower, over about 13 s.
  - The camera never stops: it rises from the film's last viewpoint to the atrium.
  - The room is revealed as graphite, then watercolour washes, then the lit room (11.2–16.4 s). The lines fade on the
    exact first interactive view.
  - On a slow connection the finished drawing waits before the reveal rather than showing an empty room.
  - Skip is discreet, and from the threshold there is "Skip the film".
- **Line rendering:** the ribbon's across and along coordinates are interpolated linearly in screen space. Without
  this, a line from beside the eye to the far end of the hall vanished.

### Rooms and content

- **Architecture hall:**
  - Warm ivory walls, a limestone floor, a graphite end wall and a terracotta entrance wall.
  - Graphite model tables, and oak benches with sage seats.
  - A warm picture light on every frame.
- **Art gallery:** sixteen paintings. A glazed door at its west end opens into the garden, with stepping stones and a
  seat wall.
- **Concepts:** twelve residential concept studies under a luminous ceiling.
- **The Architecture of Air** (`site/src/museum/sculpture.ts`): about 2,400 crystalline elements in one instanced
  draw call.
  - They form a flowing horizontal volume at 3.4–6.5 m, with no visible cables.
  - Pearl, champagne and pale gold, with a slow light travelling through them.
  - The visitor can walk under and around it. It is selectable and carries the label given in the brief.
- **Curatorial texts (provisional, editable):**
  - `site/public/museum/art/owner/works.json`: titles, *Acrylic on canvas*, 36 × 36 in for the square works,
    8 × 10 ft for *The Persistence of the Gaze*, and no dimensions for the other non-square works.
  - `site/public/museum/concepts.json`: name, California location, area, Custom Residential, Concept Design, and
    status *Conceptual design study*.
  - See `documentation/museum/curatorial.md`.
- **Drawings:** `tools/museum/enhance_drawings.py` adds line-weight hierarchy, hatching and per-project washes to the
  architecture studies. The studies stay private.
  - It reads the originals from `private_backup/sketches_orig/`, which is git-ignored and outside `site/public`, so
    the originals are never built or published.

### QA on 23 December 2026

All checks ran headless in Chromium with software WebGL (SwiftShader) unless noted.

- **All 49 frames:**
  - Each one was hovered (its label appears), with no overlap between label and work in any case.
  - Selecting walked the visitor to a centred, eye-level view: 2.7–6.3 m away, or 11 m for Javits.
  - Selecting again opened the record, and Escape closed it.
  - 48 pass. `arch_e10` is the free slot: it shows a "Reserved" label and has no record, by design.
- **The Architecture of Air:** hover shows the label with the brief's text, and selecting it walks to its viewing
  point. The label hangs below the form.
- **Collision:** keyboard runs into the atrium wall, the gallery glazing, the model table, the hall end wall, the
  Concepts wall and the drum wall all stop 0.32–0.4 m clear.
- **Garden:** click-to-walk from the gallery out through the door to the far stepping stones arrives, and so does the
  compass's Garden.
- **Phone (iPhone 13 emulation):** tap-to-walk, select, open and close all work, and the label sits below the work.
- **Opening as a first visitor, with sound:**
  - Threshold → film → pen drawing → museum.
  - The film's last frame holds until the drawing takes over, never black.
  - The audio context is running at arrival, with no page errors.
- **Not measurable here:**
  - Frame rate on real GPUs: SwiftShader runs at 3–12 fps.
  - Listening to the score: the composer judged it from loudness, seam and onset measurements only.

### Known limits (v5)

- **Exterior beyond the garden wall:** baked at 2 px/m and plain (flat lawn, distant rock). The garden itself is
  detailed.
- **Shipped light maps:** they use the old log encoding (R0 0.06), deblocked and dithered after the bake. Faint
  contouring remains on the darkest wall (the graphite end wall). A future bake with R0 0.02 removes it.
- **Pacing:** the drawing's pacing is tied to the frame clock, and the score to the audio clock. A stall in the film
  or a slow atrium load can shift the score's arrival chord by a second or so.
- **MP3 loops:** seamless only in decoders that honour the LAME gapless fields. Ogg is tried first.
- **Content still to confirm:**
  - Works 09 and 15 are one composition, with and without a grey wash.
  - The medium of all paintings needs the owner's confirmation.
  - The Concepts renders are site-made placeholders.
  - All curatorial texts are provisional.
- **Old assets:** `site/public/museum/st/` (v4 station renders) and `site/public/film3/` are no longer loaded. They
  remain in the repository and are left out of the preview.

### Rebuilding the museum

```bash
# on a GPU pod (tools/launch/gpu/runpod_job.py), with the asset bundle at /w/m4
python bake4.py OUT TEX VEG --gpu --samples 256 --max 4096
npx gltfpack@0.24.0 -i OUT/museum.glb -o museum.glb -cc -kn -km -kv -vtf -vpf
npx gltfpack@0.24.0 -i OUT/veg.glb -o veg.glb -cc -kn -km
```

Then copy `museum.glb`, `veg.glb`, `grid.png`, `world.json` and `lm/*.webp` into `site/public/museum/world/`.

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

## 11 December 2026 (evening): refinement and cinematic integration (fourth design)

Brief: "PARALLAX — Website Development, Architectural Refinement and Cinematic Integration". Backup: branch commit
39dc0b2 (local tag `checkpoint-before-refinement-20261211`); the third design stays in `tools/museum/museum3.py` and
in git history; the previous film is in `archive/film2/`.

### Why the museum lagged, went white and lost its textures (phase 1)
- **White frames.** Each room was one perspective render with depth. During a walk the camera turned toward
  directions that neither render covered; the composite had nothing there, so the page's paper colour showed through.
  That was the "temporary white environment".
- **Textures appearing late.** Renders were fetched only when a move asked for them, and uploaded to the GPU on the first
  frame that used them. The move started anyway, so the first frames showed nothing and then hitched.
- **Fix, in the architecture rather than with a loading screen.** Each viewing *station* is now rendered in every
  direction: six 92° faces with view-space depth, rebuilt as meshes (`Station` in `site/src/museum/engine.ts`). From a
  station, every direction is covered by construction. A walk blends the two stations either side, so no direction is
  ever empty. Stations are fetched, decoded off the main thread (`createImageBitmap`) and uploaded to the GPU
  (`renderer.initTexture`, one texture per frame) **before** a move is allowed to start (`ensure()`). Neighbours load in
  the background on arrival. A small LRU cache (5 desktop, 3 phone) releases stations no longer near, and never one
  that is in view or on the current walk.
- **Tested.** Rapid, repeated and reverse key and scroll moves, and room jumps through the compass (`stress.js`
  procedure in Tests). 284 samples of the composite target during the run showed no frame with any blank area.

### The museum (`tools/museum/museum4.py`)
- **One floor.** Very light, almost white polished concrete (roughness 0.13–0.22 under a thin clear coat) runs under
  every room.
- **Atrium.** The hall of light from the third design, kept: 28×34×18 m, lantern, corner slits.
- **Architecture.** A long vaulted hall, 16 × 64 m, 11 m at the crown, with a continuous light slit along the crown;
  its fins print a dashed line of sun along the floor.
  - Twenty frame slots on the two long walls: landscape 4.6×1.95 m, portrait 1.75×3.9 m pictures, black frames,
    white mats.
  - The featured slot, Javits at 2.7×7.0 m, is on the end wall.
  - Five sculptural light-concrete tables carry white interpretive models of Javits, Mercedes-Benz Stadium, Longgang,
    Zhumadian and Guangzhou. They are abstractions, not survey models, and stand on the axis between stations, clear
    of the 6 m aisles.
- **Art: the garden gallery** (reference images 1 and 2).
  - A board-formed concrete gallery, its south wall carrying ten works, washed by a light slot.
  - Floor-to-ceiling glazing onto a linear garden: two shallow dark-stone reflecting pools, a moss carpet, ferns,
    grasses, rocks, and four trees rising into rectangular openings in the concrete canopy.
  - A planted landscape and hills beyond.
  - At the end of the axis, a concrete drum with a 5.4 m oculus over a monumental grey rock in moss, a tree and ferns.
  - Plants and rocks are CC0 Poly Haven models.
- **Concepts.** The long white room with its curved wall, enlarged to 36 × 26 m. Twelve 3.0×1.9 m frames on the east,
  south and curved walls, and a table of white house models.
- **Stations.** 14 in total: atrium 1, Architecture 5, Art 5 (one inside the drum), Concepts 3. Each frame records the
  station it is seen from.
- **Renders.** RunPod RTX 5090 (OptiX): side faces 1536 px, floor and ceiling faces 1024 px, 64 samples adaptive with
  denoising. Exported by `tools/museum/export_web4.py` (full and half size; depth on a 128×128 grid, 16-bit packed
  into RG). Pod scripts: `tools/museum/gpu/m4_pod.sh` with `tools/launch/gpu/`.

### Content is modular (`site/public/museum/exhibits.json`)
Slots are the frames rendered into the museum. Which work hangs in which slot is data, so a change needs no render.
- **Architecture.** 7 projects with graphite studies and photographs, 13 projects from the owner's project list as
  title cards ("Drawings to follow"; name and location only, no invented facts), and one free slot.
- **Art.** Ten public-domain drawings from The Met's Open Access collection (CC0), `art/art.json`, labelled as
  placeholders with their credit lines.
- **Concepts.** Twelve original house renders made for this site (`tools/museum/houses.py`), labelled
  "Placeholder concept". They are not the owner's work and not built projects.
- **Fitting.** Images are set within a frame's paper at their own proportions, so any slot takes any image.

### Navigation
- **Compass.** ARCHITECTURE / ART / CONCEPTS, plus ATRIUM. The public label is CONCEPTS.
- **Moving.** Scroll, swipe up, or ↑/↓ walks between a room's stations, without stopping between stations. Room changes
  walk through the atrium, looking where they go.
- **Looking around.** Drag with mouse, pen or touch (one to one with the hand, eased); a trackpad's sideways swipe;
  or ←/→ to turn to the left or right wall. Pitch is limited to ±38° and nothing moves the visitor except their own
  intent.
- **Selecting.** A frame is selectable on any wall: the camera turns to it and closes in, then it opens. A drawing goes
  through the sketch-to-photograph stages; an artwork or house comes forward with its text. The return widens the
  view again, still facing the work.
- **Header.** Shows only PARALLAX; the project panel's typography was enlarged in the manner of a museum publication.

### The film, the threshold and the transition
- **The film** (`site/public/film3/`). The owner's new film, 30.05 s, 1280×720, 24 fps, AAC stereo. It is repackaged
  for streaming with both streams copied; the video stream is checked byte-identical to the source. Its own soundtrack
  plays.
- **Threshold.** The paused film itself is the background, so its first frame is exactly the first frame of
  playback.
  1. PARALLAX emerges, drawn by `site/src/museum/dust.ts`: one point per inked pixel of the type, so at rest it is the
     type itself.
  2. It turns to fine dust: a soft front crosses the word, and the grains (about one device pixel) drift on a slow
     curling air and fade. There are no fragments and no glow.
  3. The quote appears once, then ENTER THE FILM. The click starts the film from frame 0 with sound; a quiet sound
     control sits in the corner.
- **Transition.** The film ends on a luminous line drawn up the paper toward the vanishing point (measured in
  `film.json`: bottom (0.505, 1.0), top (0.499, 0.45), horizon 0.333).
  1. The museum's first line, the floor axis through the atrium and the Architecture hall, starts on it. The camera is
     at 16 cm, pitched to the film's horizon, and the axis is already drawn as far as the film's line reached.
  2. The camera goes on forward along it and rises.
  3. The museum is drawn in the brief's order: regulating line, structural grid, floor, walls, ceiling, openings, roof
     apertures, glazing, proportions. The lines are luminous over the film's frame and turn graphite as it dissolves
     into paper.
  4. Graphite shading, restrained watercolour, the photograph, and arrival at the atrium station.

### Known limits (fourth design)
- **Owner material.** The owner's folder `Desktop\Test` (about 20 projects, own artwork, references) was still not
  reachable from this cloud session. So 13 Architecture slots show title cards, Art shows Met placeholders, and Concepts
  shows renders made for this site.
- **Javits photograph.** A full photograph of the Javits Center is still needed.
- **Film resolution.** The film supplied is a 1280×720 "browser preview". A full-resolution export would be sharper.
  It is MP4 (H.264/AAC) only. Every current browser plays it, but the open-source Chromium used for testing here does
  not, so playback itself was checked by stills at fixed times (`?t=`) rather than by watching.
- **Hall capacity.** More than 21 Architecture slots, or moved frames, need a re-render of the hall: positions come from
  `museum4.py`. Changing which work hangs where does not.
- **Away from a station.** The view is exact at each station and approximate in between; parallax across about 12 m
  between stations shows slight stretching at depth edges, mostly hidden by the blend.
- **Moves.** Free walking is deliberately not offered (the brief: not like a video game). Key presses made during a walk
  are ignored, not queued.
- **Performance measurement.** Performance was measured with a software renderer (swiftshader). Frame rate on real
  GPUs and phones has not been measured here. GPU memory per station is about 60 MB (desktop textures); the cache
  holds 5.
- **Vegetation.** The trees and plants are CC0 scans and procedural moss, not specific Japanese species.
- **The quote.** "Architecture is not meant to grab our attention…" appears once, quietly, above ENTER THE FILM. The new
  brief's opening sequence does not mention it, so it can be removed by deleting one line of `index.html`.
- **GPU spend.** One RunPod RTX 5090 at $1.39/h for 1.13 h, $1.58 at most; within the $6 approved. The pod is deleted.
  The pod's proxy host is still in the environment's network allowlist and does nothing now.

### 12 December 2026: the crash entering the Art gallery (memory)
- **Cause.** Graphics memory, not a code error. The console showed no exceptions and no missing assets on desktop or
  phone. A counter on every WebGL upload measured:
  - 615 MB of GPU texture memory in the atrium and 747 MB entering the Art gallery (the last stable version: 558 and
    690). The browser also keeps a decoded copy of each image in main memory, so the tab used roughly twice that.
  - Mobile browsers and many laptops end the tab at about that level. The sixteen larger artwork textures, about
    75 MB, tipped it over.
  - **Where the memory went:**
    - every architecture study loaded its full 3072 px drawing, its line layer and its photograph at start-up (about
      47 MB each), though walls show only the drawing;
    - title cards were drawn at up to 1400×3100 px;
    - phones were treated as desktops: five full rooms held at once, and every neighbouring room kept.
- **Fix.** No visual reduction where anything is seen:
  - walls show a 1536 px drawing (`sketch_wall.jpg`), and the full study loads when a project is opened and is freed
    when it closes;
  - title cards are at most 1024 px;
  - each room's wall images load when the visitor first heads for that room;
  - decoded copies are freed once an image is on the GPU;
  - two render targets instead of three;
  - phones hold three rooms and fetch only the next one ahead.
- **Result.**

  | Device | Atrium | Entering Art | Before |
  |---|---|---|---|
  | Desktop | 415 MB | 541 MB peak | 615 / 747 MB |
  | Phone | 196 MB | 349 MB | — |

  Opening and closing a project three times returns memory to the same figure (no leak). The stress run shows no
  blank frames and no errors, and download to the Art gallery fell from 48 MB to 28 MB. No new render was needed.

### 14 December 2026: refinement (navigation, continuity, stability)
Checkpoint before the work: tag `checkpoint-before-refinement-2-20261214` (commit 26a2924).

- **Gallery crossings (the camera "reset to the Pavilion").**
  - *Cause:* every room was joined to the atrium only through the entrance station `hero`, at its south end. Art to
    Concepts went back to the entrance, stopped, and set off again. The walk also loaded every station of the route
    before moving, so a long crossing held five or six rooms at once; walls and frames loaded late, after arrival.
  - *Fix:*
    - a new station `hc` at the atrium's centre, which every crossing passes through without stopping;
    - one continuous spline from the camera's actual position, with acceleration and braking;
    - a new destination during a walk re-plans it from the next station ahead, and never turns back mid-stretch;
    - only three stations are held at a time: the next is loaded as the walk goes, and the camera brakes before a
      stretch whose far end is not yet on the GPU, rather than entering bare paper;
    - a room's wall images load and are uploaded before the camera arrives (`loadWalls` + `initTexture`).
- **Depth in the galleries.** Two new stations, with the scene unchanged:
  - `a5` at 77.6 m, close to the Architecture hall's end wall: Javits and the two end frames;
  - `d1` inside the Art drum: three of its frames.

  Concepts has none: its rear station `c2` is already about 7 m from the back wall. The stations were rendered on
  one RTX 4090 (18 faces, 7 min, about $0.61).
- **Javits and other works crashing.**
  - *Cause:* opening a frame walked to it first, and that walk loaded and pinned every station on the way at once:
    a0 to a4 is five full rooms, about 310 MB. On top of that came the full Javits study. That is more than a phone
    or a small laptop keeps a tab alive for.
  - *Fix:*
    - the sliding window of three stations;
    - failures opening or closing a work now recover (the work closes, the page carries on) instead of leaving the
      page stuck;
    - a lost WebGL context reloads the page at the same place.
- **Film to line.**
  - *Cause:* the film is still moving in its last second (a forward glide; luminous rods sweeping). The site waited
    for `ended`, then held the frozen last frame for about 3 s while the drawing began.
  - *Fix:* the drawing starts 1.2 s before the film ends, while it is still playing. The film's frame keeps gliding
    forward (a slow scale centred on its line) as it dissolves into the paper.
- **Wordmark.** Jost 200 at 19 px with the title's 0.62 em tracking (was a 21 px serif).
- **Title dissolve.** 9.5 s instead of 4.6 s. Each grain has its own moment, life, drift, fade and shimmer, and
  grains leave across the whole span. Measured: the title thins from 4.8 s to 12.9 s after the page opens, with no
  dead time before ENTER.
- **Rapid input.** During a walk along a room, each further step extends the walk from its destination; elsewhere the
  newest input follows the walk under way.
- **Camera in motion** (seen in frame-by-frame captures of the crossings):
  - setting off facing away, the view swung about 150 degrees in a quarter of a second. The camera now turns at most
    about 80 degrees a second, and gathers speed only once it faces its way;
  - walking a gallery, the gaze swayed about 20 degrees side to side, because the path weaves around the model tables
    on the hall's axis. It now holds the destination's view while that lies ahead (a steady gaze down the hall, to
    Javits) and otherwise looks 6 m along the path.
- **Memory between galleries.** Every gallery's wall pictures stayed on the GPU once seen. They are now freed when
  the visitor stands in another gallery (the atrium, which sees into all three, keeps them), and load again before
  arrival on return.
- **Tests** (Chromium with a software GPU; scripts in the session scratchpad: `nav.js`, `works.js`, `filmtest.js`,
  `gate3.js`):
  - *Navigation matrix*, 18 legs on desktop and on an iPhone 13 profile:
    - atrium to each gallery and back, and every gallery to every other;
    - forward and back in each gallery, rapid bursts (5 and 6 presses), four destinations in 2 s, and a crossing
      interrupted after 1.2 s.

    Result: no frame with missing room on either device, no console errors, and every crossing between galleries
    stays at least 15 m from the entrance station (it passes the atrium's centre).
  - *Every work*: all 38 opened and closed in turn (7 projects, 2 reserved frames, 16 artworks, 12 houses), Javits
    first from the atrium and again at the end. No errors.

    | Texture memory | In use | Peak | Before |
    |---|---|---|---|
    | Desktop, 1920 px screen | 384–454 MB | 536 MB | 536–598 MB, peak 645 MB |
    | iPhone 13 profile | 254–344 MB | 410 MB | up to 468 MB, peak 487 MB |
  - *Film to line*: frames sampled across the handoff, with the film playing (a VP9 copy, as the test browser has no
    H.264). The drawing starts at 28.9 s of 30.0 s while the film still moves; no frozen frame.
  - *Title*: brightness of the title band sampled every 0.1 s. It thins from 4.8 s to 12.9 s and ENTER appears at
    13.9 s.
- **Limits.**
  - Frame rate and GPU memory limits cannot be measured on the software renderer: the figures above count texture
    bytes, not the browser's own overhead. A check on a real phone and a mid-range laptop is still worth doing.
  - Rapid presses that arrive while a walk is still being prepared (its rooms loading) count as one.
  - Concepts gained no station: its rear station is already close to the back wall.
  - Between two stations, objects very close to the camera (a model table passed at arm's length, a window
    mullion) stretch slightly: the depth-blended stations' existing limit, unchanged by this work.
