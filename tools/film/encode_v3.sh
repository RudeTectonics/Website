#!/usr/bin/env bash
# Web versions of the opening film (v3) from its ProRes master, with or without the score.
#
#   tools/film/encode_v3.sh MASTER.mov [SCORE.wav] [OUT_DIR=site/public/film2]
#
# Writes opening_1080.mp4 (H.264, crf 22, maxrate 5M, faststart), opening_1080.webm (VP9 crf 30), opening_720.mp4 and
# opening_last.jpg (the film's last frame), then measures the final graphite line into OUT_DIR/film.json
# (measure_line.py), so the website's live line starts where the film's line lies. Without a WAV the films are silent;
# with one, the audio is padded or cut to the picture (16.5 s) and muxed as AAC 160k (MP4) and Opus 128k (WebM).
# The master is only read.
set -euo pipefail
MASTER="$1"; WAV="${2:-}"; OUT="${3:-site/public/film2}"; HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT"
IN=(-i "$MASTER"); MAP=(-map 0:v:0); AAC=(-an); OPUS=(-an)
if [ -n "$WAV" ]; then
  IN+=(-i "$WAV"); MAP+=(-map 1:a:0); AAC=(-af apad -shortest -c:a aac -b:a 160k); OPUS=(-af apad -shortest -c:a libopus -b:a 128k)
fi
TAGS=(-color_primaries bt709 -color_trc bt709 -colorspace bt709)
ffmpeg -v error -y "${IN[@]}" "${MAP[@]}" -c:v libx264 -preset slow -crf 22 -maxrate 5M -bufsize 10M -pix_fmt yuv420p \
  -profile:v high -level 4.1 "${TAGS[@]}" "${AAC[@]}" -movflags +faststart "$OUT/opening_1080.mp4"
ffmpeg -v error -y "${IN[@]}" "${MAP[@]}" -vf scale=1280:720:flags=lanczos -c:v libx264 -preset slow -crf 22 -maxrate 3M \
  -bufsize 6M -pix_fmt yuv420p -profile:v high "${TAGS[@]}" "${AAC[@]}" -movflags +faststart "$OUT/opening_720.mp4"
ffmpeg -v error -y "${IN[@]}" "${MAP[@]}" -c:v libvpx-vp9 -b:v 0 -crf 30 -row-mt 1 -cpu-used 2 -deadline good -pix_fmt yuv420p \
  "${TAGS[@]}" "${OPUS[@]}" "$OUT/opening_1080.webm"
# the exact last frame of the master (the line the website continues)
N=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 "$MASTER")
ffmpeg -v error -y -i "$MASTER" -vf "select=eq(n\,$((N - 1)))" -vsync 0 -frames:v 1 -q:v 2 "$OUT/opening_last.jpg"
python3 "$HERE/measure_line.py" "$OUT/opening_1080.mp4" --json "$OUT/film.json"
echo "done: $OUT"
