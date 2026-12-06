# Cost estimates: prototype vs the complete cinematic

**Nothing has been spent.** No account, subscription, GPU or generation service has been used. Every figure below
is an estimate for you to approve or reject. GPU prices are from the feasibility study's December 2026 research
(`PHOTOREAL_PIPELINE_FEASIBILITY.md`, Sources); generation and footage prices from
`HUMAN_AND_CAFE_METHOD.md`, Sources.

## 1. Measured baseline (this cloud container: 4 vCPU, no GPU)

| Pass (1280 × 720, entrance camera) | Samples | Time |
|---|---|---|
| Scene load (geometry, materials, 53 plants) | — | ≈ 12 s |
| Beauty | 128 | 100–122 s |
| Clay, lit | 64 | 57 s |
| Clay, ambient | 48 | 17 s |
| Data passes (position, normal, index) | 1 | a few s each |
| Sketchbook frame (Shot 07) | 20 | 10–13 s |

**GPU speed-up is not measured.** The estimates assume an RTX 4090 with OptiX is **25–60×** this CPU for these
scenes; the first rented hour must measure it, and the figures below are rescaled then.

## 2. Architectural prototype (the plaza benchmark) — target $20–25 (not an authorisation)

| Item | Estimate |
|---|---|
| 4K beauty at 512 spp ≈ 36× the 720p work → 60–145 s GPU per view; full pass set ≈ 2–5 min per view | |
| 20 test views at 1080p + 5 approved views at 4K, with setup, asset download and idle time ≈ 2–4 GPU hours | **$1–3** at $0.34–0.69/h (RTX 4090) |
| Network volume to keep outputs between sessions (optional, ≈ 20 GB for a week) | under $1 |
| **Total** | **≈ $3–5**, comfortably inside the target, with room for a second round |

## 3. Complete cinematic introduction — separate estimate

| Part | What is rendered or bought | Estimate |
|---|---|---|
| Café set and its shots (01, 03, rhythm inserts in 06) | ≈ 13 s ≈ 310 frames; interior light is harder: assume 2–6 GPU-min per 4K frame (1–3 at 1440p) | 10–30 GPU h per pass → **$4–21**; with 2–3 iterations **$10–60** |
| Shot 07 sketchbook at final quality | 101 frames, 4K, 128–256 spp | 1–3 GPU h → **$1–2** |
| Shots 08–12 (drawing, seven stages, quote, handoff) | The camera is static: one pass set at 4K + compositing on CPU | **under $2** |
| The architect and the hand (02, 04, 06) | A: generated video | **$10–50** (test first ≤ $15) |
| | B: licensed stock | **$30–600** |
| | C: small filmed shoot | **$1,500–6,000** (rough assumption, needs quotes) |
| | D: digital human | GPU $20–80 + specialist animation time (not estimable here) |
| Soundscape | Synthesised and recorded in-house from free sources (no music licence) | **$0**; a licensed sound library would add $10–30/month |
| Narration | Supplied by you; none will be written or generated | — |
| Storage and transfer | 4K EXR masters ≈ 50–150 GB for a few weeks on a network volume | **$5–15** |
| **Total, excluding the person** | | **≈ $20–100** |
| **Total, with the person** | A / B / C | **≈ $30–150 / $50–700 / $1,520–6,100** |

## 4. What keeps costs down

- Low-resolution proofs on the free CPU here first (as this commit does), GPU only for approved shots.
- The transformation shots (08–12) cost almost nothing because the camera is still: one pass set, then compositing.
- Final web delivery at 1440p or 1080p (4K masters archived, not streamed): smaller files, faster renders for tests.
- Pods terminated as soon as outputs are downloaded; `render_masters.sh --shutdown` stops a pod itself.
