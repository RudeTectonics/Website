# PARALLAX — Asset Register

Every asset in the experience is listed here with its origin, licence and approval status.
Nothing ships to the live site unless it is listed here with the status **approved**.

Last updated: Phase 1.1, December 2026.

## 1. Status vocabulary

| Status | Meaning |
|---|---|
| `procedural` | Generated in code at runtime. No external file, no licence obligations beyond this repository. |
| `cc0` | Third-party file in the public domain (CC0). Credited anyway. |
| `professional` | A real project of the architect, shown as an approximate reconstruction. Facts from `content/portfolio.json`; publication not yet approved. |
| `placeholder` | A stand-in the architect has not designed or approved. It is always labelled "Placeholder study" in the experience. |
| `site` | Part of the city framework (wall, threshold, museum shell), designed in this repository. Awaiting the architect's review. |
| `supplied` | Provided by the architect. Not yet integrated or approved. |
| `approved` | Reviewed and approved by the architect for public release. |
| `draft` | AI-generated or otherwise unreviewed. Excluded from production builds automatically. |

**No asset currently has the status `approved`.** Phase 1 is a prototype awaiting review.

## 2. Third-party software and fonts

| Asset | Version | Licence | Use | Bundled? |
|---|---|---|---|---|
| three.js | 0.187.0 | MIT | Rendering engine and loaders | Yes (in `assets/index-*.js`) |
| Jost (via @fontsource/jost) | 5.x | SIL OFL 1.1 | Interface sans-serif, weights 300 and 400 | Yes (woff2/woff, self-hosted) |
| Cormorant Garamond (via @fontsource/cormorant-garamond) | 5.x | SIL OFL 1.1 | Italic serif for the philosophy and quotations, weights 300 and 400 italic | Yes (woff2/woff, self-hosted) |
| Vite, TypeScript | 8.x, 7.x | MIT, Apache-2.0 | Build tooling only | No |

### 2.1 Third-party files (Phase 1.1)

| File | Source | Author | Licence | Use | Status |
|---|---|---|---|---|---|
| `app/public/env/venice_sunset_1k.hdr` (1.4 MB) | Poly Haven, obtained from the three.js repository (`examples/textures/equirectangular/`) | Greg Zaal | CC0 1.0 | Image-based light of the dusk (rotated to the city's sun, blended toward an authored blue-hour sky). Not shown as a background | cc0 |

Other CC0 HDRIs were downloaded for evaluation (sunrise/sunset skies) and **not** committed.

The fonts are self-hosted from the build, so no request goes to any font CDN and no visitor data is shared.
The OFL allows bundling with software. The font licence texts ship inside the npm packages.

## 3. Procedural assets (generated at runtime, no files)

| Asset | Source file | Notes |
|---|---|---|
| Board-formed concrete (albedo, roughness/metal, normal) | `app/src/materials/textures.ts` (`concreteBoardSpec`) | Phase 1.1: Salk standard — 1.8 × 0.9 m panels with V-groove joints, pour lines, lead-plugged tie holes, restrained variation |
| Shader layers: macro variation, interior-mapped glazing | `app/src/materials/surface.ts` | World-space anti-repetition; rooms traced behind glass with zoned 2700–3500 K occupancy |
| Metals (brushed aluminium, dark steel, white steel, mullion), transparent glass, damp paving, soil, hedge | `library.ts` | Phase 1.1 |
| Javits curtain-wall façade map | `textures.ts` (`facadeSpec('javits')`) | 1.5 m bays, 4.5 m floors, transoms |
| Dusk sky with drifting cloud | `lighting/TimeOfDay.ts` | Authored; replaces the night dome |
| Leaf, needle, scale-leaf and grass cards | `city/landscape.ts` (canvas-drawn at load) | Phase 1.1 |
| Opening wireframe (edges of the real geometry) | `city/wireframe.ts` | Phase 1.1 |
| Smooth concrete, travertine, basalt, granite paving, timber, bronze, white panel, grass, gravel | `textures.ts` | All in metres, tileable |
| Façade maps: curtain wall, bronze, grid, punched, residential (with night window emissive) | `textures.ts` (`facadeSpec`) | Occupant silhouettes are abstract shapes |
| Water normals | `textures.ts` (`waterNormalsSpec`) | Used by the three.js `Water` shader |
| Sundial face (hour lines, inlay) | `architecture/generators/meridian.ts` | Hour lines computed for latitude 34.05° N |
| Sign faces | `city/signage.ts` | Canvas-engraved names; "PLACEHOLDER STUDY" on every placeholder |
| Sky, sun, moon, stars | `lighting/TimeOfDay.ts` | three.js `Sky` shader (MIT) and a procedural star field |
| Trees (plane, cypress, umbrella pine, olive, Japanese maple), grasses, shrubs, wind | `city/landscape.ts` | Phase 1.1: recursive branching with leaf cards, three variants per species, instanced |
| People | `city/people.ts` | Phase 1.1: proportioned, clothed, articulated figures (walk, stand, sit); no faces, no identities. See §3.1 |
| Street lights | `city/streetlights.ts` | Instanced |
| Distant metropolis and mountains | `city/context.ts` | Generic massing, not a depiction of real buildings |
| Soundscape: wind, city, water, harmonic drone, bells, reverb | `app/src/audio/` | Synthesised with Web Audio. No recordings |

### 3.1 Realistic people: limitation

The brief asks for realistic human models, licensed where possible. In this phase no suitable source was available
without a purchase or an account: Poly Haven, ambientCG and similar CC0 libraries were unreachable from the build
environment and offer few people; the free animated characters bundled with the three.js examples are derived from
Mixamo, whose terms do not clearly allow redistribution in a public repository. Rather than revert to abstract figures,
Phase 1.1 uses procedural, anatomically proportioned, articulated figures. **Recommended next step (needs approval, as
it is a purchase):** a licensed library of scanned, low-polygon 3D people with a licence that permits web
distribution, loaded as glTF and instanced.

## 4. Architecture (generated geometry)

### 4.1 City framework (`site`)

| ID | Name | Generator | Status |
|---|---|---|---|
| `meridian-wall` | The Meridian Wall and sundial | `generators/meridian.ts` | site, awaiting review |
| `threshold` | The Threshold | `generators/meridian.ts` (`buildThreshold`) | site, awaiting review |
| `museum` | The Museum (exterior shell only) | `generators/museum.ts` | site, awaiting review |

### 4.2 Placeholder studies (`placeholder`)

These are **not** the architect's projects. They are temporary studies that show the scale and
character of each chapter until real work is supplied. Each one is labelled "Placeholder study"
on its sign, its label, its project panel and in the index, and its location, philosophy and
description fields read "To be supplied".

| ID | Display name | Chapter | Generator |
|---|---|---|---|
| `tower-twist` | Tower Study I | Skyline | `towerTwist` |
| `tower-grid` | Tower Study II | Skyline | `towerGrid` |
| `tower-fins` | Tower Study III | Skyline | `towerFins` |
| `tower-stacked` | Tower Study IV | Skyline | `towerStacked` |
| `tower-garden` | Tower Study V | Skyline | `towerSkyGarden` |
| `arcade-west` | Arcade Study I | Arcade | `arcadeBlock` |
| `terrace-east` | Terrace Study | Arcade | `terraceBlock` |
| `arcade-west-2` | Arcade Study II | Arcade | `arcadeBlock` |
| `arcade-east-2` | Arcade Study III | Arcade | `arcadeBlock` |
| `canopy` | Canopy Study | Forum | `canopy` |
| ~~`hall`~~ | Hall Study | Forum | `culturalHall` — **retired in Phase 1.1** (site taken by the Javits pilot) |
| `sculpture-field` | Sculpture Field | Forum | `sculptureField` |
| `perspective` | Perspective Pavilion | Forum | `perspectivePavilion` |
| ~~`drum`~~ | Drum Study | Forum | `drumPavilion` — **retired in Phase 1.1** (site taken by the Javits pilot) |
| `house-horizontal` | House Study I | Residential Lane | `houseCantilever` |
| `house-courtyard` | House Study II | Residential Lane | `houseCourtyard` |
| `house-timber` | House Study III | Residential Lane | `houseTimber` |
| `house-white` | House Study IV | Residential Lane | `houseWhite` |

The studies are written in the language of the influences listed in the Design Bible. None of them
reproduces a specific existing building.

### 4.3 Professional projects (`professional`)

| ID | Name | Generator | Basis | Status |
|---|---|---|---|---|
| `javits` | Jacob K. Javits Convention Center Expansion | `generators/javits.ts` | Approximate reconstruction from the architect's portfolio (pp. 4–5) and public descriptions; see `ARCHITECTURAL_MODELING_STANDARD.md` §6 | professional — publication not approved |

The architect's portfolio PDFs and the reference images are **not** in the repository (private and third-party
material). No photographs of the built project are included.

