# Rendering the master scene on a rented GPU (RunPod or similar)

**Nothing here provisions, starts or pays for anything.** These scripts run *on* a GPU machine that you have
rented yourself, after you approve the spend. The budget you named for the architectural prototype (about $20–25) is
a target, not an authorisation; the full cinematic needs a separate estimate (`documentation/master/COSTS.md`).

## Choosing the machine

- GPU: an NVIDIA RTX 4090 (24 GB) is the best price/performance for Cycles with OptiX; an RTX 5090 (32 GB) if
  available at a similar price. The master scene needs well under 24 GB at 4K.
- Template: any Ubuntu 22.04/24.04 image with CUDA drivers (RunPod "PyTorch" templates qualify). Python 3.13 must be
  installed (`setup_pod.sh` does it with `uv` if missing).
- Disk: 20 GB container disk is enough for one pass set; put outputs on a network volume only if you want to keep them
  between sessions (volumes are billed while they exist).
- Billing is per second while the pod runs, and storage is billed even while stopped. **Terminate the pod (not just
  stop it) when the renders are downloaded.** `render_masters.sh` prints a reminder and can shut the pod down itself
  (`--shutdown`, which calls `runpodctl stop pod $RUNPOD_POD_ID` when that is available).

## Steps (on the pod)

```bash
git clone --branch claude/gracious-bell-8w3rmi https://github.com/RudeTectonics/Website.git && cd Website
bash tools/master/runpod/setup_pod.sh /workspace/master
bash tools/master/runpod/render_masters.sh /workspace/master 3840 2160 512
```

Then download `/workspace/master/out/set4k/` (the EXRs and PNGs) and terminate the pod.

## Measured here (CPU, for scale)

4 vCPU, no GPU, 1280 × 720: beauty 128 spp ≈ 100 s; clay lit 64 spp ≈ 57 s; clay ambient 48 spp ≈ 17 s; scene load
≈ 12 s; sketchbook frame 20 spp ≈ 10–13 s. GPU times must be measured on the first rented hour; the cost sheet uses
ranges until then.
