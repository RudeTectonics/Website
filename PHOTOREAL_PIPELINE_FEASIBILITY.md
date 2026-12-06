# PARALLAX: Feasibility study for a hybrid photorealistic pipeline

**Status:** study only. Nothing in this document has been implemented. No website code was changed, nothing has
been bought and nothing was published. Development of the procedural real-time city is **suspended** (see
`PROJECT_STATUS.md`).
**Date:** December 2026. **Branch:** `claude/gracious-bell-8w3rmi`.

Prices and licence terms below come from web research done on the date above. Where a figure comes from a third
party rather than the vendor, the study says so. Each one must be checked again on the vendor's page before any
money is spent. Render-time figures are **estimates**: the first step of the proof of concept is to measure them.

---

## 0. Recommendation

**Use one pipeline: Blender Cycles on a rented cloud GPU, producing pre-rendered panoramas and connecting films,
shown through a Three.js viewer that is hosted as static files on GitHub Pages.**

1. **Assets.** Licensed, professionally made assets do most of the work:
   - Megascans via Fab for surfaces, vegetation and street furniture.
   - Poly Haven (CC0) and BlenderKit (royalty-free) as further libraries.
   - Optionally, one paid building or façade kit, only if you approve it.

   A Python script assembles them into the scene. The hero buildings are no longer generated as massing. Instead
   they are built from detailed, real-dimension modules: curtain-wall mullion profiles, spandrels, precast and
   board-formed concrete panels, bevelled edges and visible interiors. Materials are layered with weathering.
2. **Rendering.** Blender 5.x runs headless with Cycles and OptiX on a rented RTX 4090 or 5090 Linux machine, paid
   by the second (about $0.34–0.75 per hour). Claude Code runs directly on that machine and drives every step with
   scripts.
3. **Outputs:**
   - High-resolution panoramic "nodes" (16K × 8K equirectangular, tiled for the web), each with extra passes:
     depth, world position, line art and a white "clay" model.
   - Cinematic transition films between the nodes, whose first and last frames match the panoramas exactly.
   - A short hero film.
   - Optionally, a Gaussian splat of the plaza centre, for a small area of free movement.
4. **Web.** A Three.js viewer on GitHub Pages:
   - Panorama navigation, with transitions played as video.
   - The existing particle system and sketch-to-reality effect, driven by the pre-rendered passes instead of live
     geometry.
   - Splats rendered with Spark, an open-source library (MIT licence).

**Why this pipeline and not Unreal Engine 5 (UE5):**
- Cycles is a full path tracer, the quality standard for architectural stills.
- It runs headless on cheap Linux GPU rentals.
- It needs no licence, desktop session or 100 GB editor install.
- It reuses the Blender scripting and automation already in this repository.

UE5's strength is real-time interactivity. Delivering that to a static website would need pixel streaming, which
GitHub Pages cannot host, or pre-rendering, which removes the advantage. Section 4 compares the two in detail.

**The visual benchmark comes first.** No web work starts until you have approved a still image of the plaza
(section 11, phase P2).

---

## 1. How can production-quality architectural models be obtained without you modelling every building?

The audit found that the current models fail because they are **massing**: no mullion depth, reveals, soffits,
drips, bevels, interiors or weathering. Scripting was not the problem in itself; what the scripts produced was.
Production-quality models can be obtained in four ways. None of them requires you to model.

| Source | What it gives | Who does the work | Fits |
|---|---|---|---|
| **A. Assembly from a kit of detailed parts (recommended for the hero buildings)** | Curtain walls, precast and board-formed concrete, canopies and paving built from detailed modules at real dimensions: mullion profiles of about 50 × 150 mm, 3–6 mm bevels, tie holes, joints, sills. Interiors behind glass come from interior-mapping cards or simple lit rooms. Weathering masks are driven by curvature and ambient occlusion. | Claude Code writes the Blender scripts. You give design intent: references, sketches, key dimensions. | Glass towers, plaza pavilion, paving and planters |
| **B. Licensed library assets** | Megascans surfaces, plants and urban props; BlenderKit models and materials; Poly Haven HDRIs, textures and plants. See section 2. | Scripted download, placement and scattering | Vegetation, ground, furniture, lights, props |
| **C. Your existing project models** | Revit, Rhino or SketchUp exports of real designs | You export; scripts clean them up and apply materials | Later, real portfolio projects. They stay **private** and are never committed. Rendered images are published only with your authorisation. |
| **D. Purchased building models** (Evermotion, KitBash3D, CGTrader and similar) | Finished, detailed buildings | Purchase (needs your approval), then scripted import | Background and context buildings |

