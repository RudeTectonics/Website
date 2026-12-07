#!/bin/bash
# Runs on the pod (through srv.py /run), image python:3.13-slim. Installs the system libraries bpy needs and the same
# bpy 5.3.0 wheel used on the CPU here, then checks that Cycles sees the GPU. Prints timings.
set -e
cd /w
t0=$SECONDS
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv || echo "no nvidia-smi"
apt-get update -qq && apt-get install -y -qq --no-install-recommends libgl1 libglx0 libx11-6 libxext6 libxfixes3 \
  libxi6 libxrender1 libxkbcommon0 libsm6 libice6 libxxf86vm1 libxcb1 libbsd0 libuuid1 libgomp1 >/dev/null
echo "apt $((SECONDS-t0)) s"
python3 -m venv /w/venv
/w/venv/bin/pip install -q --no-cache-dir bpy==5.3.0 numpy OpenEXR pillow scipy
echo "install $((SECONDS-t0)) s"
mkdir -p /w/out && tar xzf /w/tools.tgz -C /w
/w/venv/bin/python - <<'PY'
import bpy
p = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try:
        p.compute_device_type = kind
        p.get_devices()
        print(kind, [d.name for d in p.devices if d.type == kind])
    except Exception as e:
        print(kind, "unavailable", e)
PY
echo "setup done $((SECONDS-t0)) s"
