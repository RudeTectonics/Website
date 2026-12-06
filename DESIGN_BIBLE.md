# PARALLAX LA — Design Bible

> **"Architecture is not meant to grab our attention but to seduce our emotions."**

This is the permanent creative direction for **parallaxla.com**. Every session, human or AI, must read it before
changing the experience. Part I restates the brief the owner approved. Part II sets out the architectural and urban
language created in Phase 1 to carry it out, and every later addition must follow it. **Part III (Phase 1.1) revises
the light, the opening, the materials, the landscape, the inhabitants and the presentation of real projects. Where
Part III differs from Parts I and II, Part III governs.**

---

## Part I — Approved creative direction

### 1. Ambition
PARALLAX is not an architecture portfolio. It is an immersive digital architectural world that is itself a work of
architecture. It brings together architecture, art, philosophy, technology and artificial intelligence.

*PARALLAX must not feel like a website about architecture. It must feel like architecture.*

Visitors should feel curiosity, anticipation, discovery, contemplation and an emotional connection, and they should
feel something before they understand what they are seeing.

### 2. Means of expression
Architecture speaks through **proportion, scale, light, shadow, materiality, movement, silence, time, perspective and
discovery**. A design decision that serves none of these is not made.

### 3. Influences (philosophies only, never reproductions)
Frank Lloyd Wright · Louis Kahn · Tadao Ando · Peter Zumthor · Thomas Phifer · Richard Meier · Zaha Hadid ·
Santiago Calatrava · Bjarke Ingels · Donald Judd · M. C. Escher · Salvador Dalí · Stanley Kubrick · Alan Watts.

Explore monumental simplicity, mathematical order, surreal perspectives, organic geometry, spatial compression and
release, controlled natural light and orchestrated architectural sequences. **Never reproduce a known building.**

### 4. Opening experience
> *Superseded in its choreography by Part III §III.2. The principles below still hold; the orbit around the wall and
> the sunrise do not.*

- The visit begins in darkness, and sound is the first thing to arrive.
- A narrow reveal of natural light follows.
- A monumental exposed-concrete wall aligned with **True North** slowly appears. It speaks of architecture, time,
  sunlight and perception.
- A sundial element shows the passage of time through light and shadow.
- The camera moves slowly and deliberately around the wall and reveals the city beyond.
- The narration is philosophical and **is supplied by the owner. Never write replacement narration.**
- A discreet skip option is always available.

### 5. The city
- The city is an immersive and **continuously expandable** architectural city. Every project is a building or a
  destination within it.
- It holds conceptual skyscrapers, commercial buildings, mixed use, residential neighbourhoods, houses, cultural
  institutions, experimental architecture, plazas, sculptural installations, landscape and a **monumental art museum**.
- It is intentionally designed, never random. Buildings, streets, public space, landscape, water and skyline relate
  to one another.
- Compression and release alternate between intimate moments and monumental revelations.

### 6. Circulation
- Navigation is hybrid: a curated journey with freedom to explore.
- A **primary boulevard** leads through the city and culminates at the museum.
- Visitors can scroll forward and back, look in every direction, pause, take side streets, approach and enter
  buildings, use signage, return to the boulevard and jump straight to a project.
- Movement should feel like a refined, cinematic Street View, not a video game, with natural acceleration and
  deceleration. Avoid disorienting rotation and gratuitous effects.
- Desktop, keyboard and touch are all supported, along with an unobtrusive alternative navigation.

### 7. Materiality
The palette is exposed architectural concrete, natural stone, architectural glass, brushed and darkened metals, warm
wood, reflective water and sculptural landscape. Use reveals, joints, structural rhythm and articulated envelopes.
**No generic low-poly, no cartoon, no artificial-looking materials.**

### 8. Light and time
> *Superseded by Part III §III.1: the city now lives in one continuous dusk, from the last sun at the wall to blue
> hour at the museum. It never reaches full night.*

~~The journey runs from **morning → daylight → afternoon shadow → golden hour → night at the museum**.~~ At night,
architectural lighting reveals interiors, textures, landscape and reflections. Light is a design element, and every
transition is smooth.

### 9. Human scale
The city is inhabited but never distracting: a few walking figures, occupants in windows, moving vegetation, rippling
water, atmosphere and controlled sound. There are no crowds and no traffic. **Architecture is always the subject.**

