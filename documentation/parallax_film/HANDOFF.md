# From the film into the world: the Gateway and the handoff

The opening film ends on the arrival canopy (shot S25). The interactive experience begins from that same frame, from
the same camera, in a reconstruction of the same place, so that the visitor's own view takes over without a cut.

## 1. The camera, measured from the film's last frame

The perspective of the final frame (`reference/12_arrival_canopy.jpg`) gives a consistent camera:

| Measure | Value | How |
|---|---|---|
| Horizon | image centre line (y ≈ 545 of 1080) | the far path edges converge there; the distant pavilion's base sits just below it |
| Pitch, roll | level, none | horizontal slab joints and a centred horizon |
| Eye height | 1.6 m above the paving | the scale everything else follows |
| Field of view | 46.1° vertical (24 mm on full frame) | the paving slabs and the canopy depth read as ~1.9 m modules |
| Canopy underside | 4.0 m above the ground | the soffit's back edge (y 330) at the opening, independent of the lens |
| Opening | 8.5 m wide, ~14.5 m ahead | wall ends at x 655 and 1410 on the floor line |
| Walls | both splayed toward the camera (a funnel) | their floor lines recede to the opening |

## 2. The Gateway (`site/src/gateway.ts`)

Built in that camera's own frame (X right, Y up, D forward, metres) and placed in the master plan at plan
(a 141, s −238.5), facing +a, so that the opening frames the existing arrival garden and, beyond it, the lit glass
gallery: the same composition as the film's pavilion seen through the canopy.

- Limestone wall (left) and pier (right), splayed as measured; a 0.5 m concrete canopy, underside 4.0 m.
- Large paving slabs, a reflecting pool to the right in a granite coping, lawn and a bronze bollard to the left.
- Uplights every 1.9 m in grass strips at the wall bases, a warm cove line where soffit meets wall, and **PARALLAX** cut
  into the pier where the film shows its lettering.
- Light is analytic, not baked: the sky light (the far-field environment) is dimmed under the canopy; a shader term
  adds the uplights' scalloped washes (computed from each fragment's position along its wall, so the scallops always
  sit over their fittings), the cove glow on soffit and walls, the bollard, and a little warm bounce.
- The older garden ground, stones and the far-field panorama's own ground are cut away inside the gateway's footprint
  (in their shaders), and walking ignores them there, so nothing pokes through the new paving.

Accuracy, from the film camera (1920 × 1080): wall end, pier edge, opening top, canopy edge, wall bases and pool edge
fall within about 10–15 px of the film frame. The materials and light are close in character but not identical (§4).

## 3. The handoff (`site/src/handoff.ts`)

1. While the film plays, the world loads behind it; the handoff pass is compiled once, out of sight.
2. When the film ends (or is skipped), the visitor is placed at the film camera. For the next few seconds the live
   scene is rendered into a target with depth; a full-screen pass rebuilds every pixel's world position from the
   depth, projects it into the film camera and samples the film's last frame (`film/handoff.jpg`) there.
3. At the film camera the two images coincide: measured in the browser, the first live frame differs from the film's
   last frame by **4.4 / 255** on average (encoding and resampling noise). The video element is removed only after the
   canvas holds that picture.
4. The camera carries on the film's slow dolly (0.17 m/s, easing to rest over 6 s). Because the film's pixels are
   re-projected onto the geometry, they stay attached to the walls, canopy and floor as the camera moves, while the
   blend eases from film to live over about 4.5 s. Any key or click hurries it.
5. The quotation, which appeared over the film's last shot, stays for the first seconds of the live view and fades.
6. With sound on, the garden ambience loop starts on the film's last sample (Web Audio, gapless), continuing the
   film's soundscape.

Skip: from anywhere in the film, the video dissolves (0.9 s) onto the arrival frame, which is already the live view
underneath, then the same handoff runs, shorter.

Screens that are not 16:9: the film is shown whole (letterboxed or pillarboxed) and the live camera keeps the film's
horizontal field, so the film's frame maps onto the same part of the screen; outside it, the live view is already there
and the film's edge is feathered into it.

## 4. Known differences (honest)

- **Sky and hour.** The film ends at sunset (pink sky, golden light); the live world is at blue hour with a cloudy sky
  and a lit city. Through the opening this change is the most visible part of the blend.
- **Materials.** The film's limestone is finer and more banded; the live paving is flatter; the film has more grass and
  planting in the foreground.
- **Beyond the opening.** The film shows a single low glass pavilion; the live view shows the existing garden, trees and
  the glass gallery further away.
- Verified in headless Chromium with software WebGL only. On a real GPU the image is the same but the timing will be
  smoother (the blend runs in real time).
