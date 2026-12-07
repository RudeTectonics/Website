#!/bin/bash
# Render jobs for the pod (run from /w after pod_setup.sh). Usage:
#   bash jobs.sh bench                 # Test A: the CPU still's settings (1600x900, 64 spp) on the GPU
#   bash jobs.sh preview               # candidate cameras at 960x540, 128 spp
#   bash jobs.sh final "name;cam" ...  # 3840x2160 finals, 256 spp adaptive + OIDN
#   W=960 H=540 SPP=128 bash jobs.sh shots "name;cam" ...   # any size; env BLEND, HAZE, EXPO apply to all modes
# Every render logs its time; GPU memory is sampled once a second into gpumem_<job>.csv.
set -e
cd /w
PY=/w/venv/bin/python
R=/w/tools/city2/render2.py   # tools.tgz unpacks to /w/tools
B=${BLEND:-/w/bundle_city.blend}   # BLEND=... renders another bundle (e.g. a look.py output)
DEV=${DEV:-OPTIX}
mem() { nvidia-smi --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader -l 1 > gpumem_$1.csv & echo $!; }
one() {  # name cam w h spp haze
  t0=$SECONDS
  $PY $R $B out/$1 "--cam=$2" --res $3 $4 --spp $5 --haze-km $6 --exposure ${EXPO:-0} --device $DEV > out/$1.log 2>&1 || { echo "$1 FAILED"; tail -5 out/$1.log; return 1; }
  echo "$1 $3x$4 ${5}spp $((SECONDS-t0)) s total; $(grep '\[render\]' out/$1.log | tr '\n' ' ')"
}
mkdir -p out
case "$1" in
  bench)
    m=$(mem bench)
    one bench_arrival "212,-246,2.25;345,-240,7.5;30" 1600 900 64 2
    kill $m ;;
  preview)
    m=$(mem preview)
    while read -r line; do
      [ -z "$line" ] && continue
      one "pv_${line%%;*}" "${line#*;}" 960 540 128 1.2 || true
    done < /w/tools/launch/gpu/cameras.txt
    kill $m ;;
  shots)
    shift
    m=$(mem shots)
    for v in "$@"; do one "${v%%;*}" "${v#*;}" ${W:-960} ${H:-540} ${SPP:-128} ${HAZE:-1.2} || true; done
    kill $m ;;
  final)
    shift
    m=$(mem final)
    for v in "$@"; do one "final_${v%%;*}" "${v#*;}" 3840 2160 ${SPP:-256} ${HAZE:-1.2} || true; done
    kill $m ;;
esac