### 10. Project presentation
- Projects are discovered through **integrated architectural signage**, with information shown in refined,
  transparent overlays.
- Each project can hold: name, location, typology, concept, philosophy, renderings, drawings, diagrams, material
  studies, photographs, interiors and description.
- Conventional portfolio cards are not the primary experience.
- Missing material uses **clearly identified placeholders**. **Never invent projects, credentials, locations or
  accomplishments.**

### 11. The museum
The museum is the architectural and emotional climax of the journey. It is expandable and will hold paintings,
sculpture, digital, conceptual and AI work, architectural experiments and immersive installations.

### 12. The Cube (future installation)
- A 40 × 40 × 40 ft exposed-concrete cube with reveals on its walls and ceiling.
- Inside: a reflective pool, a narrow path, four underwater lights on each side, an organic wooden chair, an overhead
  spotlight, ethereal jellyfish, and a continuous ribbon of projection across the left, rear and right walls.
- A personalised, roughly three-minute audiovisual experience.
- AI personalisation comes later. **Any personal data must be voluntary, transparent and privacy-conscious.**
  Phase 1 reserves only the framework (see `app/src/museum/installations/cube.ts`).

### 13. Sound
- Environmental acoustics, distant city, water, wind and restrained cinematic atmosphere. **No corporate music.**
- Narration is slow, contemplative, poetic, sensual and intellectual, **and supplied by the owner**.
- The sound system supports user-activated audio, separate narration and environment controls, crossfades, mute and
  volume, captions and transcripts, and respects browser autoplay rules.

### 14. Interface
- Sophisticated, restrained and nearly invisible, using architectural typography, negative space, monochrome and
  transparency.
- **Signage is the primary navigation language.**
- No templates, marketing headlines, gradients, colourful dashboards or corporate layouts. The interface never
  competes with the architecture.

### 15. AI and the evolving city
Future agents may generate concept buildings, typologies, neighbourhoods, visualisations, installations and content.
They must follow Part II of this document, and **all AI-generated content is reviewed and approved by the owner
before publication**. No autonomous publishing agents.

### 16. Hosting principles
- Static hosting on GitHub Pages, with no paid services or subscriptions unless the owner approves them.
- Server-side features are identified and designed separately.
- **No secrets in public files.**
- The `CNAME` (`parallaxla.com`) and Pages settings are protected, and nothing reaches the live site without the
  owner's explicit approval.

---

## Part II — The architectural language of the city (Phase 1)

This is the framework every future building, neighbourhood and agent must respect.

### II.1 Orientation and the meridian
- World units are **metres**. **−Z is True North**, +X is East and +Y is up.
- The city sits at the latitude of Los Angeles (**34.05° N**). The sun is calculated astronomically for that latitude
  on the **vernal equinox**, the day of equal light and darkness. The city always lives on that one day, and the sun
  rises due east and sets due west.
- The **Meridian Wall** is the city's datum. It is 54 m long, 14 m high and 1.6 m thick, runs exactly north–south, and
  stands west of the boulevard's origin. A single 0.18 m slit cuts through its full height, aligned due east–west: at the equinox
  sunrise the sun passes straight through it and sends one blade of light far across the dark ground west of the
  wall. At solar noon the wall casts almost no sideways shadow (the sun
  lies in its plane), so **the wall is a meridian line**.
- The **sundial** north-east of the wall has a gnomon inclined at **34.05°** (the site latitude) toward the celestial
  pole. Its hour lines are cut into the stone using the true horizontal-sundial relation
  `tan θ = sin φ · tan h`.

### II.2 The boulevard: one axis, seven chapters
The boulevard runs due north along **x = 0**. Each chapter is a district, and each district is a step in the
compression and release sequence and in the passage of the day.

| # | Chapter | z range (m) | Spatial role | Light |
|---|---|---|---|---|
| 1 | **Meridian** | +20 → −45 | Origin, datum, contemplation | Dawn → early morning |
| 2 | **Threshold** | −55 → −95 | *Compression*: a 12 m gap between 34 m monoliths | Morning |
| 3 | **Skyline** | −95 → −340 | *Release*: a 76 m wide boulevard, water channel, towers | Late morning |
| 4 | **Arcade** | −340 → −530 | Commercial and mixed use, colonnades, the residential side street | Midday |
| 5 | **Forum** | −530 → −730 | Cultural institutions, plaza, sculpture field, experimental pavilion | Afternoon |
| 6 | **Garden** | −730 → −890 | *Compression*: cypress allée, landscape | Golden hour |
| 7 | **Museum** | −890 → −1180 | *Release and culmination*: reflecting pool, causeway, museum | Dusk → night |

