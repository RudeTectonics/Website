# PARALLAX — Architectural Modelling Standard

How a project enters the city: how it is researched, modelled, documented, registered and checked. Written for the
Javits Center pilot (Phase 1.1) and binding for every later project, by people or by AI agents.

## 1. Principles

1. **Truth before beauty.** A professional project shows only facts from `app/src/content/portfolio.json`, each with
   a source. Discrepancies between documents are recorded there, never silently resolved.
2. **A reconstruction says so.** Every real building in the fictional city is labelled an *approximate
   reconstruction* on its sign, its label, its panel and in the text edition. It is a visualisation, not an as-built
   model.
3. **Contributions, not authorship.** The architect's role is shown as contributions *as a member of the project
   team*, with the project team credited alongside.
4. **Nothing proprietary.** No Google Earth (or similar) geometry or imagery; no third-party photographs, drawings or
   models without a licence recorded in `ASSET_REGISTER.md`; no portfolio PDFs or reference images in the repository;
   no personal contact details anywhere.
5. **Unfinished is labelled.** An environment that is not complete (an interior, a roof) is offered as
   "simplified", with a note on what is schematic, or not offered at all.

## 2. Research record (per project)

Record in `portfolio.json` and in this document's project section:

| Field | Content |
|---|---|
| Sources | The architect's documents (by name and page) and public URLs actually consulted |
| Verified facts | Facts confirmed by at least one public source |
| Unverified facts | Facts only in the architect's documents (shown, but marked where it matters) |
| Discrepancies | Every conflict between sources, and which value is displayed and why |
| Rights | What may be shown publicly (photographs need the architect's approval and the photographer's licence) |
| Limitations | What could not be determined, and how it was approximated |

## 3. Units, axes and placement

- Metres, +Y up. **Local frame: +Z is the principal (entrance) façade, origin at the footprint centre.**
- The master plan rotates the building to face its street (`city/masterplan.ts`, parcel `rotY`).
- Real dimensions are kept. If a real building does not fit an existing parcel, a parcel is created for it (as
  `FOR-JAV` for Javits) rather than scaling the building.
- The building's site is reserved (`reserve` in the project data) so the generic city fabric keeps clear of it.

## 4. Modelling

### 4.1 Pipeline options (evaluated for the pilot)

| Option | Use when | Notes |
|---|---|---|
| **Parametric generator** (`architecture/generators/*.ts`, the kit in `architecture/kit.ts`) | Massing, envelopes, repetitive structure, roofs | Used for Javits. Tiny download, editable in code, shares the city's materials and lighting. Precision limited to what the sources support |
| Supplied glTF (`app/public/models/<id>.glb`) | The architect supplies a BIM/CAD-derived model | Set `model:` on the project; the city swaps the generator for the model within 650 m. Export from Revit/Rhino → glTF; Draco or Meshopt compression; textures ≤ 2K (KTX2/Basis when available); ≤ 15 MB |
| Hybrid | A generator for the context, a supplied model for a signature element | Supported: the generator's groups are separate |

Compression formats: Draco and Meshopt geometry and KTX2/Basis textures are supported by three.js loaders already in
the dependency tree (`DRACOLoader`, `KTX2Loader`, `MeshoptDecoder`). They need their decoder files served from the
site; add them when the first supplied model arrives. Procedural textures (the current city) need no compression.

### 4.2 Components

Build each building as **separate, named component groups** so any one can later be replaced by a measured or
supplied model: shell, primary façade, structure, roof, interior, lighting. Javits: `javits-shell`, `javits-atrium`,
`javits-frame`, `javits-roof`, `javits-lights`.

### 4.3 Geometry rules

- Model reveals, joints, mullions, fins, chords and canopies as **geometry** where they read at eye level within
  50 m; leave finer pattern to the material maps.
- Elements in the city's material palette only (`materials/library.ts`); add a material there, never inline.
- Glazing that should show interiors uses an interior-mapped façade material (`facade*` keys); glazing that must be
  seen through (atria) uses `glassTransparent` with real geometry behind it.
- Merge by material (the kit does this). Repeated objects (trees, people, fixtures) are instanced.
- Every interior surface a viewpoint can see must exist; nothing may be visible through a gap.

### 4.4 Lighting

- Exterior architectural lighting is drawn as emissive strips (`lightWarm`, `lightCool`): canopy soffits, grazing
  lines at the base of structure, crown undersides. No coloured light.
- Interior light comes from the interior-mapped façades and from emissive fittings on slab edges and ceilings.

## 5. Registration (data only — no engine changes)

