# PARALLAX — Phase 1.3 Production Document

*Imagination → Sketch → Geometry → Material → Reality*

This document records how the Phase 1.3 opening and world were made: the storyboard, the two pipelines (offline film
and real-time scene), the particle system, the sketch-to-reality engine, the atmosphere, the materials, the asset
workflow, the camera choreography, licensing, and what is still missing. Measurements and verification are in
`PHASE_1_3_TEST_REPORT.md`. The design intent is in `DESIGN_BIBLE.md` Part V.

---

## 1. Storyboard (about 36 s, skippable at any moment)

| # | Time | Medium | What the visitor sees | Sound |
|---|---|---|---|---|
| A | 0–4 s | Film (Cycles) | Darkness. A low warm desk lamp comes up on tracing paper; a graphite point touches down and draws the first grid lines | Room tone, then the graphite of the first line |
| B | 4–10 s | Film | Three 2-second shots: the tower's floor plan drawn overhead (accelerated); an extreme close-up of two wall lines crossing at a core corner, with overshoots; an oblique view of the perspective sketch getting its last floor lines | Graphite strokes in sync with every line (same timeline) |
| C | 10–16 s | Film | One locked camera: the sketch becomes clean linework, then clay, then a material study, then the tower at dusk with the city around it. Plan and elevation sheets pass in front at different depths (parallax). The image pushes in, defocuses and falls to a uniform `#0e0d0c` | Paper movement, a low swell |
| D | 16–21 s | Real time | On the same dark: **P A R A L L A X** and, beneath it, *Architecture is not meant to grab our attention but to seduce our emotions.* | Silence, a breath of dust |
| E | 21–26.5 s | Real time | The letters fragment left to right into graphite dust; the dust drifts past the visitor, then travels to the city's own edges and draws the skyline, the ridges and the boulevard | Dust (filtered noise) rising and settling |
| F | 26–36.5 s | Real time | The drawing becomes real: a wavefront spreads from the boulevard to the horizon (white model, then materials, then light); the sky rises out of the dark; held on a wide view (sky about 45 % of the frame), the camera descends to eye level at the head of the boulevard, where the walk begins | The evening ambience fades in |

The film (A–C) is a video file; D–F are rendered live in the same Three.js scene the visitor then walks through. The
handoff from film to scene is invisible: the film's last frames are the exact colour the real-time scene starts from.

**No hand is shown.** The directive forbids a procedural hand. A realistic hand could not be filmed, licensed or
rendered here (§9.1), so every drawing shot is framed on the graphite point and the end of the pencil cone. The
pencil enters from a frame edge at a writing angle (54–57°), with tremor, lean, pressure variation and lifts between
strokes. §9.2 gives the specification for filming a real hand to replace shots A and B.

## 2. Hybrid pipeline

```
                 OFFLINE (tools/cinematic, Blender 5.x as a Python module, Cycles CPU, numpy, ffmpeg)
  repo GLB (T08 tower) ─► visible edges through camera C ─► stroke timeline (x, y, t, pressure)
                                                                │
                      ┌─────────────────────────────────────────┼──────────────────────┐
                      ▼                                         ▼                      ▼
            graphite coverage/time maps            Cycles paper shots A, B1–B3   soundtrack (sound.py)
                      │                             Cycles camera-C stages:
                      └──────────────► compose.py ◄─ masks, clay, material, dusk
                                           │
                                     encode.py ─► app/public/media/intro/intro_1080.{webm,mp4}, intro_720.mp4,
                                                  intro_timeline.json, film stills

                 REAL TIME (app/src, Three.js WebGL 2)
  ui/Film.ts (HTML <video>) ─► camera/Intro.ts (timeline D–F) ─► fx/ParticleField.ts + fx/EdgeCapture.ts
                                                                ─► fx/Materialize.ts (reveal layer, sketch engine)
                                                                ─► lighting/TimeOfDay.ts (photographed sky, dark)
```

One stroke timeline drives the film: each sample `(x, y, t, p)` decides when graphite appears on the paper, where
the pencil point is, and how loud and bright the graphite sound is. Line, point and sound therefore stay in sync, and
the line being drawn when A cuts to B1 continues in B1. Full instructions, settings and per-shot tables are in
`tools/cinematic/README.md`.

**Film as rendered.** 16.0 s, 24 fps, 384 frames, 1920 × 1080. Paper shots A and B rendered in Cycles at
1600 × 900 (16 samples, adaptive, OIDN denoiser, motion blur) and upscaled with a light sharpen; camera-C stages at
2304 × 1296 (up to 160 samples) and composed in 2D. Shipped Cycles time about 1 h 45 min on three CPU threads.
The 1080p H.264 file is CRF 21 (CRF 20 exceeded the 14 MB budget). The last six frames are identical and decode to
RGB (14, 14, 12), the nearest 8-bit 4:2:0 value to the scene's handoff colour `#0e0d0c`.