**Side streets** branch at right angles from the boulevard. The first, *Residential Lane*, runs east from z = −430.
New side streets go at chapter transitions or at the midpoint of a chapter, never at random.

### II.3 Parcels: how the city grows
- Buildings stand on **parcels** declared in `app/src/city/masterplan.ts`. A parcel has a chapter, a side (east or
  west), a frontage line, a maximum footprint and a height band. Projects are assigned to parcels in
  `app/src/content/projects.ts`.
- **Adding a project never requires touching scene code.** Add a data entry, choose a generator (or a GLB model) and
  assign it to a free parcel.
- **Frontage and setbacks.** The Skyline district holds its building line at |x| ≥ 38 m. Arcade and Forum hold theirs
  at |x| ≥ 30 m. The Residential Lane holds its line at 14 m either side of the lane axis.
- **Height bands.** Skyline 90–240 m, Arcade 18–48 m, Forum 12–36 m, Residential 4–12 m. The museum must remain the
  most monumental *horizontal* mass, and no building in the Garden or Museum chapters may exceed 40 m, so that the
  museum stands against open sky.
- **Rhythm.** The parcel pitch along the boulevard is a multiple of the **6 m module** (structural bay), and every
  dimension in the city is chosen from the module series 0.6 / 1.2 / 3 / 6 / 12 / 24 m. Floor-to-floor heights are
  4.2 m for towers, 3.6 m for housing and 6 m for cultural halls.

### II.4 Material palette (see `app/src/materials/`)
| Material | Character | Use |
|---|---|---|
| Board-formed concrete | Warm grey, 1.8 × 0.9 m formwork panels, six tie holes per panel, slight cloud and bleed | Monuments, museum, the cube, cultural |
| Smooth architectural concrete | Pale, fine pores, crisp reveals | Towers, plinths |
| Travertine / limestone | Warm, banded, honed | Paving, plinths, colonnades |
| Dark basalt | Near black, honed | Water edges, thresholds, sundial bed |
| Architectural glass | Low-iron, high reflectance, occupied interiors at night | Curtain walls, base of the museum |
| Darkened bronze / blackened steel | Brushed, deep | Gnomon, signage, mullions, fins |
| White enamel panel | Meier-white, crisp grid | Grid towers, canopy ribs |
| Warm timber | Vertical grain, oiled | Soffits, houses, benches |
| Water | Still and reflective, barely rippled | Channel, basins, museum pool |

No other colours enter the city. Colour comes from **light**, not paint.

### II.5 Light
> *Revised by Part III §III.1.*

- One sun, astronomically placed, with an atmospheric sky. Every building is lit by the same sky (image-based
  lighting regenerated as the sun moves).
- Night is not darkness but **architectural lighting**: interiors glow warm (≈ 2700 K), slots and reveals are washed,
  landscape is grazed, and the museum is the brightest object in the city.
- Avoid coloured accent lighting, and avoid light shows.

