# Asset and licence register

Every third-party asset in the launch site or its renders. **No paid asset, no asset with a non-redistributable licence
and no Google Earth geometry or imagery is used.** Licences are as published by each provider (Poly Haven and ambientCG
publish all their assets under CC0 1.0). Recheck the provider pages before the public release.

| Asset | Source | Licence | Used in | Redistributed in the public site? |
|---|---|---|---|---|
| Concrete034, Concrete031, Tiles139, Granite005A, Wood066, WoodFloor051, Travertine009, Plaster001, Grass004, Gravel022 and the rest of `tools/p3/fetch_p3_assets.py` | ambientCG | CC0 1.0 | materials of the precinct (baked into the site's textures and light maps) | yes, as baked textures |
| Qwantani Sunset (Pure Sky) HDRI | Poly Haven | CC0 1.0 | the site's sky and far-field panorama until 8 Dec (superseded by EveningSky 040B); the Cycles stills of 7 Dec before the sky pass | no longer shipped |
| EveningSkyHDRI040B (4K HDR) | ambientCG | CC0 1.0 | the GPU 4K stills (dusk and blue hour), via `tools/launch/gpu/look.py` | no (renders only) |
| Tree and grass prototypes | Poly Haven | CC0 1.0 | precinct planting (site and renders) | yes |
| `marble_bust_01`, `horse_head`, `ceramic_vase_03`, `concrete_cat_statue` (glTF, 1k) | Poly Haven | CC0 1.0 | sculptures on plinths in the gallery, renders only (`tools/launch/furnish.py`) | no |
| Jost and Cormorant Garamond fonts | Fontsource (npm) | SIL Open Font License 1.1 | site typography | yes (OFL allows bundling) |
| three.js | npm | MIT | site | yes |

## Added in the production pass (8 December 2026)

| Asset | Source | Licence | Used in | In the public site? |
|---|---|---|---|---|
| `pine_sapling_medium`, `tree_small_02`, `jacaranda_tree` (trees), `shrub_01/02/04`, `fern_02`, `grass_medium_02` | Poly Haven | CC0 1.0 | the arrival garden (stills: full models, decimated for rendering) | trees: as Cycles-rendered **impostor images** (tools/prod/impostors.py); shrubs, ferns, grasses: simplified meshes |
| `rock_moss_set_01`, `rock_moss_set_02`, `boulder_01`, `namaqualand_boulder_02`, `stone_01` | Poly Haven | CC0 1.0 | garden rocks (stills and site) | yes, simplified and compressed |
| `moss_01`, `shrub_03`, `grass_bermuda_01` | Poly Haven | CC0 1.0 | downloaded, not used | no |
| EveningSkyHDRI040B (4K) | ambientCG | CC0 1.0 | the sky of every production still, the café plate and the new far-field panorama | yes, inside the panorama |
| Grass004, Gravel022, Rock058, Concrete031 | ambientCG | CC0 1.0 | garden moss, raked gravel, pond bed; café floor | yes, as textures |

## Made here in the production pass (not third-party)

| Item | Script | Notes |
|---|---|---|
| Mexican fan palms (5 variants, ~3,000 instances) | `tools/prod/palms.py`, `populate.py` | procedural geometry |
| 480 further hillside houses | `tools/prod/populate.py` | the project's own Phase 2 house designs, re-used as linked duplicates |
| Meridian tower, five further sculptural towers, the 720 m Filament supertall | `tools/prod/towers_p.py`, `refine.py` | procedural |
| The arrival garden (ground, pond, stones, wall, lights) | `tools/prod/garden.py` | procedural, with the CC0 plants and rocks above |
| The architect's notebook page, drawing animation and the graphite-to-light transition | `tools/prod/notebook.py` | procedural; generated from the tower's real geometry |
| The café, the architect figure, his hand and the pencil | `tools/prod/cafe.py` | a **stand-in figure** modelled for silhouette; not a scan or a real person |
| The opening's soundtrack | `tools/prod/film.py` | synthesised from noise and sines: nothing to license |
| Inspiration reference images (7 folders, 246 images) | supplied by the owner | **private**: kept outside the repository, never published |

## The PARALLAX opening film (8 December 2026)

| Item | Source | Notes |
|---|---|---|
| Three source films (10 s, 15 s, 15 s), their images and their sound | supplied by the owner; generated with an AI video service (file names: Seedance 2.5) | the owner's approved creative direction. **AI-generated footage**: the site does not present it as built architecture. Its terms of use are the owner's to confirm before publication |
| The edit, grade, titles, slow motion, the Meridian-in-light shot, the watercolour transition | `tools/film/parallax_edit.py` | made here from the source films and the site's own sketch data |
| The soundscape and the garden loop | `tools/film/sound/` | synthesised here, with sounds taken from the three source films (see `documentation/parallax_film/SOUND_NOTES.md`); no music library |
| The Gateway (canopy, walls, paving, pool, lights, the PARALLAX inscription) | `site/src/gateway.ts` | modelled here after the film's last shot; CC0 textures already listed above |

## The journey (9 December 2026)

| Item | Source | Licence | In the public site? |
|---|---|---|---|
| Plates and drawings of seven works | the owner's portfolio PDF (pages 2–15) | the owner's material (images by the project teams) | **not committed**; private preview only, until the owner approves (`documentation/parallax_journey/README.md`) |
| MiDaS v2.1 small (depth estimation, run at build time) | github.com/isl-org/MiDaS | MIT | no (only its depth maps) |
| Architects Daughter (handwriting) | Kimberly Geswein | SIL Open Font License 1.1 | yes, with its licence file |
| The Cube render | `tools/journey/cube.py` | made here | yes |

## Made here (not third-party)

| Item | Status |
|---|---|
| The precinct architecture, city, towers, terrain and residences (`tools/launch`, `tools/p3`, `tools/city2`) | generated by the project's own scripts |
| Six colour-field canvases in the renders (`placeholder_canvas_NN`) | **placeholders** generated by `furnish.py`. They are not the owner's work and must be labelled as placeholders wherever a render is shown |
| Blank canvases in the real-time gallery (`site/public/art/art.json`, slots G1–G6) | **placeholders**, listed as such in Art & Objects |
| Synthesised ambient sound (`app/src/audio`) | made here; off by default |

## Not used, by rule

- Google Earth or Google Maps geometry or imagery: none extracted or shipped.
- The owner's private portfolio documents and drawings: not committed. Project facts in the site come from
  `app/src/content/portfolio.json` with credits as recorded there.
- AI-generated imagery: none in the site. None is presented as built or navigable architecture.