**Honest assessment of the film.** The macro shots (A, B) read as plausible photography in stills: warm lamp, real
depth of field and motion blur, graphite grain from the paper tooth, a correct pencil shadow. Still synthetic: the
graphite cone has no wear facets, the wood is too clean, the paper is slightly flat; B2 is soft. Sequence C reads as
competent architectural visualisation rather than photography: the low-rise context is procedural with block-pattern
lit windows, and C is a 2D push on stills rather than a true camera move.

**Film delivery.** The page picks `intro_720.mp4` on the low tier and on small screens; otherwise VP9 WebM with an
H.264 MP4 fallback. The video plays with sound only when the visitor chose sound on the entry screen; if the browser
refuses audible autoplay it plays muted (the choice was a user gesture, so this is rare). While the film is on
screen the 3D scene is not drawn, which gives the GPU its time to finish warming up. If the film is missing, slow to
load (9 s budget) or fails, the opening starts at D, so the experience never depends on the video.

## 3. The particle system (`fx/ParticleField.ts`, `fx/EdgeCapture.ts`)

**Design.** One `Points` object of 140 000 (high tier), 90 000 (medium) or 42 000 (low) particles. Every particle has
two homes, set once: a point inside the letters (`aText`), and a point on an edge of the city as seen from the wide
view (`aTarget`). It also has a random seed (`aSeed`). All motion is computed in the vertex shader from a handful of
uniforms, so the CPU cost per frame is a few uniform writes.

**Letter homes.** The title and statement are drawn into a 2048×768 canvas (Jost 300 with manual tracking for the
title, Cormorant Garamond italic for the statement, the site's self-hosted fonts). Pixels with ink are sampled
deterministically, with sub-pixel jitter. A matching type plane shows the crisp text while the dust is still invisible; it dissolves with the same
per-letter stagger as the particles, so the hand-over from text to dust cannot be seen.

**City homes.** `captureEdges` renders the city once from the wide view into a float render target that stores each
pixel's world position. Silhouettes (relative depth jumps), creases (normal changes, normals rebuilt from neighbouring
positions) and the skyline against the sky are found on the CPU. A deterministic sample of those edge pixels, with
sub-pixel interpolation, becomes the particles' targets. The dust therefore draws exactly the architecture, ridges and
skyline the visitor is about to see, from the camera they will see it from. Creases between two near-horizontal
surfaces (ground facets) are rejected, so terrain triangulation is not drawn.

**The seven states**, all functions of time, so the sequence can be seeked for verification:

