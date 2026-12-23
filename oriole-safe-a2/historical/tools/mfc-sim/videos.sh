#!/bin/bash
# kurze Testvideos und Sollwerte (Software-Dekodierung)
mkdir -p ~/nacht/mfc/vid && cd ~/nacht/mfc/vid || exit 1
F="ffmpeg -nostdin -hide_banner -loglevel error -y"
S() { echo "-f lavfi -i testsrc2=size=$1:rate=30:duration=$2"; }
{
$F $(S 640x360 3) -pix_fmt yuv420p -c:v libx264 -bf 3 -g 30 h264.mp4 &
$F $(S 1920x1080 2) -pix_fmt yuv420p -c:v libx264 -preset fast -bf 2 -g 30 h264-1080.mp4 &
$F $(S 640x360 2) -pix_fmt yuv420p -c:v libx264 -bf 0 -g 15 h264-nob.mp4 &
$F $(S 854x480 2) -pix_fmt yuv420p -c:v libx265 -x265-params log-level=error -g 30 hevc.mp4 &
$F $(S 1280x720 2) -pix_fmt yuv420p10le -c:v libx265 -x265-params log-level=error -g 30 hevc10.mp4 &
$F $(S 640x360 2) -pix_fmt yuv420p -c:v libvpx-vp9 -b:v 1M -cpu-used 8 -deadline realtime -g 30 vp9.webm &
$F $(S 640x360 2) -pix_fmt yuv420p10le -profile:v 2 -c:v libvpx-vp9 -b:v 1M -cpu-used 8 -deadline realtime vp910.webm &
$F $(S 640x360 2) -pix_fmt yuv420p -c:v libvpx -b:v 1M -deadline realtime vp8.webm &
$F $(S 640x352 2) -pix_fmt yuv420p -c:v mpeg2video -b:v 3M -bf 2 mpeg2.ts &
$F $(S 320x240 1) -pix_fmt yuv420p -c:v libx264 -bf 2 -g 30 a.h264 &
$F $(S 640x368 1) -pix_fmt yuv420p -c:v libx264 -bf 2 -g 30 b.h264 &
$F $(S 176x144 1) -pix_fmt yuv420p -c:v libx264 -bf 2 -g 30 c.h264 &
wait; }
cat a.h264 b.h264 c.h264 a.h264 > wechsel.h264
for f in h264.mp4 h264-1080.mp4 h264-nob.mp4 hevc.mp4 vp9.webm vp8.webm mpeg2.ts; do $F -i $f -fps_mode passthrough -pix_fmt nv12 -f framemd5 $f.md5 & done
for f in hevc10.mp4 vp910.webm; do $F -i $f -fps_mode passthrough -pix_fmt p010le -f framemd5 $f.md5 & done
wait; ls -la; wc -l *.md5
