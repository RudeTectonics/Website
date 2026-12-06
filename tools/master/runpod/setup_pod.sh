#!/usr/bin/env bash
# Run ON a rented Linux GPU machine, inside a clone of the repository. Installs the pipeline and checks the GPU.
#   bash tools/master/runpod/setup_pod.sh WORK_DIR
set -euo pipefail
W=${1:-/workspace/master}
HERE=$(cd "$(dirname "$0")/.." && pwd)
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv || { echo "no NVIDIA GPU visible"; exit 1; }
command -v ffmpeg >/dev/null || (apt-get update -qq && apt-get install -y -qq ffmpeg)
if ! python3 -c 'import sys; assert sys.version_info[:2] == (3, 13)' 2>/dev/null; then
  command -v uv >/dev/null || (curl -LsSf https://astral.sh/uv/install.sh | sh)
  export PATH="$HOME/.local/bin:$PATH"
  uv python install 3.13
  ln -sf "$(uv python find 3.13)" /usr/local/bin/python3.13
  PY=python3.13
else
  PY=python3
fi
mkdir -p "$W"
[ -x "$W/venv/bin/python" ] || $PY -m venv "$W/venv"
"$W/venv/bin/pip" install -q "bpy==5.3.0" "numpy>=2" "scipy>=1.14" "contourpy>=1.3" "pillow>=10"
"$W/venv/bin/python" -I "$HERE/fetch_assets.py" "$W/assets"
# the GPU must be usable by Cycles, otherwise stop here (no silent CPU rendering on a paid machine)
"$W/venv/bin/python" - <<PY
import sys; sys.path.insert(0, "$HERE"); import bpy
from cycles_device import use_device
print("OPTIX devices:", use_device("OPTIX"))
PY
echo "pod ready: $W"
