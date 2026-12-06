# tools/master — one master scene for the drawing, the film and the interactive city

Everything in the new opening comes from **one Blender scene** (`master_scene.py`) and **one camera**
(`entrance_camera.json`). The drawing is computed from the scene's geometry through that camera; the Cycles passes,
the seven-stage transformation and the three.js handoff use the same camera. Geometric identity is a property of the
construction, and it is measured (§5).

Status: **proof of concept, low resolution, CPU-rendered. Not photoreal and not final.** See
`documentation/master/` for the storyboard, the method for the architect and the café, and costs.

## 1. Setup

Linux (this cloud container, or a rented GPU machine):

```bash
bash tools/master/setup_env.sh /path/to/work
```

It creates `work/venv` with Blender as a Python module (`bpy` 5.3.0, Python 3.13), installs numpy, scipy,
contourpy and Pillow for the system Python, and fetches the CC0/OFL inputs into `work/assets` with
`fetch_assets.py` (≈ 340 MB; never committed). ffmpeg must be installed.

On the Windows PC (not tested from here; nothing installed in the cloud reaches your PC): install Python 3.13 from
python.org and ffmpeg, then in PowerShell:

```bash
py -3.13 -m venv work\venv
work\venv\Scripts\pip install bpy==5.3.0 numpy scipy contourpy pillow
py -3.13 tools\master\fetch_assets.py work\assets
```

Rendering on the Radeon 880M is possible with `--device HIP` only if Blender supports that integrated GPU; CPU
works everywhere. A rented NVIDIA GPU: `runpod/README.md`.

## 2. Files

| File | Runs with | Does |
|---|---|---|
| `entrance_camera.json` | — | The authoritative camera: position, heading, lens, sensor, shift, clip |
| `master_scene.py` | bpy | Builds the plaza, wall, pool, sundial, glass buildings, city, planting, sky and sun; renders `beauty`, `clay_lit`, `clay_ambient`, `data` (position/normal/class), exports `lines` (vector edges), `glb`, `derived` (FOVs, vanishing points, three.js parameters), `blend`. `--device CPU/OPTIX/CUDA/HIP` |
| `cycles_device.py` | bpy | Device selection; a GPU type never falls back to CPU silently |
| `develop.py` | bpy | EXR → AgX "Medium High Contrast" PNG, with distance haze from the position pass |
| `exr2npy.py` | bpy | EXR passes → `.npy` |
| `drawing.py` | python3 | The drawing: visible edges (position-pass occlusion test), construction lines, formwork, paving, vegetation contours, hatching, handwritten notes; a timed stroke order (`build`, `frame`) |
| `poc_film.py` | python3 | `pages` (the page sequence for the sketchbook) and `film` (inside the drawing → seven stages → quote → hold → mp4) |
| `sketchbook_shot.py` | bpy | Shot 07: the table, sketchbook and pencil; the pencil draws the continuous line; the camera ends square to the page so the page *is* the entrance frame |
| `export_lab.py` | python3 | Writes the lab page's assets (`lab/handoff/assets/`) |
| `fit_grade.py` | python3 | Fits the lab's grade (luminance curve + colour matrix) against the Cycles frame |
| `continuity_metrics.py` | python3 | Mean absolute difference, edge correlation and best image shift between two frames |
| `fetch_assets.py`, `setup_env.sh`, `runpod/` | | Reproducible setup and GPU rendering |

## 3. Producing the proof of concept

```bash
W=/path/to/work; PY=$W/venv/bin/python; T=$PWD/tools/master; cd $W/assets
for m in lines data; do $PY $T/master_scene.py --assets . --out out/set1 --mode $m --res 1280 720; done
$PY $T/master_scene.py --assets . --out out/set1 --mode beauty --res 1280 720 --samples 128
$PY $T/master_scene.py --assets . --out out/set1 --mode clay_lit --res 1280 720 --samples 64
$PY $T/master_scene.py --assets . --out out/set1 --mode clay_ambient --res 1280 720 --samples 48
for m in derived glb; do $PY $T/master_scene.py --assets . --out out/set1 --mode $m; done
$PY $T/exr2npy.py out/set1/data_*.exr
O=out/set1
$PY $T/develop.py $O/beauty.exr $O/beauty.png --exposure -0.45 --position $O/data_position.exr --index $O/data_index.exr --haze 0.8
$PY $T/develop.py $O/beauty.exr $O/beauty_nohaze.png --exposure -0.45
for m in clay_lit clay_ambient; do $PY $T/develop.py $O/$m.exr $O/$m.png --exposure -0.45; done
cd $O; export PX_FONTS=$W/assets/src
python3 $T/drawing.py build .
python3 $T/poc_film.py pages .
$PY $T/sketchbook_shot.py --pages pages --tips pages/tips.json --out sk --frames 101 --res 1280 720 --samples 20 \
    --timber <repo>/app/public/textures/timber/color.jpg --hdri $W/assets/hdri/industrial_sunset_02_puresky_4k.hdr
python3 $T/poc_film.py film . sk
```

The GLB is optimised with gltf-transform (meshopt, WebP 1024 px; palette, join and instancing off so the
materials keep their names):

```bash
npx @gltf-transform/cli optimize web/master_plaza.glb web/master_plaza_opt.glb --compress meshopt \
    --texture-compress webp --texture-size 1024 --simplify false --palette false --join false --instance false
```

Then the lab: `python3 $T/export_lab.py . $W/assets/src/industrial_sunset_02_puresky_1k.hdr <repo>/lab/handoff/assets --video poc_pencil_to_city.mp4`,
and `npm run lab` in the repository.

## 4. The handoff (lab/handoff)

- `MasterCamera` reproduces the Blender lens exactly: horizontal FOV 73.74°, lens shift as an off-axis frustum, and
  a cover crop for any window shape (the film and the still use `object-fit: cover`, the same crop).
- The live scene is the same GLB, the same HDRI turned so its sun sits at the master azimuth (292°), and the same
  sun lamp. Textured materials are box-projected in world space as in Blender.
- At the handoff the canvas shows the Cycles frame, projected from the entrance camera; a depth test against the
  per-pixel entrance distance keeps it only on surfaces it really saw; its weight relaxes to the live scene as the
  view leaves the entrance pose (by 6 m or 35°), and the frame's borders are feathered.
- Everything is preloaded before the film plays; control starts at the handoff. Skip (button, Escape, Enter,
  Space), reduced motion (no film, the still and then the scene), fallback (no WebGL or a failed load: the still),
  arrow keys / WASD and drag to look.
