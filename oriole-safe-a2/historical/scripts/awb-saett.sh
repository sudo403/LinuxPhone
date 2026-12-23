#!/bin/sh
# K.4: Sättigung provozieren (Digitalverstärkung des imx355 nach 1 s auf Maximum,
# nach 3 s zurück) und die AWB-Verstärkungen je Bild protokollieren.
SD=/dev/v4l-subdev1
v4l2-ctl -d $SD -c digital_gain=256
( sleep 1.5; v4l2-ctl -d $SD -c digital_gain=4095; sleep 3; v4l2-ctl -d $SD -c digital_gain=256 ) &
cam -c1 -C180 -s width=1920,height=1080,pixelformat=XRGB8888 --metadata 2>&1 |
	awk '/seq:/ { match($0, /seq: [0-9]+/); s = substr($0, RSTART + 5, RLENGTH - 5) }
	     /ColourGains/ { g = $0; sub(/.*\[ /, "", g); sub(/ \].*/, "", g) }
	     /AnalogueGain/ { a = $3 }
	     /ExposureTime/ { e = $3; print s, g, a, e }'
wait
v4l2-ctl -d $SD -c digital_gain=256