**Why option A can now work where the earlier scripts failed:**
- **Detail moves to the right scale.** Glass towers and concrete plazas are naturally repetitive and modular, which
  is exactly what scripts do well. The difference from Phases 1.2–1.3 is that every module now carries
  production-level detail, rendered with path tracing.
- **The renderer is offline.** Without a browser triangle budget, a curtain wall can have several million polygons.
- **Materials do the rest.** Scanned Megascans surfaces, layered with dirt, streaks and edge wear, replace tiling
  1K textures.

**Remaining risk:** a scripted design can still look generic. That is why the plan has a still-image approval gate
(P2) before anything else is built.

**Honesty constraint:** the plaza is a fictional visual study, not a project. Wherever it appears it must be
labelled as such, and must never be presented as completed architecture.

## 2. Can existing professional models be sourced from licensed asset libraries?

Yes, for everything except bespoke hero architecture.

| Library | Licence (as researched) | Cost | Notes |
|---|---|---|---|
| **Megascans on Fab** | Fab Standard License; according to Epic's press release it allows use "in any game engine or tool", Blender included | Free again since **November 2026**, reported as permanent | Reported by CG Channel and Creative Bloq. **Confirm on the Fab licence page and download under your own Epic account.** Assets claimed under the older Epic Content License are Unreal-only, so download them again under Fab. |
| **Poly Haven** | CC0 | Free | Already in use. HDRIs up to 16K, plants, textures. |
| **BlenderKit** | Royalty Free or CC0, set per asset; commercial use allowed; reselling the assets is not | Free tier (about 67k assets); paid tier optional | Check the licence of each asset. Assets must not be directly extractable from what we distribute (see the splat note below). |
| **Evermotion Archmodels** | Standard EULA: own use only, no redistribution; **bans AI/ML use** without a separate agreement | About $59–120 per volume | Training a Gaussian splat on renders could be read as machine-learning use, so do not use these assets in splat training data until that is clarified. |
| **KitBash3D** | Commercial licence by plan | About $49 per month for an individual commercial plan; per-kit prices not confirmed | Better suited to stylised or fantasy cities than to contemporary architectural visualisation. Lower priority. |

**Splat note:** a Gaussian splat is a downloadable 3D representation. A distributed splat could be argued to make
the assets "extractable". For any splat that is published, use CC0 assets (Poly Haven) or assets whose licence
clearly allows it.

## 3. Can image-to-3D, photogrammetry or Gaussian splatting speed up asset production?

| Technique | Verdict | Reason |
|---|---|---|
| **Image-to-3D AI** (TRELLIS.2, Hunyuan3D 2.x, Meshy and similar) | **Not for architecture.** Possibly for small props. | Their own technical reports list sharp edges and thin structures as open problems (Hunyuan3D 2.5). Mullions, fins, railings and crisp concrete arrises are exactly those. Outputs are soft, single-object, with baked lighting. |
| **Generative worlds** (World Labs Marble) | **Mood studies only** | Produces splat worlds from an image or prompt, but the architecture is invented, so it can't depict real designs. Commercial rights need the Pro plan (about $35 per month, from a third-party source). |
| **Photogrammetry** of real places | Excellent for props and textures; **not for this proof of concept** | It needs physical access and capture rights, and the captured lighting is baked in, which conflicts with a controlled sunset. Megascans already provides professionally scanned material. |
| **Gaussian splatting of our own Cycles renders** | **Yes, as a delivery format**, not an authoring method | Train with gsplat (Apache-2.0) or Nerfstudio from about 300–600 renders with known camera positions, so no camera solve is needed. Blender add-ons that do this exist (SplatWorks, Splatlight). One author reports about 3 hours on an RTX 4080 for an interior. Display with Spark in Three.js. It gives a small area of real parallax at near-path-traced quality. |

