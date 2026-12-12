#!/bin/bash
# Walkthrough video: threshold (site) -> the film itself (file, with its soundtrack) -> the line and the museum (site).
set -e
V=/tmp/claude-0/s/794546843775/scratchpad/vid
F=/home/user/Website/site/public/film3/parallax_film.mp4
L=/home/user/Website/site/public/museum/sound/museum_loop.mp3
cd $V
enc() { ffmpeg -v error -y -framerate 25 -i $1/%05d.jpg -c:v libx264 -preset slow -crf 19 -pix_fmt yuv420p -r 25 $2; }
enc f_gate gate.mp4
enc f_line2 line.mp4
enc f_museum museum.mp4
# the film at 25 fps (frames repeated, nothing else changed), its own sound
ffmpeg -v error -y -i $F -vf "fps=25,scale=1280:720" -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -an film.mp4
dg=$(ffprobe -v error -show_entries format=duration -of csv=p=0 gate.mp4)
df=$(ffprobe -v error -show_entries format=duration -of csv=p=0 film.mp4)
dl=$(ffprobe -v error -show_entries format=duration -of csv=p=0 line.mp4)
dm=$(ffprobe -v error -show_entries format=duration -of csv=p=0 museum.mp4)
printf "file gate.mp4\nfile film.mp4\nfile line.mp4\nfile museum.mp4\n" > list.txt
ffmpeg -v error -y -f concat -safe 0 -i list.txt -c copy video_only.mp4
# sound: silence at the threshold, the film's soundtrack, silence under the line, the museum's ambience after arrival
lm=$(python3 -c "print($dg+$df+$dl)")
total=$(python3 -c "print($dg+$df+$dl+$dm)")
ffmpeg -v error -y -i $F -stream_loop -1 -i $L -filter_complex \
 "[0:a]aresample=48000,adelay=$(python3 -c "print(int($dg*1000))")|$(python3 -c "print(int($dg*1000))")[fa];\
  [1:a]aresample=48000,volume=0.55,atrim=0:$dm,afade=t=in:d=2.5,afade=t=out:st=$(python3 -c "print(max(0,$dm-3))"):d=3,adelay=$(python3 -c "print(int($lm*1000))")|$(python3 -c "print(int($lm*1000))")[ma];\
  [fa][ma]amix=inputs=2:normalize=0,apad,atrim=0:$total[a]" -map "[a]" -c:a aac -b:a 192k audio.m4a
ffmpeg -v error -y -i video_only.mp4 -i audio.m4a -c:v copy -c:a copy -shortest -movflags +faststart walkthrough.mp4
ls -la walkthrough.mp4; ffprobe -v error -show_entries format=duration -of csv=p=0 walkthrough.mp4
echo "gate $dg film $df line $dl museum $dm"
