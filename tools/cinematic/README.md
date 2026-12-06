# PARALLAX opening film: offline pipeline

16.0 s, 24 fps, 384 frames, 1920x1080. Imagination → Sketch → Geometry → Material → Reality.
Everything here is rendered offline (Blender Cycles as a Python module, numpy, ffmpeg). The site only plays
the encoded files in `app/public/media/intro/`.

| Shot | Frames | Time | Content |
|---|---|---|---|
| A  | 0–95    | 0–4 s   | Darkness; a low warm desk lamp comes up on a macro of a graphite point drawing the first grid lines on tracing paper |
| B1 | 96–143  | 4–6 s   | Overhead: the T08 floor plan being drawn (lift-core walls), accelerated; cut lands mid-stroke from A |
| B2 | 144–191 | 6–8 s   | Extreme close-up: wall lines crossing at a core corner, with overshoots |
| B3 | 192–239 | 8–10 s  | Oblique: the perspective sketch of the tower (generated from the GLB through camera C) gets its last floor lines |
| C  | 240–359 | 10–15 s | Same camera C throughout: sketch → clean linework → clay → material study → dusk render; spatial reveal masks, plan and elevation sheets passing in front with parallax |
| H  | 360–383 | 15–16 s | Push in, defocus, exposure falls to a uniform `#0e0d0c`; frames 378–383 are identical |

No hand is modelled. Every drawing shot is framed so only the graphite point and the end of the sharpened
cone (at most the start of the lacquered hexagon) are in frame; the pencil enters from a frame edge at a
writing angle (54–57° elevation) with tremor, lean and pressure variation, and lifts between strokes.

## Pipeline

```
decode_glb.mjs      repo GLB (meshopt) -> plain GLB          $PX_CINE_TMP/glb/T08.glb ...
fetch_assets.py     ambientCG paper maps + Poly Haven HDRI   $PX_CINE_TMP/tex/, $PX_HDRI
tower_lines.py      T08 through camera C -> visible edges    $PX_CINE_TMP/lines/tower_lines.json
strokes.py          hand-drawn strokes (x, y, t, pressure)   $PX_CINE_TMP/strokes/*.json
raster.py           per-shot graphite time/coverage maps     $PX_CINE_TMP/maps/<shot>_*.png
render_paper.py     Cycles: shots A, B1, B2, B3 + still S0   $PX_CINE_TMP/frames/<shot>/f_####.png, stages/sketch.png
render_tower.py     Cycles: camera-C stills                  $PX_CINE_TMP/stages/{masks,clay,material,dusk_off,dusk_on}.png
compose.py          grade, sequence C composite, handoff     $PX_CINE_TMP/final/f_####.png
sound.py            soundtrack from the stroke timeline      $PX_CINE_TMP/audio/intro.wav
encode.py           mp4 / webm / timeline json / stills      app/public/media/intro/, documentation/screenshots/phase-1-3/
```

One timeline drives everything: each stroke sample `(x, y, t, p)` from `strokes.py` sets when the graphite
appears (raster maps → paper shader, which shows a stroke layer where `stroke time <= now`), where the pencil
point is (render_paper.py), and how loud / bright the graphite sound is (sound.py). Line, point and sound
are therefore in exact sync, and the line that is being drawn when A cuts to B1 continues in B1.

### Environment

```
export PX_CINE_TMP=/path/to/scratch/cine         # all intermediates (several GB of frames); never the repo
export PX_HDRI=/path/to/industrial_sunset_puresky_8k.hdr
export PX_THREADS=3                               # Cycles threads (leave a core free)
PY=/path/to/python-with-bpy                       # Blender 5.x as a Python module (pip install bpy), + numpy, pillow
```

`compose.py` also honours `PX_STAGES` (read camera-C stills from another folder, e.g. a low-res test set)
and `PX_FINAL` (write frames elsewhere).

### From scratch

```
# 1. decode the repo's meshopt-compressed towers (Blender cannot read EXT_meshopt_compression)
mkdir -p /tmp/gt && cd /tmp/gt && npm i @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer
cp $REPO/tools/cinematic/decode_glb.mjs /tmp/gt/
for t in T08 T07 T12 T10 T05; do node decode_glb.mjs $REPO/app/public/models/downtown/${t}_near.glb $PX_CINE_TMP/glb/$t.glb; done

cd $REPO/tools/cinematic
$PY fetch_assets.py
$PY tower_lines.py
$PY strokes.py
$PY raster.py                      # A,B1,B2,B3,S0 (or e.g. "raster.py B2")
$PY render_paper.py -- A  --res 1600x900 --samples 16
$PY render_paper.py -- B1 --res 1600x900 --samples 16
$PY render_paper.py -- B2 --res 1600x900 --samples 16
$PY render_paper.py -- B3 --res 1600x900 --samples 16
$PY render_paper.py -- S0 --samples 64            # frontal sketch + blank sheet stills for C (2304x1296)
$PY render_tower.py -- all                        # masks, clay, material, dusk_off, dusk_on (2304x1296)
$PY compose.py
$PY sound.py
$PY encode.py
```

