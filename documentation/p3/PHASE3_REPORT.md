# Phase 3 — architectural design, photorealism and the cinematic entrance: report

Status at the **architectural approval gate** (§19). Stages A–E are done. Stage F (expanding the detailed city,
expensive cinematic production and any GPU rental) has **not** been started and waits for your approval.

Every image is our own render. None is AI-generated, and no reference imagery is reproduced. Each image is labelled
with what it is:

- **Rendered geometry (Cycles):** a path-traced render of modelled 3D geometry.
- **Interactive screenshot (three.js):** a frame captured from the real-time page.
- **Concept study:** a design option at an early stage. Concept studies are rendered geometry too, but not developed.

The ZIP holds every image at its original resolution. `INDEX.md` in the ZIP maps each file to its deliverable.

## 1. Deliverables (§17)

| # | Deliverable | Files (ZIP folder) | Kind | State |
|---|---|---|---|---|
| 1 | Six signature towers | `04_towers/T_lineup`, `T_L_*` (isolated), `W_*` (in the city) | Rendered geometry | Done |
| 2 | Ground-level tower details | `04_towers/G_*` | Rendered geometry | Done; the boulevard trees hide some bases |
| 3 | Three museum concepts | `05_museum/c3_{plaza,air,bay}{A,B,C}` | Concept studies | Done; **A recommended** |
| 4 | Atrium and gallery interior | `06_interior/F_int_*` | Rendered geometry | Done; artworks are placeholders |
| 5 | Three residences | `10_residences/R1_strata`, `R2_villa`, `R3_shell` | Rendered geometry | Done; exterior design level |
| 6 | Cliffside composition | `10_residences/cliff_comp` | Rendered geometry | Done |
| 7 | Street segment | `13_street/street`, `G_crystal`, `G_garden`, `G_cantilever` | Rendered geometry | Done; Phase 2 street furniture and cars, no new street design |
| 8 | Three hero compositions | `08_hero/F_H1`, `F_H2`, `F_H3` | Rendered geometry | Done; 1600 × 900 |
| 9 | Three sunset studies | `09_sunsets/F_sun_qwantani`, `F_H1` (EveningSky 037B), `F_sun_ES032B` | Rendered geometry | Done; same camera |
| 10 | Close-range materials | `12_materials/board3`, `M_*` | Rendered geometry | Done |
| 11 | Blender vs three.js | `14_realtime/compare_*` and `BLENDER_VS_THREEJS.md` | Both, side by side | Done; measured only on software WebGL |
| 12 | Short interactive demo | `realtime/` (a build to serve locally) and `lab/p3/` | Real-time | Done: six viewpoints, walk controls, a guided path (`?tour=1`) |

## 2. The hero composition (§07, §08)

**H1, "Axis."** The camera stands at eye level (1.65 m) at the head of the rill, with a 28 mm lens.

- **Foreground:** limestone paving and the near end of the rill.
- **Middle ground:** the reflecting basin between the two jacaranda groves (40 trees, 11.5 m). The meridian wall
  and the sundial are on the right.
- **Focal point:** the museum's two wings and the glazed atrium between them.
- **Background:** the skyline, layered in depth, with the six signature towers among the Phase 2 supporting
  buildings.

The sun sits in the atrium and is seen through two layers of glass. The basin reflects it once. There is no
glowing sphere: the visible sun is the photographed sun of the sky image.

**Physically plausible.** The sun is at the solstice azimuth for its elevation, at latitude 34.05°. The atrium's
axis was laid out by computing where the sun lines from the entrance camera cross the museum. The mullions and
transoms of the end glazing are kept off those lines. Trees within 13 m of the sun lines are removed. The sundial
hour lines are computed for that latitude. At 1° elevation it reads about 19:03 local apparent time; the
re-aimed 2.1° skies read about 18:53.

**H2, "Walk."** Eye level beside the basin, 24 mm. The pool takes the skyline reflection; stand-in people give
scale.

**H3, "Terrace."** 7.5 m up at the entrance, 35 mm. The whole axis composition, with the foreground beds of grass
and ice plant.

The **intimate scale** of §07 comes from the groves (a 9 m tree spacing and benches under the canopy), the terraces
with seating steps, and the level changes at the basin. The four project sites (P1–P4) are grey volumes labelled
**placeholder**. They frame the plaza but are not designs.

## 3. Museum: three concepts and the recommendation (§05)

Each concept keeps a transparent central atrium on the sun line. The atrium is the condition the design is built
around.

| Concept | Idea | From the plaza | From above / the bay | Assessment |
|---|---|---|---|---|
| **A — Tidal wings** | Two white concrete wings that curl over at the top like breaking waves, split by a 40 m glazed atrium | A gateway: the sun is framed by the wings and the atrium is the subject | A clear figure; reads at a distance | **Recommended.** The most iconic from every vantage tested, and the strongest frame for the sun |
| B — Strata canyon | A travertine mesa cut by a sinuous canyon atrium, with a bronze bridge | A horizontal mass. The canyon is narrow from the plaza | Reads as a layered block | Weakest silhouette. It reads as a stacked box, not a landmark |
| C — Floating shell | A scalloped white shell on columns over travertine pavilions, open beneath | Elegant and low. The sun shows under the shell edge | The shell reads well from above | Graceful, but it lacks a vertical presence from downtown and the hills |

