#!/bin/bash
# Put a new opening film into the website, leaving everything after it untouched.
#
#   tools/film/replace_opening.sh NEW_FILM.mp4 [OUT_DIR=site/public/film2]
#
# Encodes the three web versions the site chooses between (1080p VP9/Opus WebM, 1080p H.264/AAC MP4, 720p H.264 MP4),
# keeps the last frame as opening_last.jpg, and measures where the film's final graphite line lies (measure_line.py),
# writing it to film.json: the website's live line starts exactly there. The source file is only read, never changed.
set -euo pipefail
SRC="$1"; OUT="${2:-site/public/film2}"; HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT"
AUDIO=(-c:a aac -b:a 160k); ffprobe -v error -select_streams a -show_entries stream=index -of csv=p=0 "$SRC" | grep -q . || AUDIO=(-an)
ffmpeg -v error -y -i "$SRC" -vf "scale=1920:-2" -c:v libx264 -preset slow -crf 23 -maxrate 5M -bufsize 10M -pix_fmt yuv420p \
  -profile:v high -movflags +faststart "${AUDIO[@]}" "$OUT/opening_1080.mp4"
ffmpeg -v error -y -i "$SRC" -vf "scale=1280:-2" -c:v libx264 -preset slow -crf 21 -pix_fmt yuv420p -movflags +faststart \
  "${AUDIO[@]}" "$OUT/opening_720.mp4"
OPUS=(-c:a libopus -b:a 128k); [ "${AUDIO[0]}" = "-an" ] && OPUS=(-an)
ffmpeg -v error -y -i "$SRC" -vf "scale=1920:-2" -c:v libvpx-vp9 -b:v 0 -crf 30 -row-mt 1 -pix_fmt yuv420p "${OPUS[@]}" "$OUT/opening_1080.webm"
ffmpeg -v error -y -sseof -0.08 -i "$OUT/opening_1080.mp4" -frames:v 1 -q:v 3 "$OUT/opening_last.jpg"
python3 "$HERE/measure_line.py" "$OUT/opening_1080.mp4" --json "$OUT/film.json"
echo "done: $OUT (check the line in film.json against opening_last.jpg; the line sequence starts there)"