In `app/src/content/projects.ts`:

| Field | Meaning |
|---|---|
| `id`, `status: 'professional'`, `source: 'owner'` | Identity and category |
| `chapter`, `route`, `parcel` | Where it stands |
| `generator` and/or `model` | Geometry source |
| `portfolioId` | The registry record that supplies every displayed fact |
| `reserve` | World rectangle kept clear of the city fabric |
| `viewpoints` | Named places in the local frame: `exterior`, `interior`, `rooftop`, each with `completeness` and a note |
| `disclosure` | The sentence shown with the project on how the representation relates to the real building |
| `loading` | `eager` (built with the city) or `near` (loaded on approach) |
| `info.media` | Slots for approved photographs and drawings, shown only once approved |

The city transforms viewpoints into world space, places people inside and on the roof in the building's own frame,
adds the sign, the label and the panel. Visiting an interior or a roof is a cut through darkness (a flight would pass
through walls); the exterior is reached by the usual eased flight.

## 6. The Javits Center pilot

### 6.1 Sources consulted

- The architect's Project List (PDF) and Portfolio (PDF), pp. 4–5: project text, responsibilities, photographs from
  11th Avenue, the ballroom and the atrium, exterior skin component axonometrics, roof and connectivity diagrams, and
  a longitudinal section at the atrium lobby and prefunction.
- Public sources (URLs in `portfolio.json`): Building Design + Construction; New York State Governor's office press
  release on completion; TVS Design project page; Architectural Record on the rooftop farm; Moody Nolan project page;
  Engineering News-Record.

### 6.2 What is modelled, and how faithfully

| Element | Basis | Fidelity |
|---|---|---|
| Footprint ≈ 156 × 240 m | Block between W 38th–40th St and 11th–12th Ave (public sources) | Approximate; the real building adjoins the 1986 hall |
| Main block ≈ 40 m, metal-panel envelope, horizontal reveals | Portfolio photographs and section | Approximate heights; panel module simplified |
| Glass corner volume ≈ 46 m on 11th Ave at W 40th St | Portfolio photograph "View from 11th Ave" | Close in character; dimensions estimated |
| Exposed steel frame: corner columns, mid-height girder, ring beam | Same photograph | Close in character |
| Louvred crown over the corner volume | Same photograph | Blade spacing estimated |
| Silver metal-panel volume south of the atrium, glass slots | Same photograph | Approximate |
| Cantilevered entrance canopy with soffit lights | Same photograph | Approximate |
| Full-height atrium, prefunction terraces, escalators | Atrium photograph and section | **Simplified**: finishes, furniture and stairs are schematic |
| Long-span roof trusses over the atrium | Atrium photograph | Warren trusses at 6 m; real member sizes unknown |
| Exhibition hall interior, ballroom, meeting rooms | — | **Not modelled** (seen only as lit glazing) |
| Truck marshalling at grade on W 40th St | Public sources (four-level truck building) | Represented by openings only |
| Rooftop pavilion ≈ 1,500 m² (≈ 16,200 SF) glass room | Public sources (WXY) | Layout schematic |
| One-acre farm, green roof, terrace | Public sources and the portfolio's green-roof diagram | Layout schematic |
| Exterior and interior lighting | Inferred | Interpretive |

### 6.3 Limitations

- No measured drawings were available; heights and spans are estimated from photographs and a small-scale section.
- The 1986 Javits building, the surrounding streets and Hudson Yards are not represented; the expansion stands alone
  on the Forum.
- Approved photographs were not supplied, so none is shown. The panel says so.
- The Hall Study and the Drum Study placeholders, which stood on this site, were retired from the plan.

### 6.4 Viewpoints

| Viewpoint | Kind | Completeness |
|---|---|---|
| Exterior: the corner volume and canopy from the boulevard | exterior | complete |
| Atrium: ground floor, looking along the terraces | interior | simplified |
| Rooftop: terrace, pavilion, green roof and farm | rooftop | simplified |

## 7. Acceptance checklist (per project)

- [ ] Facts only from the registry, each sourced; discrepancies recorded
- [ ] "Approximate reconstruction" on sign, label, panel and text edition
- [ ] Contributions phrased as team membership; team credited
- [ ] No proprietary geometry or imagery; no personal contact details
- [ ] Components separated; materials from the library; repeated elements instanced
- [ ] Each viewpoint rendered and inspected at dusk; nothing visible through gaps; no camera clipping
- [ ] Unfinished environments labelled "simplified" or withheld
- [ ] Console free of errors; frame time measured (see `PHASE_1_1_TEST_REPORT.md`)