Views rendered for every concept: the plaza (eye level), an aerial view, and the bay (from 115 m above the headland,
clear of its trees). For A only, also: the downtown side (the west façade in full sun), a hillside vantage, and a boat
on the bay.

**From the water, A's seaward wing is a blank wall.** The boat and bay views show one large, curved, white concrete
face with no openings, joints or relief. The wings are designed for the plaza side. The sea façade needs its own
articulation (openings to the galleries, a terrace at the water, or a change of material), and it is a design task
for the next stage. The bay views also show the empty precinct around the museum (see §10).

**Hillside vantage.** The first mountain vantage (north-east, 1.4 km away) looks straight through the downtown
towers, which hide the museum. That is a real consequence of the master plan, not a rendering fault. A second
vantage on the hills north of the plaza sees the museum. If the museum must read from the far mountains, downtown's
massing along that line needs to step down. That is a master-plan decision for you.

## 4. Museum interior, concept A (§06)

Rendered: the atrium from the entrance (40 m glazed hall, bridge at +12 m, helical ramp, the sun through the
back glass), the painting gallery G1, the sculpture hall G2 (upper level, skylight slots with luminous bands
between them), and the ramp.

Kept from Phase 2: the 40 ft (12.19 m) concrete cube on the plaza and the artwork registry. The galleries hang the
registry's artworks, which are **labelled placeholders**: generated colour fields, not artworks. Sculptures are
abstract placeholder forms on travertine plinths.

**Weaknesses.**

- G1 is a long, plain room. It needs partitions, a coffered or louvred ceiling, and a real hang.
- The artworks are small for the wall size.
- The luminous ceilings are flat emitters. A production version needs daylight from the skylights and track
  lighting.
- The interior is a design study, not a finished fit-out.

## 5. Towers (§04)

| Tower | Height | Silhouette | Base and entrance | Crown |
|---|---|---|---|---|
| Ribbon | 340 m | Undulating white horizontal ribbons around a glass core | Ribbons peel up to form the entrance canopy | Ribbons open into a sky frame |
| Organic spire | 400 m | A bronze helical diagrid that tapers to a needle | The diagrid splays into arches over a ring pool | Needle |
| Crystal | 262 m | Faceted prism (convex hull of rotated sections), silver and blue glass | Granite plinth, recessed glazed lobby | Faceted apex |
| Interwoven | 380 / 318 m | Two twisting towers joined by three sky bridges | A shared podium | Two crowns at different heights |
| Vertical garden | 212 m | Staggered planted terraces, trees on the corners | Recessed colonnade | Planted roof |
| Cantilever | 246 m | Three volumes shifted on steel trusses | Truss-braced base | Shifted top volume |

These are the sculptural 40%. The Phase 2 supporting buildings, unchanged, are the restrained 60%. Every tower has
a curtain wall with mullion fins and spandrel bands. Behind the glass are slabs, lit ceilings that vary by bay,
cores and blinds, so the glazing has depth.

**Weaknesses.**

- In the city, neighbouring towers hide most bases, so the isolated lineup and the six isolated portraits
  (`T_L_*`) are the better views of the designs.
- At street level, the Phase 2 boulevard trees cover the lower floors of the ribbon and interwoven towers.
- The garden tower's planting is sparse.

## 6. Residences and the cliff (§10, §11)

| House | Site | Design |
|---|---|---|
| R1 Strata cliff house | Headland, south face, 76 m cliff | Three travertine-floored bars set into the rock. Each is fanned a few degrees from the one below and cantilevers 6–11 m past the face. Recessed frameless glazing, bronze fins, a lap pool on the top roof, and a board-formed stair core cast against the rock |
| R2 Hillside terrace villa | Upper hillside pad | Three board-formed walls run down the slope and carry three planted roof planes that step down with it, with an infinity pool below |
| R3 Shell house | Headland, south face | A thin white saddle shell on six slender columns over an oval glass pavilion. A travertine plinth cantilevers past the rim |

Each replaces a Phase 2 massing study on the same site. The rest of the Phase 2 cliff and hillside houses are
kept. The cliff geology is the Phase 2 strata terrain: eroded layers, ambientCG Rock051 on the faces, and the sea at
−3 m.

**Weaknesses.**

- The houses are designed at exterior level only; interiors are simple.
- R2's surroundings are the Phase 2 chaparral, which buries it at a distance. In the closer view the hillside is
  already in shadow at this sun angle, so the house reads dimly; its planted lower roof reads as a dark slab, and
  the surrounding shrubs look scattered.

## 7. Light (§09)

Three sunset studies from the H1 camera:

