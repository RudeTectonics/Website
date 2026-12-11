#!/bin/bash
# Runs on the rented GPU pod (through tools/launch/gpu/srv.py /run, image python:3.13-slim), from /w, after
# tools/launch/gpu/pod_setup.sh has installed bpy. Unpacks the museum bundle and renders the stations.
#   bash m4_pod.sh setup
#   bash m4_pod.sh bench                       # one face of one station, to time the settings
#   bash m4_pod.sh stations [LIST] [FACE] [FACE_TB] [SPP]
#   bash m4_pod.sh pack                        # out.tar of the renders and museum.json
set -e
cd /w
PY=/w/venv/bin/python
case "$1" in
  setup)
    mkdir -p /w/m4 && tar xf /w/m4_assets.tar -C /w/m4 && cp /w/museum4.py /w/m4/
    ls /w/m4 ;;
  bench)
    t0=$SECONDS
    $PY /w/m4/museum4.py /w/out_bench /w/m4/tex /w/m4/veg --gpu --stations g1 --faces nx --face ${2:-1536} --samples ${3:-64} --no-depth 2>&1 | grep -E "^\[|rror|Time" | tail -20
    echo "bench $((SECONDS-t0)) s" ;;
  stations)
    t0=$SECONDS
    $PY /w/m4/museum4.py /w/out /w/m4/tex /w/m4/veg --gpu --stations ${2:-all} --face ${3:-1536} --face-tb ${4:-1024} --samples ${5:-64} 2>&1 | grep -E "^\[|rror" 
    echo "stations $((SECONDS-t0)) s" ;;
  pack)
    cd /w/out && tar cf /w/out.tar *.png museum.json && ls -la /w/out.tar ;;
esac