| State | Uniforms | Behaviour |
|---|---|---|
| 1. Organised typography | `uDis 0` | Particles sit on the letters, faint, under the crisp type plane |
| 2. Fragmentation | `uDis` 0 → 0.4 | The letters break up left to right, word by word (order from each particle's x position plus a little noise) |
| 3. Atmospheric dispersion | `uDis` 0.4 → 1 | Fragments drift outward on a smooth flow field, biased along the camera's forward vector so the dust flows past the visitor; particles within 2–14 m of the eye fade |
| 4. Abstract movement | `uDis 1`, `uForm ≈ 0.2` | The visitor is surrounded by slow graphite dust |
| 5. Edge formation | `uForm` 0.2 → 0.85 | Each particle travels to its edge point, with a swirl that dies away as it arrives (smootherstep, no overshoot) |
| 6. Reconstruction | `uForm → 1` | The dust draws the city's lines |
| 7. Materialisation | wavefront (`uRevR`, `uRevW`) | Where the wavefront passes, the particles give way to the surfaces they drew |

Look: fine graphite dust, 1–2.5 px soft points, warm grey, additive at low intensity; no colour, no confetti.

**Reuse.** `setType()` and `setTargets()` accept any text and any point set, so the same field can turn a project
title into its building, or a district name into its skyline, in later phases.

## 4. The sketch-to-reality engine (`fx/Materialize.ts`)

**Reveal layer.** Every patchable material in the scene (standard, physical, basic, Lambert, Phong, line and point
materials, and the custom shader materials through a depth-reconstructed world position) is extended through
`onBeforeCompile` with one shared block. The block computes a progress value `p` per fragment from two sources:

- the opening's **wavefront** (centre, radius, band width), and
- up to eight **materialisation volumes**, one per registered building, each with its own state `M`.

For a fragment, `p` moves the surface through the stages:

| M | Stage | What is drawn |
|---|---|---|
| 0 – 0.3 | Sketch | The building's surfaces are absent. Its edges are drawn as graphite lines (`SketchLines`: feature edges at 28°, short segments dropped, at most 40 000 segments, construction overshoots past corners, pressure varying along each stroke). The pencil reaches lower and structural lines first |
| 0.3 – 0.55 | White model | Surfaces arrive as an untextured clay model: dithered coverage (interleaved gradient noise) rising floor by floor, with a faint floor and mullion grid |
| 0.55 – 0.85 | Materialising | Real materials blend in over the clay; lines fade out |
| 0.85 – 1 | Real | Full materials, then the emissive light (interiors, fittings) comes on last |

Materials with alpha testing (leaves) skip the clay stage. Objects flagged `userData.noReveal` (sky dome, stars) are
never hidden. The program cache key gets a `|px-reveal` suffix so patched and unpatched programs never mix.

**Controller (data-driven).** Buildings register with `materialize.register(id, root, parent, options)`:

| Option | Javits | Meaning |
|---|---|---|
| `far` | 185 m | Beyond this distance the building is a drawing |
| `near` | 38 m | Within this distance it is fully real |
| `latch` | true | **Departure latch**: once real, it stays real when the visitor walks away |
| `hysteresis` | 30 m (default) | For unlatched buildings, the extra distance before it starts returning to the drawing, so standing at a threshold never flickers |
| `rate` | 0.28 /s | Fastest change of M, so a fly-in still shows every stage |
| `floor` | 0 (default) | The state shown from far away |

`update(dt, eye)` drives every building from the visitor's distance to its bounding box. `force(id, m)` holds a state
(verification); `reset()` returns every building to its drawing (used by **replay**). During the opening the
controller is paused and each drawing is gated by the wavefront, so no lines appear before the dust has drawn them.
The engine knows nothing about how a building was loaded: it receives a finished `Object3D`, which keeps it separate
from asset loading. A new building needs one line of registration.

Javits is the first building to use it. Its geometry is the Phase 1.2 reconstruction, unchanged.

## 5. Atmosphere: the suspended evening

- **Sky.** A photographed sky: Poly Haven *Industrial Sunset (Pure Sky)*, CC0. The 8k HDR is cropped to elevations
  −10° to +90°, tone-encoded (Reinhard, gamma 1/2.2) into an 8k JPEG (1.2 MB, high tier) and a 4k JPEG (0.35 MB,
  medium and low), and decoded in the sky dome's shader (`tools/assets/encode_sky.py`). The same asset's 1k HDR
  lights the scene (image-based lighting), so the clouds and the light agree.
- **Grade.** The dome shader grades the photograph: exposure 0.62, saturation 1.3, split toning (cool shadows, warm
  highlights), extra warmth toward the sun, a cooler zenith, contrast 1.16, and a haze blend at the horizon that
  matches the fog.
- **Sun.** Held between 3.0° and 4.2° above the horizon (`DUSK_JOURNEY`) along the whole walk: a permanent sunset,
  brighter than the Phase 1.2 blue hour. Downtown is at 3.4°, the hills at 3.8°.
- **Fog.** Directional: warmer and denser toward the sun, cooler away from it (patched into Three.js's fog chunks).
- **Composition.** The walking field of view is 55–66° (adaptive to aspect). The opening's wide view uses 44° to give
  the skyline presence and opens to the walking FOV during the descent. Its horizon is placed so the sky takes about
  45 % of the frame.

## 6. Materials

| Material | Phase 1.3 change |
|---|---|
| Cast concrete (Salk-like) | Photographic albedo (ambientCG Concrete006) with its contrast reduced to 35 % toward its own mean: the scan's stains, larger than its 1.5 m tile, repeated as blotches on long walls. Normal map at 45 %, a warm tint so shaded faces do not turn icy under the blue sky, and only 40 % of the baked per-vertex ambient occlusion (at full strength it showed the triangulation as stains). Formwork joints and tie holes stay geometry |
| Paving | Travertine slabs, 1.5 × 0.75 m in running bond with 6–8 mm anti-aliased joints; roughness rises in the joints |
| Glass | Interior-mapped curtain wall (rooms, ceilings, fittings) and clear glazing with Fresnel reflection of the photographed sky |
| Water | Planar reflection, now reflecting the clouds and the low sun |
| City fabric | Darker "quiet" variants (×0.62, warm) for the ordinary city, basalt parapets, dark steel rooftop plant, so the projects read first |
| Vegetation | Unchanged CC0 Poly Haven trees with LOD and impostors |
| People | Still removed (§9.3) |

## 7. Asset workflow

1. Find a source on an open host that the build environment can reach (Poly Haven, ambientCG). Read its licence
   page; only CC0 is accepted for files committed to the repository.
2. Download with the scripts in `tools/assets/` or `tools/cinematic/fetch_assets.py` (scratch space, never the
   repository), then derive the web file (resize, encode, compress).
3. Register the committed file in `ASSET_REGISTER.md` with source, authors, licence, size and use.
4. Intermediates (frames, HDRs above 1k, downloaded archives) stay outside the repository.

## 8. Camera choreography

- **Wide view (D–F).** Position (38, 46, 52), looking toward (−190, 52, −1200), FOV 44°. A slow 5 m push through
  the dust while it travels.
- **Descent (F, from +14 s).** One centripetal Catmull-Rom curve from the wide view to the walking hand-off pose,
  sampled by arc length, eased with a quintic (zero velocity and acceleration at both ends). Orientation slerps from
  the wide view to the walking orientation; the FOV eases to the walking value. Every value is a function of time, so
  the opening is frame-rate independent and seekable.
- **Walk.** Unchanged from Phase 1.2: route-following with a critically damped spring, no head bob, look offsets that
  return only while moving.
- **Flights** (PROJECTS / DOWNTOWN / RESIDENTIAL / MUSEUM). 3–6 s, planned over the obstacle height field,
  interruptible with Escape or by choosing another destination. A cut in reduced motion.
- **Reduced motion.** The title over the dark, then a quiet cut through darkness to the walk: no dust flight, no
  descent, no film.

## 9. Limitations and outstanding requirements

### 9.1 Why there is no hand

| Route | Result |
|---|---|
| Procedural hand | Forbidden by the directive |
| Film a real hand | Requires a camera, a desk, the architect's hand and time on set: not possible from this environment |
| Licensed stock footage | The free stock hosts (Pexels, Pixabay, Mixkit) are blocked by the environment's network policy. Their licences also forbid redistributing the file as such, which a public repository would do. Paid libraries need a purchase, which was not authorised |
| Rendered realistic hand | Needs a scanned, rigged hand asset under a redistributable licence and hand-keyed animation. None is available on the reachable CC0 hosts |

**Chosen alternative:** macro shots of the graphite point and the pencil cone, framed so the absence of a hand reads
as a choice. The pipeline accepts a real clip later: replace shots A–B in `compose.py`, or play a separately
filmed clip before the film.

### 9.2 Specification for filming the hand (to replace A and B)

- **Shots:** A, first line, 4 s macro; B1, plan drawn from above, 2 s; B2, extreme close-up of a line crossing, 2 s;
  B3, oblique view of a perspective sketch, 2 s. Matching the current framing tables in `tools/cinematic/README.md`
  keeps the cut to C.
- **Camera:** 4K (3840 × 2160) at 24 or 25 fps, 180° shutter, 10-bit log if available. 90–100 mm macro at f/5.6–f/8.
  Locked off or on a slider; no handheld.
- **Light:** one warm practical (about 3000 K) low from the upper left, with a black flag opposite, on a dark
  background. The room is otherwise dark. Expose so the paper sits at about 70 % IRE.
- **Material:** 25 gsm tracing paper over a dark board; a hexagonal HB or 2B pencil sharpened with a blade; no
  jewellery or watch.
- **Sound:** a contact or cardioid microphone 15–20 cm from the point, at 48 kHz / 24-bit, recorded together with
  the picture. No music.
- **Rights:** the person filmed signs a release for web use; the drawings shown are new and not client work.

### 9.3 Other open items

1. **People:** removed. They need a realistic source the owner approves (a CC0 MakeHuman-based set or a paid scanned
   library). The engine already supports instanced figures.
2. **Reference images:** the two-skyscraper reference and the GIFs mentioned in the directive were not attached to
   this session, so they were not compared. The brightness target was set from the directive's words ("brighter
   than the dark reference").
3. **Downtown infill façades** are still procedural (regular grids); the twelve Blender towers carry the skyline.
4. **Performance** was measured only with software rendering (SwiftShader); real GPUs are unverified.
5. **Owner narration** is not written or invented; the audio slot stays empty.

## 10. Licensing summary

| Item | Licence | Where recorded |
|---|---|---|
| Industrial Sunset (Pure Sky): sky JPEGs and 1k HDR | CC0 1.0 (Poly Haven; Sergej Majboroda, Jarod Guest) | `ASSET_REGISTER.md` §2.3 |
| Film paper maps (Paper001, Paper003) and 8k HDRI, used only offline | CC0 1.0 (ambientCG, Poly Haven) | `tools/cinematic/README.md` |
| Film frames, soundtrack | Rendered and synthesised in this repository from the project's own models | `ASSET_REGISTER.md` §2.3 |
| Fonts (Jost, Cormorant Garamond) | SIL OFL 1.1 | `ASSET_REGISTER.md` §2 |
| Concrete, travertine and other PBR sets; vegetation | CC0 1.0 | `ASSET_REGISTER.md` §2.2 |

Nothing proprietary (portfolio drawings, photographs, reference images, Google Earth data) is in the repository or
the film. Nothing was purchased.