| Study | Sky | Sun elevation | Character |
|---|---|---|---|
| 1 | Poly Haven Qwantani, re-aimed (Qwantani's light, Belfast's alignment) | 2.1° | Clear, warm and bright. The strongest glow through the atrium |
| 2 | ambientCG EveningSky 037B (the hero sky) | 1.0° | Thin cloud and soft light. Cool shadows on the plaza |
| 3 | ambientCG EveningSky 032B, re-aimed | 2.1° | Heavy cloud and a darker, dramatic sky |

**Checked.**

- One sun only (no double reflections).
- No brown haze: the height-dependent haze takes its colour from the sky's own horizon.
- No bloom beyond a small glow above radiance 6.
- Shadows stay cool because they receive only skylight.

**Not hidden:** at 1–2° the plaza is in the museum's shadow, so the paving is lit by the sky, not the sun. That is
what this composition looks like at this hour.

## 8. Real-time hero scene (§14)

`lab/p3/` is built on three.js, the existing stack.

- **Materials:** PBR recipes from the same materials, with the same ambientCG maps at the same tile size.
- **Glass:** physical transmission, so the tower interiors read through it.
- **Water:** a planar reflector.
- **Planting:** 6,202 instances from 7 prototypes.
- **Sky:** the same sky photograph, split into a sun-less environment and a visible background, with the sun's
  measured irradiance.
- **Shadows:** a 4096² shadow map.

**Measured:** only on SwiftShader (software WebGL on the CPU). The hero view H1 draws 52.3 M triangles in 5,952
draw calls per frame (all passes), at 11.3 s per frame on SwiftShader; it loads in 0.64–0.77 s from a local server
(37 MB of files). During this phase the frame went from 416 M to 52.3 M triangles. See `BLENDER_VS_THREEJS.md`.
**Not measured:** any GPU. The Radeon 880M procedure is in `REALTIME_TEST_PROCEDURE.md`. At these counts 60 fps on
the 880M is unlikely without further reductions; this is a judgement, not a measurement.

**Fixed in this phase:** the basin mirror (it had been drawn as a 2 m square at the origin), a bloom that veiled the
frame and read as a glowing sphere around the sun, see-through museum wings (inward-wound faces were culled; opaque
materials are now two-sided), and over-bright interiors (exposure matched to Cycles; the
environment light is cut indoors).

**What the real-time frame lacks** next to Cycles:

- bounce light (shadowed faces are lit only by the environment map);
- soft area shadows;
- the aerial perspective;
- the Phase 2 hillside shrubs;
- ambient occlusion (corners, the underside of the wings and the tree canopies lack depth);
- convincing interiors: the atrium and ramp are flat until a light-map bake or light probes are added.

The page never shows a Cycles frame in place of the real-time one.

## 9. Cinematic plan (§15)

The Phase 2 storyboard (`documentation/master/STORYBOARD_AND_PRODUCTION_PLAN.md`) is kept unchanged. Its
quotation appears once, in shot 11. The Phase 3 hero H1 is the composition for its arrival shot. No human footage
was generated or purchased.

## 10. Honest assessment (§18)

**Convincing:**

- the composition of H1–H3;
- the sun through the atrium and its single reflection;
- the paving and the meridian wall up close;
- the museum's silhouette;
- the cliff composition from the sea;
- the sky in all three sunset studies.

**Not yet photographic:**

- **People** are procedural stand-ins and read as such closer than about 25 m.
- **Placeholder volumes** (P1–P4) are flat grey.
- The **atrium glow** clips to white at the hero exposure.
- The **museum shell** is uniform white concrete without joints or weathering.
- The **gallery interior** is sparse.
- The **precinct** between the museum and downtown is an empty plain.
- **Tree canopies** read slightly dark and heavy at sunset.
- Rendering with Cycles does not by itself make an image photoreal. These images are at the level of an
  architectural visualisation study.

## 11. Approval gate: decisions needed

1. **Museum concept A** (or B or C) as the basis for development.
2. **The hero composition:** H1 as the arrival shot; H2 and H3 as secondary.
3. **The sunset:** Qwantani re-aimed (warm and clear) or EveningSky 037B (soft and cloudy).
4. **The six towers:** keep, revise or replace individually.
5. **Residences R1–R3:** direction approved or not.
6. **Master plan:** step down downtown on the mountain sight line to the museum? Design the empty precinct between
   the museum and downtown?
7. **Paid resources.** None were used. The only one recommended next is a short GPU test, after approval: an
   RTX 4090 or 5090 class cloud machine at about $0.34–0.75 per hour (prices from the feasibility study,
   `PHOTOREAL_PIPELINE_FEASIBILITY.md`; check them again before renting). A test of a few hours would cost a few
   dollars.
   - **Expected benefit:** higher sample counts and 4K frames, which this 4-core CPU cannot render in reasonable
     time.
   - **Not yet measured:** the actual speed-up on this scene.
   - **Limitations:** it does not improve design quality or the stand-in people.
   - **Alternative:** keep rendering at 1600 × 900 and 48 samples on the CPU here, at about 3 minutes per frame.
