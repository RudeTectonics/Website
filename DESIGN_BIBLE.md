# PARALLAX LA — Design Bible

> **"Architecture is not meant to grab our attention but to seduce our emotions."**

This is the permanent creative direction for **parallaxla.com**. Every session, human or AI, must read it before
changing the experience. Part I restates the brief the owner approved. Part II sets out the architectural and urban
language created in Phase 1 to carry it out, and every later addition must follow it.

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
The journey runs from **morning → daylight → afternoon shadow → golden hour → night at the museum**. At night,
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