### II.6 Interface and signage
- Type: **Jost** (geometric, Futura lineage, a nod to Kubrick's typography) in light weights with wide tracking for
  signs and labels. **Cormorant Garamond** italic is reserved for philosophy and quotations.
- Colour: bone white `#ECE9E2` at different opacities over the scene. Dark glass panels `rgba(12,12,11,0.55)` with
  backdrop blur. One hairline weight (1 px).
- **Signs** are blackened-steel monoliths (2.4 m × 0.9 m × 0.12 m) at the boulevard edge, engraved with the project
  name. On screen a sign becomes a quiet label, and the label opens the project.
- Interface motion uses slow ease-out curves (600–1200 ms). Nothing bounces.

### II.7 Placeholders and truth
- Every building in Phase 1 is a **placeholder conceptual study** created for the prototype. The interface labels each
  one *Placeholder*, and project fields that have no real content say so.
- **Never invent** project names presented as real commissions, clients, locations, dates, awards or credentials.

### II.8 Rules for AI agents extending the city
1. Read this whole document and `DEVELOPMENT_PLAN.md` first.
2. Place new work only on parcels in the master plan, or propose new parcels that follow II.2–II.3.
3. Use only the material palette in II.4. Do not add new colours.
4. Respect the height bands, the module series and the museum's primacy.
5. Mark generated content `status: "draft"` with `source: "ai"`. Draft content is excluded from production builds
   until the owner sets `status: "approved"`.
6. Never publish, never merge to `main` and never touch `CNAME` or Pages settings.

---

## Part III — Phase 1.1 revisions (December 2026)

Phase 1.1 answered the architect's review of the prototype: stamped-looking concrete, cheap materials, stick figures,
generic trees, no depth, an opening that lost tension circling the wall, and an overall "game" look. The standard is
photoreal architectural visualisation, subtly surreal. Compilation is not acceptance: every change below was checked
in rendered frames (see `PHASE_1_1_TEST_REPORT.md`).

### III.1 One dusk (supersedes §8 and II.5)
- The city lives in **one continuous sunset-to-blue-hour**. The sun stands about 5.5° above the western horizon at the
  Meridian Wall, sets around the Forum and is about 7° below the horizon at the Museum. **Blue hour is the floor; the
  experience never reaches full night.**
- The equinox sun sets due west, so the last light passes through the Meridian Wall's east–west slit and lays a blade
  of light on the plaza (the sunrise of Phase 1 becomes a sunset).
- Everything is driven from the solar elevation through one file, `app/src/config/environment.ts`: sky, sun,
  afterglow, image-based light, fog, exposure, bloom, interiors and street lights. Re-author the mood there, never in
  the engine.
- Image-based light comes from a real sunset sky (CC0 HDRI), rotated so its sun lies where the city's sun is, blended
  toward an authored blue-hour sky as the sun sets. The visible sky is the physical sky with an authored dusk sky and a
  slow, thin cloud field over it.
- **Warm interiors against a cool dusk.** Interiors are 2700–3500 K and already lit at sunset. About 60 % of rooms
  are lit, switched by floor plate and tenancy zone, never as a uniform grid. Rooms are traced in depth behind the
  glass (ceiling fittings, floors, back walls), not painted on it.
- Avoid: excessive bloom, saturation, neon, uniform windows, pitch-black surfaces, heavy fog, artificial reflections.

### III.2 The opening (supersedes the choreography of §4)
About 31 s, deterministic, skippable at any moment, replayable from the menu.

| State | Time | What happens |
|---|---|---|
| A · Darkness | 0–6 s | Black, then a single vertical line of sunset light: the slit in the Meridian Wall, seen close with a long lens |
| B · Discovery | 6–13 s | The architecture is drawn outward from the slit as lines of light (edges extracted from the real geometry), then resolves into concrete, stone and bronze. The wall and the sundial appear whole |
| C · Compression | 13–20.5 s | Low past the gnomon and its long evening shadow, then into the Threshold: 34 m of concrete 12 m apart, the field of view narrowing |
| D · Release | 20.5–27 s | Out of the Threshold the camera lifts and the lens widens: water channels, lit towers, trees, people, mountains in haze |
| E · Title | 27–31 s | PARALLAX and the philosophy; the camera settles to eye level and hands over to walking |

- The camera follows centripetal splines with eased timing and keyed field of view; it never rolls and never passes
  through geometry. The wall is part of a sequence, no longer an object to orbit.
- **Reduced motion:** five still compositions joined by fades replace the camera travel.
- Narration, when supplied, is cued to the state boundaries. None is written.

### III.3 Materials
- Concrete follows the Salk standard: warm grey-beige, restrained variation, 1.8 × 0.9 m formwork panels with
  V-groove joints, pour lines, lead-plugged tie holes, refined edges, minimal weathering.
- Repetition is broken in the shader with world-space macro variation (building-scale tone and roughness, per-panel
  tone, faint vertical weathering, darker feet of walls) measured in metres.
- New materials: brushed aluminium, dark steel, white-painted steel, mullion metal, clear transparent glass, damp
  paving, soil and clipped hedge.

### III.4 Landscape
- Trees are grown: recursive branching structures with leaf cards, three variants per species, instanced. Species:
  London plane (boulevard), Italian cypress (garden allée, museum water's edge), umbrella pine (Forum and garden),
  olive (Meridian grove, terraces), Japanese maple (garden beds, lane).
- Understorey: ornamental grasses and low shrubs in designed beds and hedgerows. Never scattered.
- The western field stays open so the low sun reaches the wall.

### III.5 Inhabitants
- Proportioned (7.5-head canon), clothed, articulated figures: walking with knee and elbow motion, standing in
  conversation, seated on benches, inside the Javits atrium and on its roof. Three wardrobes, varied skin tones and
  colours, no faces, no identities.
- Licensed scanned people would be better; none could be obtained without a purchase (see `ASSET_REGISTER.md`).
  **Never revert to stick figures.**

### III.6 Professional projects
- A new category sits beside the placeholder studies and the site architecture: **professional projects**, the
  architect's real work, shown as **approximate reconstructions in the fictional city**. Facts come only from the
  normalised registry `app/src/content/portfolio.json`, which records sources, verification and discrepancies.
- A professional project says so on its sign, label and panel; states that it is an approximate reconstruction; lists
  the architect's contributions **as a member of the project team** (never sole authorship) and the project team;
  and keeps reconstructions and photographs distinct. Unfinished environments are labelled "simplified".
- Personal contact details from the portfolio are never displayed or committed.
- The Javits Center expansion is the pilot (Forum, west side). The Museum remains the culmination.

### III.7 Registration and modelling
- Every project is registered as data: generator or model, parcel or placement, reserved site, viewpoints (exterior,
  interior, roof), disclosure, loading priority. The engine holds no project-specific logic.
- See `ARCHITECTURAL_MODELING_STANDARD.md` for how a project is modelled, documented and registered.

---

## Part IV — Phase 1.2: the world engine (December 2026)

Phase 1.2 answered the second review: the procedural environment did not reach the visual or architectural standard,
the opening was rejected, and the Javits entrance was wrong. The direction is professional architectural
visualisation in a browser: **it must feel like architecture, not a video game.** Where this part conflicts with
Parts I–III, this part wins. What was verified, and what was not, is in `PHASE_1_2_TEST_REPORT.md`.

### IV.1 The master plan (supersedes §5, II.2 and II.3)
The city is now metropolitan in scale, composed by geometry and sightlines, not by lens tricks. North is −z.

| District | Where | Character |
|---|---|---|
| **Arrival: the Meridian Court** | A plateau 8 m above the city, z +104 to −24 | Entered through a 3.6 m passage of board-formed concrete with a spring at its head; a court on True North between two low concrete wings; a stair and cascades descend to the boulevard |
| **A · Projects Boulevard** | z −60 to −1070, ≈ 156 m wide | The first district after the arrival: a promenade with reflecting canals, tree avenues, gardens and three plazas. Six project parcels with open sightlines; the corrected Javits Center on the first western parcel (PRJ‑W1). The other five are **reserved sites** (plinth, lawn, trees) — no building is invented for them |
| **B · Downtown** | 2.2–3.5 km north-west | Twelve tower designs (160–420 m) over podium blocks; a distant skyline from the boulevard, walkable along its central avenue |
| **C · Hillside Residential** | East of x ≈ 230 m, to the right of the arrival's orientation | Rolling hills (≈ 20 % grade) rising to a 430 m ridge, Hillside Drive winding up them, six houses terraced into the 30° slopes, window lights across the hills |
| **D · The Museum** | z −1090, end of the boulevard | The culmination, across still water |

The ordinary city fills the plain between them at 13–50 m on an 84 m grid; mountains close the east and north.

### IV.2 Camera and composition
- Vertical field of view 55–66°, chosen by aspect ratio (portrait wider). Composition comes from where the camera is,
  never from zooming. No head bob.
- Elevated viewpoints (the court's edge, the top of Hillside Drive) give panoramas with roughly a third to a half
  of the frame in sky.
- Between districts the camera **flies**: a planned path that climbs above every roof and hill it passes (with a
  14 m margin), 3–6 s depending on distance, quintic easing so it leaves and arrives at rest, orientation blended
  by quaternion. A flight can be interrupted (Escape, or another destination). With reduced motion it is a cut
  through darkness.

### IV.3 Permanent dusk (supersedes III.1's elevations)
- Deep blue overhead, cool blue-grey distance, **amber only on the western horizon**; lit towers, warm interiors,
  concealed lighting, lit water. Not too dark; restrained bloom.
- Solar elevation: +1.4° at the court, setting along the boulevard, −3.2° at the museum; downtown holds −2.6° and the
  hills −1.6°. All values in `app/src/config/environment.ts`.

### IV.4 The opening (supersedes III.2)
About 52 s, one continuous camera move, skippable and replayable.

| Sequence | Time | What happens |
|---|---|---|
| I · Abstraction | 0–9 s | Darkness; water rising in a bronze-rimmed basin; a line of light at the foot of a concrete wall. Scale not yet legible |
| II · Suspense | 9–19 s | The eye lifts and moves north along the passage: 14 m of concrete either side, a slot of sky, light at the end |
| III · Threshold | 19–29 s | Release into the court; the water line on True North runs ahead between the wings; the bronze gnomon, a quiet signature |
| IV · Revelation | 29–43 s | At the open edge the eye rises 26 m over the cascades: the boulevard and its water, the Javits Center, downtown on the horizon, the hills to the right, mountains beyond. Held |
| V · Handoff | 43–52 s | Descent along the axis to the head of the boulevard; PARALLAX appears in restrained type and withdraws; the walk begins exactly where the camera stops |

Engineering: one centripetal spline traversed by arc length; distance over time by a monotone cubic (continuous
velocity, at rest at both ends); orientation looks along a second spline and settles by quaternion onto the walking
pose; all a function of elapsed time, so frame-rate independent. Shaders are compiled before the opening starts.
Reduced motion: five still compositions joined by fades. No narration is written.

### IV.5 Navigation
- A permanent, minimal bar at the bottom centre: **PROJECTS · DOWNTOWN · RESIDENTIAL · MUSEUM**. Ghosted,
  letter-spaced type, no button backgrounds, the current district marked by a short rule; compact on phones;
  keys 1–4.
- Every place is a registered destination (`app/src/content/destinations.ts`): id, label, district, arrival (a route
  position to walk on from, or a composed view), description (announced to screen readers), asset groups.
- Walking stays as before: scroll or swipe, drag to look, keyboard; the text edition remains the alternative.

### IV.6 Materials (supersedes III.3's means, keeps its standard)
- Photographic CC0 PBR sets (colour, normal, roughness/occlusion) in metres, broken up by the macro-variation layer.
- The Salk standard is carried by **geometry**: formwork panels, 22 mm joints and lead tie holes are modelled, not
  painted. Glass has interiors; metals are brushed aluminium, silver panel, dark steel and bronze; stone is travertine,
  dark granite and rubble; timber is cedar; water has Fresnel reflection, and the cascades have lit weirs.
- Ambient occlusion is baked offline (Cycles) into every asset.

### IV.7 Landscape (supersedes III.4)
- Real plants: CC0 scanned and modelled trees, shrubs, grasses and rocks from Poly Haven, converted to two levels of
  detail and an eight-view impostor, instanced, moving in the wind. Jacaranda and island trees on the boulevard and
  in downtown; pines and firs on the hills; chaparral (terrain) with shrubs and boulders.
- The terrain is a continuous height field with streamed levels of detail, splatted with photographic grass,
  chaparral, rock and gravel.

### IV.8 Inhabitants (supersedes III.5)
The procedural figures did not meet the standard and were **removed**. The city is shown without people until
realistic, rigged figures with a redistributable licence are approved (see `ASSET_REGISTER.md` §3.1).

### IV.9 Professional projects
Unchanged in principle (III.6). The Javits entrance was reconstructed at the south end of the 11th Avenue frontage;
the assumptions are documented in `ARCHITECTURAL_MODELING_STANDARD.md` §6. No other professional project is
reconstructed until the pipeline is validated. All placeholder studies were removed.

---

## Part V — Phase 1.3: from imagination to reality (December 2026)

The third review asked for a different idea, not only better rendering: **Imagination → Sketch → Geometry →
Material → Reality** as the signature of PARALLAX. The visitor moves through an architect's imagination while the
world around them becomes real. Where this part conflicts with Parts I–IV, this part wins. The production
documentation (storyboard, pipelines, engines, licensing) is `documentation/PHASE_1_3_PRODUCTION.md`; what was
verified is in `PHASE_1_3_TEST_REPORT.md`.

### V.1 The opening (supersedes IV.4; the concrete-wall sequence is withdrawn)
About 36 s; skippable at any moment (button, Space, Enter); replayable from Settings; muted unless sound was chosen.

| Sequence | Time | What happens | Made with |
|---|---|---|---|
| A · The First Line | 0–4 s | Darkness; a desk-lamp light reveals a macro of a graphite point on tracing paper drawing lines that cannot yet be read | Offline film (Blender Cycles) |
| B · Architectural Creation | 4–10 s | Three 2 s shots from different angles: a plan drawn from above, lines crossing with overshoots, the perspective sketch of a downtown tower, generated from the tower's own model | Offline film |
| C · Drawings Become Reality | 10–15 s | The sketch, aligned to the same camera, becomes linework, white model, material study, then the rendered tower at dusk; sheets accumulate in depth | Offline film |
| (handoff) | 15–16 s | The film simplifies to a uniform dark graphite field (#0e0d0c), which the real-time scene continues exactly | — |
| D · Identity | +0–5 s | **P A R A L L A X** in light, widely tracked Jost; the statement in Cormorant italic beneath; fine dust on the letters | Real time |
| E · Disintegration and reconstruction | +5–10.5 s | The letters fragment left to right into graphite dust, which drifts outward into the space of the city, then travels to the city's own edges: the dust draws the city | Real time (GPU particles) |
| F · Revelation | +10–20 s | The drawing becomes real: a wavefront spreads from the boulevard to the horizon (white model, then materials, then light); the sky rises out of the dark; the wide view (44° lens, 40–45 % sky) descends to eye level at the head of the boulevard and opens to the walking lens | Real time |

No hand is shown. The brief asked for a realistic human hand; none could be filmed, licensed or rendered credibly
here, so the film frames the pencil point alone, as if held from outside the frame, and the hand is an outstanding
production item (see the production document, §2). A procedural hand is forbidden.

### V.2 Sketch to reality (new)
Selected buildings exist in four states, on their own geometry, driven by the visitor's distance:

1. **Imagination** — graphite lines only: the building's feature edges, each overshooting its corners like a
   construction line, drawn from the ground up.
2. **Development** — the surfaces appear as a white architectural model, dithered in floor by floor, with floor
   plates and a curtain-wall module drawn into them.
3. **Materialisation** — concrete, glass, metal, stone and timber take over from the model; reflections arrive.
4. **Reality** — interiors light up; the lines have faded to nothing.

A completed building stays complete for the visit (no flicker when stepping back and forth); replaying the opening
returns it to its drawing. The skyline is never reduced to wireframe: only registered buildings transform. The
Javits Center is the first. Transformation is artistic state, never a disguise for loading: a building is
registered only once its model is loaded and its shaders compiled.

### V.3 The suspended evening (supersedes IV.3)
- One evening, held: the sun about 4° above the western ranges everywhere (4.2° at the court, 3.0° at the museum),
  brighter than the dark-tower references, with residual daylight on every surface.
- **The sky is photographed, not painted:** a CC0 8k panorama of heavy, textured cloud masses with the sun breaking
  beneath them, graded in the shader (cloud bellies violet-blue, lit edges gold toward the sun, deep luminous zenith).
  The same image lights the city.
- The haze is directional: warm toward the sun, cool away from it, so the mountains sit in the light of the sky
  behind them.
- City lights are already on: interiors about 90 %, street and landscape lights about 60 %.

### V.4 Materials (extends IV.6)
- The boulevard is **large-format travertine in running bond with open joints**, as in the Salk Institute's court —
  no longer the exposed-aggregate surface that read as asphalt.
- Every jointed surface has anti-aliased joints in the shader, fading where they would shimmer.
- The ordinary city is a third darker than the architecture: a grain of roofs and lit rooms, not pale boxes.

### V.5 Rules for later phases
- New transformable buildings register through `MaterializeController.register(id, root, parent, {far, near})`;
  no project-specific animation code.
- The particle field takes any text and any set of target points; reuse it for later moments (a project's drawing
  set dissolving into its building) rather than writing new effects.
- Keep the quality gate: no further professional projects until this vertical slice is accepted.