### Re-rendering one shot

* Change a line: edit `strokes.py` (`plan_drawing()` phases A / PRE / B1 / B2, `sketch_drawing()` PRE / B3 / POST),
  run `strokes.py`, `raster.py <shot>`, then re-render that shot and re-run `compose.py --frames a:b`,
  `sound.py`, `encode.py` (stroke timing changes the sound too).
* Partial frames: `render_paper.py -- B2 --frames 10:20` (shot-local frames), quick look:
  `--pct 25 --samples 8 --step 6 --out /tmp/look`.
* Camera, pencil and lamp of each shot are the `SHOTS` table at the top of `render_paper.py`
  (camera az/el/distance/lens/f-stop/push, spring-follow time constant and lead, pencil angles, lamp aim).
* A camera-C stage only: `render_tower.py -- dusk_on` (or clay, material, dusk_off, masks); then `compose.py --frames 240:384`.
* Sequence C timing (mask fronts, sheet depths, camera travel, handoff) is in `compose.py`
  (`c_composite`, `travel`, `sheets_layer`, `c_frame`), all 2D, no re-render needed.

## Settings

Paper shots (render_paper.py): Cycles CPU, 16 spp + adaptive (threshold 0.03), OIDN denoiser, max 4 bounces,
motion blur (shutter 0.5 frame), AgX view, 16-bit PNG, rendered at **1600x900** and upscaled to 1920x1080 in
`compose.py` (Lanczos-like bilinear + light unsharp mask). A full-resolution frame costs about twice as much
(~34 s vs ~18 s per frame on 3 threads), which would not fit the render budget.

* Scene in sheet millimetres (x 0.001 m). Tracing paper: ambientCG Paper003 colour (90 mm tile, low contrast,
  warm multiply) + Paper001 colour fibres and normal (18 mm tile, strength 0.45). Graphite: Principled, base 0.028,
  metallic 0.1, roughness 0.55, specular 0.32 (dark grey with a slight sheen, not ink black).
* Pencil (procedural): rounded hexagon 7 mm across flats, cone half-angle 10.5°, scalloped lacquer edge,
  cedar wood with blade facets, lead radius 1 mm, tip rounding 0.28 mm.
* Lamp: one spot, 34° cone, 420 mm from the action, azimuth 125° / elevation 17° in the sheet frame,
  colour (1.0, 0.83, 0.64), radius 22 mm. In A the lamp energy ramps up from black and its aim slides onto the point.
* Cameras: macro lenses 50–100 mm at f/8–f/11 (shallow but readable depth of field at these distances),
  critically damped spring follow of the pencil tip (operator feel), focus pulled to the tip every frame.

| Shot | Camera | Pencil | Notes |
|---|---|---|---|
| A  | az −138°, el 30°, 60 mm, 100 mm f/9, push-in 10 % | az −28°, el 56° | lamp reveal; 0.55 s of black before the first touch |
| B1 | az −90°, el 78°, 74 mm, 50 mm f/8 | az −42°, el 57° | 8 strokes at 72 mm/s (accelerated) |
| B2 | az −150°, el 32°, 58 mm, 100 mm f/11 | az −32°, el 54° | the crossing is drawn with overshoots, three graphite layers keep the crossing honest |
| B3 | az −100°, el 36°, 92 mm, 70 mm f/8 | az −38°, el 55° | last 10 floor lines of the perspective |
| S0 | orthographic, 192 mm wide | — | frontal sketch for C (64 spp), plus the same sheet with nothing drawn |

Camera C (render_tower.py / tower_scene.py): location (−80, −415, 20) m, aimed at (−8, 0), 33 mm on a 36 mm
sensor, shift (−0.09, 0.17), rendered with 1.2x overscan (2304x1296) so compose can push in.
Hero: **T08 "Twisted Plates"** (200 m); context T07, T12, T10, T05; procedural quay, water, low-rise and
promenade lamps. Dusk: Poly Haven *Industrial Sunset (Pure Sky)*, rotation −149.5° (sun just beyond the left
frame edge), strength 0.32; curtain wall = Fresnel glass over procedural interiors (per-floor tenancy,
per-room level, ceiling glow, mullions). Samples: masks 16, clay 96, material 128, dusk 160 (+OIDN).

Grade (compose.py): soft S-curve, warm highlights / cool shadows, vignette, toe lift 0.012, luminance grain
(mid-tones), all in display space after AgX.

Sound (sound.py): 48 kHz stereo, numpy only. Graphite = two bands of noise (1.2–3 kHz, 3–9 kHz) with a
granular paper-tooth modulation, level ∝ speed^0.6 × pressure, brightness ∝ speed, touch-down ticks, silent
while lifted; soft paper movement at 4, 6, 8 and 10 s; from 9.6 s a restrained low tone (55 Hz root, fifth and
octave joining later, filtered room noise) fading to digital silence at 16.0 s. No music, impacts, whooshes or voice.

