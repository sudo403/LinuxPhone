./fw-sim & sleep 0.5
v4l2-ctl --list-devices; ls -l /dev/video* /dev/media* 2>&1
v4l2-compliance -d /dev/video0 2>&1 | tail -70
