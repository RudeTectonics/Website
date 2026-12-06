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

### 4.1 Pipeline (Phase 1.2)

| Option | Use when | Notes |
|---|---|---|
| **Blender script** (`tools/blender/*.py`, see its README) | The default since Phase 1.2: buildings, the court, towers, houses | Geometry authored in code with `bpy`; real joints, reveals, tie holes and mullions as geometry; Cycles-baked AO in `COLOR_0`; `PX_<role>` materials; joined per material; meshopt-compressed GLB. Rebuildable and reviewable |
| Supplied glTF (`app/public/models/<id>/<id>.glb`) | The architect supplies a BIM/CAD-derived model | Name materials `PX_<role>` or keep the model's own (set `keepUV`). Export from Revit/Rhino → glTF; meshopt compression; textures ≤ 2K; ≤ 15 MB |
| Parametric generator (`architecture/generators/*.ts`) | Fallback only | The Phase 1–1.1 route. Kept for the museum shell; not used for new work |

Compression: geometry is meshopt-quantised (decoded by three.js's `MeshoptDecoder`, bundled). The loader dequantises
positions and normals to metres at load (`world/assets.ts`), because the UV projection and the façade shaders work in
object metres. KTX2/Basis texture compression is not used yet: the encoder (`toktx`) could not be installed in the
build environment; textures are 1K JPEG.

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

### 5.1 Sketch to reality (Phase 1.3)

A building can arrive as a drawing and become real as the visitor approaches (`fx/Materialize.ts`,
`PHASE_1_3_PRODUCTION.md` §4). Registration is one call, made after the building's geometry exists:

```ts
materialize.register('javits', frame, scene, { far: 185, near: 38, latch: true, rate: 0.28 });
```

The engine derives the drawing from the model's own feature edges, so **no separate drawing is authored and no
geometry is invented for it**: what is drawn is exactly what is modelled. Requirements for a model to read well:

- Closed, clean feature edges (no co-planar slivers): the drawing shows every crease sharper than 28°.
- Repeated elements (mullions, louvres) as real geometry, since they become the hatching of the drawing.
- At most about 40 000 edge segments after merging; beyond that the shortest are dropped.
- Leaves and other alpha-tested materials skip the white-model stage automatically.
- At most eight buildings can be registered at once (shader volumes); the choice is editorial.

## 6. The Javits Center pilot

### 6.1 Sources consulted

- The architect's Project List (PDF) and Portfolio (PDF), pp. 4–5: project text, responsibilities, the photograph
  "View from 11th Ave", the ballroom and the atrium, exterior skin component axonometrics, roof and connectivity
  diagrams, and a longitudinal section at the atrium lobby and prefunction. Private; not in the repository.
- Public sources (URLs in `portfolio.json`): Building Design + Construction; New York State Governor's office press
  release on completion; TVS Design project page; Architectural Record on the rooftop farm; Moody Nolan project page;
  Engineering News-Record.

### 6.2 Phase 1.2 correction: the entrance

**What was wrong.** Phase 1.1 put the glass entrance volume at the *north* corner of the 11th Avenue frontage and
modelled it in code (`architecture/generators/javits.ts`). Public descriptions place the expansion's glass-enclosed
public entrance and atrium on 11th Avenue at the *south* end (W 38th Street), where the expansion meets the 1986
building; the portfolio photograph "View from 11th Ave" agrees in composition (glass cube, silver panel pier beside
it, panel-clad block beyond).

**What changed.** The building is now modelled in Blender (`tools/blender/javits.py` →
`app/public/models/javits/javits.glb`, 1.4 MB) and the composition is rebuilt around the entrance:

1. Glass entrance cube at the south end of the 11th Avenue frontage, ≈ 42 × 40 m on plan, ≈ 46 m high:
   exposed corner columns, a mid-height girder at 24 m, a ring beam, mullions at 1.5 m, a glazed roof with louvres,
   and a serrated crown; prefunction terraces and escalators visible behind the glass.
2. A cantilevered entrance canopy 12 m deep at 6 m with recessed downlights, over three glazed vestibules.
3. The silver metal-panel pier on the north side of the cube, taller than it (≈ 50 m) and projecting beyond the glass.
4. The panel-clad main block (≈ 42 m, pitched roof to a ridge at ≈ 47 m) running north, with horizontal reveals,
   glazed slots and fins; the truck louvres on the 12th Avenue side.
5. The rooftop terrace, a pavilion of ≈ 50 × 30 m, the farm beds, green roof and greenhouse.

Cycles previews were compared with the portfolio photograph for composition (not published).

**Assumptions** (no measured drawings were available):

| Assumption | Basis |
|---|---|
| Footprint ≈ 156 × 240 m, the frontage on local +z | Block between W 38th–40th St and 11th–12th Ave (public) |
| Cube width and height ≈ equal (≈ 42 m, 46 m) | Proportions in the 11th Ave photograph |
| Girder at 24 m, mullion module 1.5 m | Read from the photograph; module also used for the curtain-wall map |
| Pier 12 m wide, 50 m high | Proportions in the photograph |
| Canopy depth 12 m, soffit at 6 m | Proportions in the photograph |
| Main block 42 m, ridge 47 m | Section (small scale) and public overall height (≈ 55 m incl. rooftop) |
| Rooftop pavilion 50 × 30 m | Public area figure (≈ 1,500 m²) |
| Material roles: `glass_interior`, `metal_silver_panel`, `metal_alu`, `concrete_cast` | Photographs; colours are the city's materials, not measured |

### 6.3 What is modelled, and how faithfully

| Element | Fidelity |
|---|---|
| Massing and the 11th Avenue composition | Close in character; dimensions estimated |
| Entrance cube, canopy, vestibules, pier | Close in character |
| Atrium interior (terraces, escalators) | **Simplified**, seen through the glass |
| Exhibition halls, ballroom, meeting rooms | **Not modelled** (lit glazing only) |
| Truck marshalling | Louvres and openings only |
| Rooftop pavilion, farm, green roof | Layout schematic |
| Lighting | Interpretive |

### 6.4 Limitations

- No measured drawings; heights and spans are estimated from photographs and a small-scale section.
- The 1986 Javits building, the surrounding streets and Hudson Yards are not represented. The expansion stands alone
  on parcel PRJ-W1 of the Projects Boulevard, its 11th Avenue façade facing the boulevard.
- Approved photographs were not supplied, so none is shown. The panel says so.
- The label on the sign, the panel and the text edition reads "approximate reconstruction".

### 6.5 Sketch to reality (Phase 1.3)

Javits is the first building registered with the sketch-to-reality engine: a graphite drawing beyond 185 m, a white
model, then its materials, fully real within 38 m; once real it stays real (departure latch), and replay returns it to
the drawing. **Its geometry was not changed in Phase 1.3.** The drawing and the white model show the Phase 1.2
reconstruction exactly, including its approximations (§6.3, §6.4): the estimated dimensions, the schematic roof and
the entrance as corrected in §6.2. No entrance geometry was added or invented.

### 6.6 Viewpoints

| Viewpoint | Kind | Completeness |
|---|---|---|
| Exterior: the entrance cube and canopy from the boulevard forecourt | exterior | complete |
| Approach: under the canopy at the vestibules | exterior | complete |
| Rooftop: terrace, pavilion, green roof and farm | rooftop | simplified |

## 7. Acceptance checklist (per project)

- [ ] Facts only from the registry, each sourced; discrepancies recorded
- [ ] "Approximate reconstruction" on sign, label, panel and text edition
- [ ] Contributions phrased as team membership; team credited
- [ ] No proprietary geometry or imagery; no personal contact details
- [ ] Components separated; materials from the library; repeated elements instanced
- [ ] Each viewpoint rendered and inspected at dusk; nothing visible through gaps; no camera clipping
- [ ] Unfinished environments labelled "simplified" or withheld
- [ ] Console free of errors; frame time measured (see `PHASE_1_3_TEST_REPORT.md`)
- [ ] If registered for sketch to reality: drawing, white model and materialising states inspected (§5.1)