Encode (encode.py): H.264 High, yuv420p BT.709 limited range (tagged), `-tune film`, GOP 48, `+faststart`,
AAC 160 kb/s. CRF starts at 20 and is raised by 1 while the file is over budget: with the film grain the
1080p file is 14.5 MiB at CRF 20, so the shipped file is CRF 21 (10.9 MiB); 720p CRF 21 (3.8 MiB). VP9 CRF 31
two-pass + Opus 128 kb/s (2.1 MiB). The flat tail (frames 378–383) is written as the YUV code nearest to
`#0e0d0c` (Y 28 / Cb 127 / Cr 128, which decodes to RGB 14, 14, 12; 8-bit 4:2:0 cannot hold 14, 13, 12 exactly) and
starts on a keyframe, so the last six decoded frames are bit-identical in all three files.

## Measured timings

Measured on the 4-core build container with `PX_THREADS=3` (Cycles CPU + OIDN). During the paper renders another
job's headless browser was using about two cores as well, so these are pessimistic.

| Step | Settings | Time |
|---|---|---|
| A  (96 frames)  | 1600x900, 16 spp, motion blur | 2440 s (25.4 s/frame) |
| B1 (48 frames)  | 1600x900, 16 spp | 1033 s (21.5 s/frame) |
| B2 (48 frames)  | 1600x900, 16 spp | 1125 s (23.4 s/frame) |
| B3 (48 frames)  | 1600x900, 16 spp | 1048 s (21.8 s/frame) |
| S0 still + blank sheet | 2304x1296, 64 spp, orthographic | 169 s |
| masks / clay / material | 2304x1296, 16 / 96 / 128 spp | 5 s / 27 s / 72 s |
| dusk_off / dusk_on | 2304x1296, 160 spp, 8k HDRI | 194 s / 191 s |
| compose.py, sequence C + handoff (144 frames) | numpy, 1 core | 382 s (2.7 s/frame) |
| compose.py, paper shots (240 frames) | numpy, 1 core | about 1 s/frame |
| sound.py | numpy | 2 s |

Total Cycles time for the final film: about 1 h 45 min (the first B2 pass, rejected because its depth of field
was too shallow to read the crossing, cost another 20 min). A 1920x1080 paper frame would cost about
2x, which is why the paper shots are rendered at 1600x900 and upscaled.

## Replacing shot A with a filmed hand clip

Shot A is the only shot where a real hand would add something, and it is isolated on purpose:

1. Film 4.0 s (or longer and trim) at 24 fps, 1/48 s shutter, macro (90–105 mm, f/8–f/11), tracing paper over a
   dark desk, one warm practical (~3200 K) low from the upper left, 17° above the paper, at about 125° to the
   line direction; start with the lamp off or below the frame so the clip opens in darkness.
2. Draw the same two lines as `plan_drawing()` phase A at 1:500: the horizontal grid line y = 16 mm from
   x = −22 to x = 4.5 (starting at 0.55 s), then the vertical x = 0 from y = 24 downward (starting at 2.95 s and
   still moving at the 4.0 s cut). B1 continues exactly these two lines, so position and timing must match.
   If the filmed timing differs, change phase A in `strokes.py` to the measured times instead and re-run
   `strokes.py`, `raster.py B1 B2`, re-render B1/B2 (their sheets contain A's lines) and `sound.py`.
3. Export the clip as `$PX_CINE_TMP/frames/A/f_0000.png … f_0095.png` (1600x900 or 1920x1080, sRGB PNG).
   `compose.py --frames 0:96` grades it like the CG shots (keep the fade-from-black in `paper_frame()` or
   remove it if the clip already opens in black).
4. Sound: keep the synthesised phase-A graphite (it follows the stroke timing) or replace the first 4 s of
   `intro.wav` with the location sound, then run `encode.py`.

## Third-party assets (all CC0)

| Asset | Author | Licence | Source |
|---|---|---|---|
| Paper003 (colour map, 2K JPG) | ambientCG (Lennart Demes) | CC0 1.0 | https://ambientcg.com/get?file=Paper003_2K-JPG.zip |
| Paper001 (colour + NormalGL, 2K JPG) | ambientCG (Lennart Demes) | CC0 1.0 | https://ambientcg.com/get?file=Paper001_2K-JPG.zip |
| Industrial Sunset (Pure Sky), 8k HDR | Poly Haven: Sergej Majboroda (photography), Jarod Guest (sky edit) | CC0 1.0 | https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/8k/industrial_sunset_puresky_8k.hdr |

Everything else (towers, pencil, paper shader, strokes, sound) comes from this repository or is generated
by these scripts. The towers are the repository's own `app/public/models/downtown/*_near.glb`.