**Conclusion:** none of these replaces architectural modelling. Megascans is the photogrammetry worth having, and it
is already free. Splatting is worth testing at the end of the proof of concept.

## 4. Can Unreal Engine 5 run on a rented GPU workstation, automated by Claude Code?

**Technically yes; not recommended as the main path.**

**What works:**
- UE5 has a Python API and command-line rendering through Movie Render Queue (`-MoviePipelineConfig`,
  `-LevelSequence`), documented by Epic.
- Claude Code can run on the rented machine and drive both.
- Licence: UE5 is free for individuals and for non-game companies with under $1M annual gross revenue. Rendered
  video and images are royalty-free under the EULA.

**What costs more or is less certain:**
- Art direction needs a remote desktop to the editor.
- Epic's officially supported render-farm paths are on Windows; AWS Deadline Cloud supports only Windows for UE
  5.5–5.8.
- Windows GPU instances cost more than Linux container rentals. AWS g6.xlarge (an NVIDIA L4, slower than a 4090) is
  about $0.80 per hour on Linux, more on Windows (third-party price tracker).
- The editor and project need 100 GB or more, and shaders take a long time to compile.
- An Epic account login is needed on the rented machine.

**Quality:** Lumen is an approximation built for real-time. For final archviz frames, UE5's own path tracer is used,
and then its speed advantage over Cycles largely disappears.

**Delivery:** a static GitHub Pages site can only show UE5 output as pre-rendered media. Live UE5 needs pixel
streaming: a GPU server for each simultaneous viewer, a recurring cost and a non-static host.

**Keep UE5 as a later option** if live, unrestricted exploration becomes a requirement and paid streaming is
authorised.

## 5. Is Blender Cycles on a cloud GPU more economical?

**Yes.**

| | Blender Cycles on a rented Linux GPU | UE5 on a rented Windows GPU |
|---|---|---|
| Software cost | $0 (GPL) | $0 under the revenue threshold |
| Machine | RTX 4090 about **$0.34–0.69/h** (RunPod community/secure cloud); RTX 5090 about **$0.37–0.63/h** (Vast.ai marketplace, Nov 2026 snapshot). Billed per second. | Windows GPU VM: about $0.80+/h for a slower L4; 4090-class Windows desktops cost more |
| Headless batch | Native (`blender -b … --python`) | Possible, with more setup |
| Fits existing tooling | Directly: `tools/blender/` and `tools/cinematic/` already run bpy | New toolchain |
| Path-traced panoramas | Native equirectangular camera; position, depth, line-art and cryptomatte passes | Panoramic capture exists but is less mature |

**Reference speed:** Blender Open Data puts the RTX 4090 at about 11,500 samples per minute with OptiX, and the 5090
at about 16,100. This container's 4-core CPU took about 22 seconds per frame for a light 16-sample massing scene.
Production scenes are far heavier, so **real per-frame times will be measured in phase P1** before any budget is
committed.

**Free alternative:** SheepIt, a community render farm, exists, but it is unsuitable for licensed or private assets
because scenes are uploaded to other people's machines.

## 6. How can high-resolution panoramas connect through seamless cinematic transitions?

1. **Nodes.** Each viewpoint is one Cycles equirectangular render at 16384 × 8192, high sample count, denoised. It
   is converted to cube faces and a tiled multi-resolution pyramid (512 → 4096 per face, WebP or AVIF, with KTX2
   checked as an alternative). The viewer streams tiles for the current view, so a sharp image appears quickly.
2. **Transitions.** Each connection is a camera path rendered with the **same scene, settings, colour management
   and exposure** as its two nodes.
   - Frame 0 is rendered from node A's exact position at a fixed heading; the last frame from node B's position at
     a fixed heading.
   - Rendered at 2560 × 1440, H.264 plus AV1/VP9, about 4–6 seconds.
   - The camera eases in and out, with velocity and acceleration limits like the current `Intro.ts` path tests.
