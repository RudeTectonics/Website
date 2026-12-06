#!/usr/bin/env bash
# Reproducible environment for the master-scene pipeline on Linux (cloud container or rented GPU machine).
# Verified in the Claude Code cloud container (Python 3.13, Node 22, ffmpeg 6.1). Nothing here touches Windows:
# on the Windows PC, install Python 3.13 and run the same pip commands in PowerShell (see README.md).
#
#   bash tools/master/setup_env.sh WORK_DIR        -> WORK_DIR/venv (bpy), WORK_DIR/assets (fetched inputs)
set -euo pipefail
W=${1:?usage: setup_env.sh WORK_DIR}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W"
command -v ffmpeg >/dev/null || { echo "ffmpeg missing: apt-get install -y ffmpeg"; exit 1; }
python3 -c 'import sys; assert sys.version_info[:2] == (3, 13), sys.version' \
  || { echo "bpy 5.3 needs Python 3.13"; exit 1; }
# Blender as a Python module, in its own venv (Cycles CPU; on a GPU machine OPTIX/CUDA/HIP are available too)
[ -x "$W/venv/bin/python" ] || python3 -m venv "$W/venv"
"$W/venv/bin/pip" install -q "bpy==5.3.0" "numpy>=2"
# drawing, film and metrics scripts run on the system python
python3 -m pip install -q "numpy>=2" "scipy>=1.14" "contourpy>=1.3" "pillow>=10"
# third-party inputs (CC0 / OFL), never committed
python3 -I "$HERE/fetch_assets.py" "$W/assets"
"$W/venv/bin/python" -c "import bpy; print('bpy', bpy.app.version_string)"
echo "ready: $W"
