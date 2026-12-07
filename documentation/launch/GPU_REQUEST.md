# GPU rendering: status and the one request

**Nothing has been rented or paid for.** This page holds everything needed to decide, in one place.

## Is a GPU needed for the launch?

No. Every launch asset was produced on this container's CPU (4 vCPU, no GPU):

| Job | Measured time (CPU) |
|---|---|
| Far-field panorama, 4096 × 2048, 24 samples | 4 min |
| Light-map bake, 13 maps, 64 samples | 24 min of baking (1,434 s) |
| Key still, 1600 × 900, 64 samples | 2.7–4.6 min each (seven stills: 26 min) |

The site does not use pre-rendered video, so its quality does not depend on render-farm time. A GPU would only buy
more: 4K stills at higher sample counts, an 8K panorama, light maps at 256 samples, or a pre-rendered film.

## If you want those extras: the $5 test

| | |
|---|---|
| Service | RunPod (runpod.io), "Community Cloud" pod |
| GPU | NVIDIA RTX 4090, 24 GB (Cycles with OptiX) |
| Price | about $0.34 per hour on Community Cloud and $0.69 per hour on Secure Cloud, billed per second, according to RunPod's pages in December 2026. **Check the live price in the RunPod console before starting**: these pages are not dated |
| Job | 8K panorama, light maps at 256 samples, seven 4K stills: estimated 1–1.5 GPU-hours (an estimate, not a measurement) |
| Cost | under $1 of the $5 test at the Community price; the $40 ceiling is not approached |
| Stop rule | the render script terminates the pod when it finishes; outputs are downloaded first |

### What you would do (about 10 minutes)

1. Create an account at runpod.io and add $5 of credit (Billing). No subscription is needed.
2. Create an API key: Settings → API Keys → Create, with read/write access to pods.
3. Tell me to go ahead. I will open a secure form for the key (it is stored by this environment's network proxy and
   is never shown to me, written to the repository or sent to the website). The environment also needs network
   access to `api.runpod.io` and to the pod for the file transfer; I will propose that change for your approval in the
   same step.

The scripts that run on the pod are `tools/master/runpod/setup_pod.sh` and `render_masters.sh` (see their README),
which already include the terminate-on-finish step. They would be pointed at `tools/launch/` jobs.

Sources: [RunPod RTX 4090](https://www.runpod.io/gpu-models/rtx-4090), [RunPod pricing](https://www.runpod.io/pricing),
[Beam: RTX 4090 pricing comparison](https://www.beam.cloud/blog/nvidia-rtx-4090-pricing).