3. **Joining.** When a visitor chooses to move:
   - The panorama view turns smoothly (about 0.5–0.8 seconds) to the transition's start heading and field of view.
   - Panorama and video crossfade over a few frames; because the pixels match, the join is invisible.
   - The video plays. At its end it crossfades into node B's panorama at the matching heading, and control returns.
4. **Verification.** An automated test compares the transition's first and last frames with re-projected panorama
   views and requires a mean difference below a set threshold. This prevents visible "pops".
5. **Option.** 360° transition video (equirectangular, 4K) would let visitors keep looking around during motion, at
   lower sharpness while moving. To be evaluated only after the directional version works.

## 7. How can the sketch-to-reality transformation and particle effects be kept?

Both are kept, with their inputs changed from live geometry to pre-rendered passes from the same camera:

- **Sketch to reality (`fx/Materialize.ts`).** Each node and transition gets four aligned passes from Cycles:
  - **line art**: Blender Line Art or Freestyle, in the same graphite colour as today
  - **clay**: a white model with ambient occlusion
  - **beauty**: the final image
  - **world position or depth**

  A screen-space compositor blends line → clay → photograph, driven by a reveal front measured in **world space**
  using the position pass. The current distance, hysteresis and timing logic carries over unchanged; only the
  geometry source changes.
- **Particles (`fx/ParticleField.ts` and `fx/EdgeCapture.ts`).** `EdgeCapture` already renders a world-position
  buffer and finds edges from it on the CPU. A Cycles position pass is the same data at path-traced quality. The
  particles' city homes are therefore sampled from the real photoreal edges, and the typography → dispersion →
  city-edges sequence plays as it does today.
- **Occlusion and interaction.** A low-polygon proxy of the plaza, exported from the same Blender scene and
  invisible, gives particles depth occlusion and gives the viewer clickable hotspots.

## 8. How does it all stay compatible with GitHub Pages?

- Everything is static files: HTML, JS, image tiles, MP4/WebM, splat files, JSON. There is no server code and no
  streaming.
- The `CNAME` file is preserved as today; the Vite build already fails if it is missing.
- **Limits** (GitHub docs):
  - published site 1 GB
  - soft bandwidth limit 100 GB per month
  - deployment timeout 10 minutes

  A cloud.gov guide, not GitHub's own docs, reports a 100 MB per-file limit and that Git LFS does not work with
  Pages; plan within both.
- **Proof-of-concept size budget:**

  | Item | Estimated size |
  |---|---|
  | 3 nodes of panorama tiles | about 30–45 MB |
  | Effect passes at lower resolution | about 30–45 MB |
  | 4 transitions | about 16–32 MB |
  | Hero film | about 10 MB |
  | Optional splat | about 20–60 MB |
  | **Total** | **about 100–190 MB** |

  This fits comfortably. Visitors load progressively, so most download far less.
- **Scaling beyond the proof of concept:** large media could move to Cloudflare R2: 10 GB free, then $0.015 per GB
  per month, **no egress fees**. Serving it from a custom subdomain needs a DNS change, which needs your explicit
  approval. Not needed for the proof of concept.
- **To verify in the proof of concept:** that Spark runs on a site that cannot set custom HTTP headers (Pages cannot
  set COOP/COEP).

## 9. Estimated costs

| Item | Proof of concept | Recurring |
|---|---|---|
| Software: Blender, Three.js, Spark, gsplat, ffmpeg | $0 (open source) | $0 |
| Assets: Megascans, Poly Haven, BlenderKit free tier | $0 (verify the Megascans terms first) | $0 |
| Optional assets: one building or façade kit, or an Evermotion volume | $0–200, **only with your approval** | none |
| GPU rendering (estimate, before P1 measurements) | Look development, idle pod time and test stills: about 20–35 h. Panoramas with passes: about 3–6 h. Transitions and hero film: about 9–25 h. Splat renders and training: about 3–6 h. **Total about 35–75 GPU-hours ≈ $12–56 at $0.34–0.75/h.** Suggested hard cap: **$100**. | Only when new content is rendered |
| Rented storage while the pod is stopped | A few dollars per month (provider-dependent; verify) | Cancel after export |
| Hosting | GitHub Pages $0 | $0 within limits; R2 later $0–5 per month at expected scale |
| Development effort | Claude Code sessions under your existing plan; no separate charge from this pipeline | — |
| UE5 path (for comparison) | Windows GPU at $0.80+/h, longer setup; Lumen does not meet the photoreal bar without its path tracer | Pixel streaming would be a recurring per-viewer GPU cost |

