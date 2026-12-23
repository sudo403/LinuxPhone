. ./gst-env.sh
./fw-sim 2>/tmp/fw.log & sleep 0.3
timeout -s KILL 15 gst-launch-1.0 -q filesrc location=../vid/hevc10.mp4 ! qtdemux ! h265parse ! v4l2h265dec ! video/x-raw,format=P010_10LE ! filesink location=/tmp/o.raw
ls -l /tmp/o.raw; md5sum /tmp/o.raw; timeout 20 ffmpeg -nostdin -loglevel error -i ../vid/hevc10.mp4 -fps_mode passthrough -pix_fmt p010le -f md5 -
timeout -s KILL 15 gst-launch-1.0 -m filesrc location=../vid/hevc10.mp4 ! qtdemux ! h265parse ! avdec_h265 ! videocodectestsink | grep -i checksum
