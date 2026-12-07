# Phase 3 tools — hero district, museum, towers, residences, real-time export

Scripts that build the Phase 3 hero district **on top of** the preserved Phase 2 city (`tools/city2/`). Nothing in
Phase 2 is modified: `hero3.py` opens the Phase 2 scene (`c6.blend`), removes only what Phase 3 replaces (the
Phase 2 museum and plaza, six towers, plaza trees and stand-ins, three houses) and adds the new work. Everything
runs in the Blender Python module (`bpy` 5.x) on the CPU.

| Script | Builds |
|---|---|
| `fetch_p3_assets.py` | Downloads the CC0 inputs from ambientCG: 15 texture sets and 3 sky photographs |
| `sky3.py` | The sky: a photograph whose sun is separated out. Camera rays see the photograph; all other rays see it without the sun; a sun lamp carries the measured irradiance. Optional re-aiming of the sun elevation |
| `mats3.py` | The material library: scanned PBR, board-formed concrete, cladding with joints, the glass family, water, interiors |
| `arch.py` | Mesh builder (per-face materials, metre UVs), curtain-wall façades with interiors, signed-distance meshing |
| `plaza3.py` | The entrance plaza: rill and basin, grove, terraces, meridian wall, sundial, the 40 ft cube, benches, lights, the **placeholder** project sites P1–P4, stand-in people |
| `museum3.py` | Three museum concepts (A tidal wings, B strata canyon, C floating shell) and the interior of A |
| `towers3.py` | Six signature towers: ribbon, organic spire, crystal, interwoven, vertical garden, cantilever |
| `residences3.py` | Three houses: R1 strata cliff house, R2 hillside terrace villa, R3 shell house |
| `people3.py` | Procedural stand-in figures (not scans; labelled as stand-ins) |
| `hero3.py` | Assembles the district on the Phase 2 scene and saves a `.blend` and a `.json` record |
| `matboard3.py` | Close-range material studies |
| `export3.py` | Exports to the real-time scene in `lab/p3/assets/`: GLB, material recipes, textures, instances, sky |

## Reproduce

```bash
python3 tools/p3/fetch_p3_assets.py P3
```

```bash
python tools/p3/hero3.py --base BUILD/c6.blend --tex P3/mat2k --skies P3/skies/ --out P3/build/hA.blend --museum A --sky ES037B
```

Options: `--museum A|B|C|none`; `--sky ES037B|ES040B|ES032B|ES032B_low|qwantani|qwantani_low`; and
`--parts plaza,museum,towers,trees[,residences]`.

Render with the Phase 2 renderer. Use two processes per frame (beauty first, then the position pass), because a
single process needs more than this machine's 15 GB:

```bash
python tools/city2/render2.py P3/build/hA.blend OUT "--cam=-2,1,1.65;264,-3,22;28" --res 1600 900 --spp 48 --no-data
```

```bash
python tools/city2/render2.py P3/build/hA.blend OUT "--cam=-2,1,1.65;264,-3,22;28" --res 1600 900 --spp 48 --data-only
```

`--cam` is `eye; target; lens` in plan coordinates (a along the arrival axis toward azimuth 300°, s to the right,
z up, metres). Write it with `=` because the value can begin with a minus sign.

Real-time export, then the lab page:

```bash
python tools/p3/export3.py P3/build/hA.blend BUILD/../terrain P3/mat2k lab/p3/assets
```

```bash
npm run lab:p3
```

**Far tree versions.** The hillside and boulevard trees are always at least about 250 m from the six real-time
views. They use versions of the two tree prototypes simplified to about 1,000 triangles (from 6,000–7,000). Make
them after the export:

```bash
for t in proto_island_tree_02 proto_island_tree_03; do npx @gltf-transform/cli@4 simplify lab/p3/assets/protos/$t.glb lab/p3/assets/protos/${t}_far.glb --ratio 0.15 --error 0.05; done
```

**Lab page debugging parameters.** `?hide=name1,name2` hides the exported objects whose names start with those
prefixes. `?wdbg=1` paints the pool mirrors red, to check they are drawn.