**Your hardware:** the Radeon 880M with 32 GB is fine for **viewing and reviewing** the result: panoramas, video and
moderate splats. It is not needed for, and is not assumed for, rendering.

## 10. What can be fully automated, without manual modelling from you?

| Step | Automated by Claude Code | Needs you |
|---|---|---|
| Start the GPU machine, install Blender, test OptiX, measure timings | Yes, once the account exists | Create the GPU rental account and set a spending cap; provide the key through a secure credential form, never in files |
| Download licensed assets; record them in `ASSET_REGISTER.md` | Yes | Accept the Fab/Epic and BlenderKit terms under your account; approve any purchase |
| Build the plaza, hero buildings, materials, vegetation scattering, sunset and skyline | Yes (scripts) | Design intent: references, mood, a few key dimensions |
| Render stills, panoramas, passes, transitions and film | Yes (batch scripts) | — |
| Denoise, encode, tile, compress; frame-matching tests | Yes | — |
| Splat dataset, training, compression | Yes | — |
| Three.js viewer, transitions, sketch-to-reality and particle adaptation, private preview | Yes | — |
| **Art-direction approval** at each gate | No | **Yes**: the main judgement only you can make |
| Publishing, DNS, `main` branch | No (forbidden without authorisation) | Yes |

**How Claude Code reaches the GPU.** Claude Code is installed **on the rented Linux GPU machine** and works there.
The repository's scripts are pulled from this branch. Large render outputs stay on the machine or in private
storage, and only approved web assets are committed. This avoids opening SSH from this cloud session and keeps
credentials off the repository. To confirm in P1.

---

## 11. Proof of concept: one photoreal architectural plaza at sunset

**Scope:** one plaza of about 80 × 60 m. Nothing else is built until it passes. **The city is not expanded.**

**Scene contents:**
- **Architectural concrete:**
  - a cast-in-place board-formed pavilion or canopy with deep soffits, tie holes, chamfers and subtle staining
  - precast benches and planters
  - large-format paving with real joints and variation between stones
- **Glass buildings.** Two or three towers with:
  - unitised curtain walls: mullion depth, spandrel panels, slightly varied reflections from glass distortion
  - visible interiors (ceilings, lights, blinds) behind the glass
  - lit lobbies at ground level
- **Dramatic sunset:**
  - a high-resolution CC0 sunset HDRI (Poly Haven, up to 16K) for the sky
  - a physical sun lamp aligned to it for crisp shadows
  - light mist for atmospheric perspective
- **Realistic vegetation:**
  - scanned trees, shrubs and groundcover (Megascans or Poly Haven), with leaf translucency
  - scatter variation, wind-free for stills
- **Distant illuminated skyline:** a separate layer of simpler towers behind haze, with randomly lit windows and
  aviation lights. Simplified geometry is acceptable here because distance and atmosphere hide it.
- **People:** not included by default. Licensed scanned people can be evaluated later with your approval.

**Phases and approval gates:**

| Phase | Work | Output | Gate |
|---|---|---|---|
| **P0** | Authorisations | Rental account with a $100 cap; Fab and BlenderKit accounts | **You approve the spending cap** |
| **P1** | Pipeline setup | Blender 5.x + OptiX on the rented GPU; timing test; real cost per frame | Measured costs reported |
| **P2** | Look development | **One 4K hero still** of the plaza, then revisions | **You approve it as the visual benchmark.** Nothing below starts until you do. |
| P3 | Panoramas | 3 nodes at 16K with depth, position, line-art and clay passes | Visual check against P2 |
| P4 | Films | 2–4 transitions and a 10–15 s hero film | Frame-match tests pass; you review |
| P5 | Web viewer | Separate benchmark page on this branch, not linked from the site: tiled panoramas, transitions, sketch-to-reality, particles | Private preview; tested on real hardware including yours |
| P6 (optional) | Gaussian splat | Plaza-centre splat from CC0-safe assets; Spark viewer test | You decide whether splats are worth it |
| P7 | Report | Measured costs, sizes, performance; recommendation on scaling | You decide on the next step |

