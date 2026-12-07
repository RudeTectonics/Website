# Launch scene pipeline

The glass-volume precinct of the launch site: built in Blender (bpy), lit and baked in Cycles, drawn in the browser by
`site/` (three.js). Run with the Blender Python used in earlier phases (`bpy` 5.x as a Python module). `SCR` below is
any scratch folder outside the repository; generated `.blend` files and renders are not committed.

| Script | Does |
|---|---|
| `pavilion.py` | Builds the precinct on a plinth by the sea: concrete walls and court, clear glass gallery, link and upper box, frosted lantern and pavilion, a reflecting pool, timber deck, meadow and gravel, trees and grasses. With `--base far.blend` it is placed in the Phase 3 coastal world (downtown towers, hillside residences and street life left out by `--drop`; terrain darkened; blue-hour sky tint). Writes `OUT.json` (object roles, stations, volumes). |
| `pano.py` | Renders everything outside the precinct as one 4096 × 2048 equirectangular Cycles panorama plus a distance grid (512 × 256), with height-dependent coastal haze. The page rebuilds it as a displaced sphere. |
| `bake.py` | Removes the far world, unwraps a light-map UV set, bakes diffuse irradiance (opaque surfaces) and radiance (frosted glass), smooths and Reinhard-encodes the maps, and exports `launch.glb`, `scene.json`, `materials.json`, textures and the two plant prototypes. |
| `stage.py` | Copies the bake and panorama outputs into `site/public/launch/`: denoises the light maps (edge-preserving), stores large ones as JPEG. |

## Commands

```bash
python tools/p3/fetch_p3_assets.py SCR/p3
```

```bash
python tools/p3/hero3.py --base SCR/city2/build/c6.blend --tex SCR/p3/mat2k --skies SCR/p3/skies/ --out SCR/p3/build/far.blend --museum none --sky qwantani_twilight --parts towers,residences
```

```bash
python tools/launch/pavilion.py --tex SCR/p3/mat2k --skies SCR/p3/skies/ --out SCR/launch/pavF.blend --protos SCR/p3/build/far.blend --base SCR/p3/build/far.blend
```

```bash
python tools/launch/pano.py SCR/launch/pavF.blend SCR/launch/pano --res 4096 --spp 24
```

```bash
python tools/launch/bake.py SCR/launch/pavF.blend SCR/launch/web --tex SCR/p3/mat2k --spp 64
```

```bash
python3 tools/launch/stage.py SCR/launch/web SCR/launch/pano
```

Cycles stills from a station (plan coordinates `a,s,z`; see `STATIONS` in `pavilion.py`):

```bash
python tools/city2/render2.py SCR/launch/pavF.blend OUT "--cam=212,-246,2.25;345,-240,7.5;30" --res 1600 900 --spp 64 --haze-km 2
```

## Timings on this container (4 vCPU, no GPU)

| Step | Time |
|---|---|
| `pavilion.py --base` | about 1 min |
| `pano.py` 4096 × 2048, 24 samples | 4 min |
| `bake.py`, 64 samples (13 light maps) | 24 min of baking, plus unwrapping and export |
| `stage.py` (with light-map denoise) | 33 s |
| Station still 1600 × 900, 64 samples | 2.7–4.6 min |
| Station still 640 × 360, 16 samples | 25–30 s |

## Assets and licences

All textures are ambientCG (CC0 1.0): Concrete034, Concrete031, Tiles139, Granite005A, Wood066, WoodFloor051,
Travertine009, Plaster001, Grass004, Gravel022 and others listed in `fetch_p3_assets.py`. The sky is Poly Haven
"Qwantani Sunset (Pure Sky)" (CC0). Trees and grasses are the Poly Haven prototypes used since Phase 2 (CC0). No paid
asset is used.

## GPU renders (RunPod) and the final look

`tools/launch/gpu/` drives one rented GPU pod over HTTPS. The API key is never read here; the environment's proxy
adds it.

| File | Role |
|---|---|
| `runpod_job.py` | create, wait, put, run, get, terminate and list, with a state file kept in scratch |
| `srv.py` | the pod's own file and job server, protected by a per-pod token; it deletes the pod after `MAX_MIN` minutes |
| `pod_setup.sh` | installs Blender (bpy 5.3.0) on the pod |
| `jobs.sh` | `bench`, `preview`, `shots` and `final` (4K, 256 samples, OIDN); GPU memory is logged |
| `look.py` | swaps in a cloudy ambientCG sky (optionally re-aimed below the horizon) and repairs the placeholder canvases |
| `cameras.txt` | the candidate cameras |

`../furnish.py` adds the CC0 sculptures and the placeholder canvases to a scene. Costs and timings are in
`documentation/launch/EXPENDITURE.md`.
