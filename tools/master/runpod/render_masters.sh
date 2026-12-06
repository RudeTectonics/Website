#!/usr/bin/env bash
# Render the master pass set for the entrance camera on the GPU.
#   bash tools/master/runpod/render_masters.sh WORK_DIR WIDTH HEIGHT SAMPLES [--shutdown]
set -euo pipefail
W=${1:?}; RX=${2:-3840}; RY=${3:-2160}; SPP=${4:-512}; SHUT=${5:-}
HERE=$(cd "$(dirname "$0")/.." && pwd)
PY="$W/venv/bin/python"
S="$HERE/master_scene.py"
O="$W/out/set${RY}p"
mkdir -p "$O"
cd "$W/assets"
t0=$(date +%s)
run() { local t=$(date +%s); "$PY" "$S" --assets . --out "$O" --device OPTIX --res "$RX" "$RY" "$@" 2>&1 | grep -E "^\[|rror"; \
        echo "[time] $* $(( $(date +%s) - t )) s"; }
run --mode lines
run --mode data
run --mode beauty --samples "$SPP"
run --mode clay_lit --samples $(( SPP / 2 ))
run --mode clay_ambient --samples $(( SPP / 4 ))
"$PY" "$HERE/exr2npy.py" "$O"/data_*.exr
# the same develop settings as the 720p proof of concept (exposure -0.45 EV, AgX Medium High Contrast, haze 0.8)
D() { "$PY" "$HERE/develop.py" "$@" 2>&1 | grep -E "^\[|rror" || true; }
D "$O/beauty.exr" "$O/beauty.png" --exposure -0.45 --position "$O/data_position.exr" --index "$O/data_index.exr" --haze 0.8
D "$O/beauty.exr" "$O/beauty_nohaze.png" --exposure -0.45
D "$O/clay_lit.exr" "$O/clay_lit.png" --exposure -0.45
D "$O/clay_ambient.exr" "$O/clay_ambient.png" --exposure -0.45
echo "[total] $(( $(date +%s) - t0 )) s -> $O"
echo "REMINDER: download $O, then TERMINATE the pod (stopped pods still bill for storage)."
if [ "$SHUT" = "--shutdown" ] && command -v runpodctl >/dev/null && [ -n "${RUNPOD_POD_ID:-}" ]; then
  runpodctl stop pod "$RUNPOD_POD_ID"
fi
