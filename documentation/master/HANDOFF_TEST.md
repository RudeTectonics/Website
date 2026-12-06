# Proof of concept: continuity and handoff test report

Date: December 2026. Environment: the Claude Code cloud container (4 vCPU, no GPU); headless Chromium with
software WebGL (SwiftShader), 1280 × 720 at device pixel ratio 1 unless stated. **Not tested on a real GPU, a phone
or your Windows PC with the Radeon 880M** — that is the next check (§5).

Metrics (`tools/master/continuity_metrics.py`): **MAD** = mean absolute pixel difference on a 0–255 scale;
**edge corr.** = correlation of Sobel edge maps (geometry and silhouettes; 1.0 = identical); **shift** = the image
offset (search ±8 px) that best aligns the edges (0,0 = no jump). Reference: `final_frame.png`, the Cycles frame
the film ends on.

## 1. Inside the film: are the cuts really continuous?

| Transition | MAD between consecutive frames | Notes |
|---|---|---|
| Typical frame-to-frame step while the pencil draws | 0.37 | baseline |
| Sketchbook (Shot 07) → inside the drawing (Shot 08) | **0.00** | The first flat frame equals the last sketchbook frame; the rendering difference relaxes over 1.5 s. Geometric alignment of the page to the flat drawing: 0 px shift. A first version without this showed a visible pop in line weight (MAD 3.6); fixed. |
| Drawing complete → first transformation stage | 0.26 | grain eases in over 1 s |
| Last film frame vs `final_frame.png` (before encoding) | **0.00** | the grain settles to zero during the hold |
| Last decoded H.264 frame vs `final_frame.png` | 1.79 (edge corr. 0.999, shift 0,0) | compression only (CRF 22, 4:2:0) |

## 2. Handoff from film to interactive camera

| Test | Result |
|---|---|
| Canvas at the handoff vs `final_frame.png` | MAD 1.1–1.2, edge corr. 0.994–0.999, **shift 0,0** (the residual is the lab label and the walking hint drawn over it) |
| Video just before its end vs canvas just after the handoff (natural end, no skip) | MAD 2.2, edge corr. 0.986, **shift 0,0**: the residual is the last frames' fading grain and video compression; side by side the two are indistinguishable by eye |
| Portrait 390 × 844 vs the film's cover crop | MAD 1.4, edge corr. 0.978, shift 0,0 |
| Ultra-wide 1920 × 800 vs the film's cover crop | MAD 1.4, edge corr. 0.994, shift 0,0 |

## 3. The live real-time scene vs Cycles (the honest gap)

The live three.js scene alone (`?test=live`), at the entrance pose, against the Cycles frame:

| | MAD | Edge corr. |
|---|---|---|
| Whole frame | 18.1 | 0.44 (**shift 0,0**: the geometry and horizon coincide) |
| Ground | 5.8 | 0.67 |
| Architecture | 21.8 | 0.55 |
| Sky | 18.6 | 0.55 |
| Vegetation | 31.8 | 0.10 |
| Glass, water, distant city | 40–73 | ≈ 0.1 |

The geometry matches exactly; materials, foliage, glass, the distant city and soft light do not. This is why the
handoff starts on the Cycles frame and lets it go only as the visitor moves:

| Pose after the handoff | Weight of the Cycles frame |
|---|---|
| 1.5 m forward, 4° turn | 0.94 (still essentially the photograph, re-projected onto the surfaces it saw) |
| 4 m forward, 1 m right, 12° turn | 0.29 |
| 8 m forward, 2 m right, 30° turn | 0 (live scene only) |

Visible artefacts while it relaxes (`lab_move_*.jpg`): faint halos of tree edges projected onto the ground behind
them, and a soft double image of the wall's tree shadows at intermediate weights. The frame's borders are feathered,
so no seam appears where newly revealed live view meets the photograph (an early version had one; fixed).

## 4. Behaviour

| Check | Result |
|---|---|
| Everything preloaded before the film starts (scene, sky, plants, depth, frame, video `canplaythrough`) | yes; ready after 10–12 s in software WebGL on this machine |
| No control during the film | yes (keys and drag are ignored until the handoff) |
| Skip (button, Escape, Enter, Space) | yes; a skip mid-film fades the video over 0.6 s (that frame is not the handoff frame) |
| Natural end | the video is removed with no transition; the canvas already shows the same frame |
| Reduced motion (`prefers-reduced-motion`) | no film; straight to the interactive still; movement without easing |
| Fallback when the scene fails to load (GLB blocked) | the still image is shown with its alt text |
| Console errors | none in any run |
| While the film plays | the canvas is rendered once, not every frame, so the video has the GPU |
| Production build (`npm run build`) | unchanged; contains no lab files; `CNAME` copied |

## 5. Not verified yet

- Frame rate and memory on a real GPU, on the Radeon 880M, and on phones (software WebGL here says nothing about
  speed). Initial download: ≈ 7 MB of lab assets plus ≈ 4 MB of plants.
- Video autoplay policies on Safari/iOS (the film is muted, so autoplay should be allowed; a play button appears if
  it is refused — that path has not been exercised in a real browser).
- Sound: none exists yet, so audio controls are not part of this lab.