**Acceptance checklist for P2** (judged against your private reference images; none of them is committed):
- [ ] Contact shadows and bounced light: no floating objects, warm bounce from sunlit concrete.
- [ ] Glass reflects nearby buildings and the sky, with realistic distortion; interiors are readable.
- [ ] Concrete shows formwork, bevel highlights, staining and no visible tiling at 1:1.
- [ ] Vegetation shows leaf translucency against the sun, with natural variety.
- [ ] Sunset: correct colour temperature gradient and atmospheric depth to the skyline.
- [ ] Skyline: lit windows read as a city, not a pattern.
- [ ] No noise or denoiser artefacts at 100% zoom.
- [ ] Overall: reads as architectural photography or professional visualisation, not as a game or SketchUp model.

## 12. Constraints observed

- No purchases, no publication, no change to `main`, DNS, `CNAME` or Pages settings.
- Private references and project models stay outside the repository.
- No invented projects: the plaza is labelled as a visual study.
- Credentials only through secure credential forms; never in files or the repository.
- City expansion and cinematic development of the old procedural environment are suspended.

## Sources (researched December 2026)

- RunPod RTX 4090 pricing: https://www.runpod.io/gpu-models/rtx-4090 ; tracker: https://computeprices.com/providers/runpod/gpus/rtx4090
- Vast.ai pricing snapshot (Nov 2026): https://markaicode.com/pricing/vast-ai-pricing/ ; https://computeprices.com/providers/vast/gpus/rtx5090
- AWS g6 pricing (third-party tracker): https://calculator.holori.com/aws/ec2/g6.xlarge/us-east-1
- Megascans free again (Nov 2026): https://cgchannel.com/2026/11/epic-has-made-megascans-free-again-for-good-this-time ; https://creativebloq.com/news/the-worlds-biggest-library-of-scanned-assets-for-3d-artists-is-now-free-and-it-seems-that-this-time-its-for-good ; Fab transition FAQ: https://forums.unrealengine.com/t/quixel-to-fab-transition-faqs/2033839
- Unreal Engine licence: https://www.unrealengine.com/en-US/eula ; FAQ: https://gateway.unrealengine.com/en-US/faq
- Movie Render Queue command line: https://dev.epicgames.com/documentation/unreal-engine/using-command-line-rendering-with-move-render-queue-in-unreal-engine ; AWS Deadline Cloud UE support: https://docs.aws.amazon.com/deadline-cloud/latest/userguide/epic-unreal-engine.md
- BlenderKit licences: https://www.blenderkit.com/docs/licenses/ ; FAQ: https://www.blenderkit.com/docs/licenses/licensing-faq/
- Evermotion EULA: https://evermotion.org/static/show/5/eula
- KitBash3D licences and plans: https://kitbash3d.com/pages/licenses ; https://kitbash3d.com/pages/cargo-pricing
- Spark splat renderer: https://github.com/sparkjsdev/spark ; https://sparkjs.dev/docs/overview/
- gsplat: https://github.com/nerfstudio-project/gsplat/ ; Splatlight: https://radiancefields.com/splatlight-generates-gaussian-splats-from-blender-scenes-without-a-colmap-solve ; SplatWorks: https://superhivemarket.com/products/splatworks/docs
- World Labs Marble export and plans: https://docs.worldlabs.ai/marble/export/gaussian-splat ; https://www.withorb.com/pricing-atlas/worldlabs
- Hunyuan3D 2.x reports: https://arxiv.org/html/2506.15442v1 ; TRELLIS.2: https://huggingface.co/henrybit/TRELLIS.2-4B
- Blender GPU benchmarks: https://irendering.net/rtx-4090-render-benchmark-2026-blender-v-ray-redshift-octane-results/ ; https://www.renderjuice.com/gpus/rtx-4090-for-blender
- GitHub Pages limits: https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits ; per-file and LFS note: https://cloud.gov/pages/documentation/large-file-handling
- Cloudflare R2 pricing: https://developers.cloudflare.com/r2/pricing