## 5. Content awaiting the architect

| Item | Where it goes | Current state |
|---|---|---|
| Opening narration (audio and transcript) | `app/public/audio/`, `app/src/content/narration.ts` | **Not supplied.** No narration has been written or invented. Captions and the transcript show a neutral "to be supplied" note. |
| Approval of the portfolio registry (`content/portfolio.json`, 20 projects) and of the Javits text | Panel and text edition | Facts compiled and partly verified; **awaiting approval** |
| Approved photographs of the Javits Center (with photographer credit and licence) | `app/public/media/javits/` | Not supplied; none shown |
| Real projects (models, renderings, drawings, diagrams, material studies, text) | `app/public/models/`, `app/public/media/`, `app/src/content/projects.ts` | Not supplied. Each placeholder panel shows four "To be supplied" media slots. |
| The Cube installation | `app/src/museum/installations/cube.ts` | Specification and interfaces only. No input is collected. |
| Museum galleries and works | `app/src/museum/collections.ts` | Data model only. |

## 6. Intake rules for supplied assets

1. **3D models**: glTF binary (`.glb`), metres, +Y up, the front facing the route. Draco or Meshopt
   compression where possible. Under 15 MB per building. Use the textures at 2K maximum. Put them in
   `app/public/models/<project-id>.glb` and set `model: '<project-id>.glb'` on the project (the loader looks in `models/`).
   The city then swaps the generated placeholder for the model when the visitor comes within 650 m.
2. **Images**: AVIF or WebP with a JPEG fallback, 2560 px longest side maximum, in
   `app/public/media/<project-id>/`.
3. **Audio**: Opus in `.webm` and AAC in `.m4a`, −16 LUFS integrated, in `app/public/audio/`.
   Every narration file needs a matching transcript with cue times in `narration.ts`.
4. Record each new asset in this register with its source, author, licence, and the date and person
   who approved it.
5. AI-generated material enters as `draft` with `source: 'ai'` and stays out of production builds
   until it is reviewed and changed to `approved`.

## 7. Approval log

| Date | Asset | Approved by | Notes |
|---|---|---|---|
| — | — | — | No approvals recorded yet. |
