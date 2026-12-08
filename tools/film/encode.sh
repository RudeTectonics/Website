#!/usr/bin/env bash
# PARALLAX opening film: masters and web versions from parallax_edit.py's output and the soundscape.
#   tools/film/encode.sh WORK_DIR SOUND_WAV OUT_DIR
set -euo pipefail
E="$1"; S="$2"; O="$3"; mkdir -p "$O"
ffmpeg -v error -y -i "$E/master/PARALLAX_opening_master_video.mov" -i "$S" -map 0:v -map 1:a -c:v copy -c:a pcm_s24le -shortest "$O/PARALLAX_opening_master_ProRes422HQ.mov"
ffmpeg -v error -y -i "$E/master/PARALLAX_opening_master_video.mov" -i "$S" -map 0:v -map 1:a -c:v libx264 -preset slow -crf 14 -pix_fmt yuv420p -profile:v high -c:a aac -b:a 256k -movflags +faststart "$O/PARALLAX_opening_master_H264.mp4"
ffmpeg -v error -y -i "$E/web/intro_clean.mov" -i "$S" -map 0:v -map 1:a -c:v libx264 -preset slow -crf 21 -maxrate 6M -bufsize 12M -pix_fmt yuv420p -profile:v high -level 4.1 -c:a aac -b:a 160k -movflags +faststart "$O/intro_1080.mp4"
ffmpeg -v error -y -i "$E/web/intro_clean.mov" -i "$S" -map 0:v -map 1:a -vf scale=1280:720:flags=lanczos -c:v libx264 -preset slow -crf 23 -maxrate 3M -bufsize 6M -pix_fmt yuv420p -profile:v high -c:a aac -b:a 128k -movflags +faststart "$O/intro_720.mp4"
ffmpeg -v error -y -i "$E/web/intro_clean.mov" -i "$S" -map 0:v -map 1:a -c:v libvpx-vp9 -crf 32 -b:v 0 -row-mt 1 -cpu-used 2 -deadline good -pix_fmt yuv420p -c:a libopus -b:a 128k "$O/intro_1080.webm"
# the film's last frame, which the website re-projects into the live Gateway
ffmpeg -v error -y -sseof -0.1 -i "$E/web/intro_clean.mov" -frames:v 1 -update 1 -q:v 1 "$O/handoff.jpg"
