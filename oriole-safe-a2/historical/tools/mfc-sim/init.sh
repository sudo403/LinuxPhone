#!/bin/bash
# init of the test VM: host root read-only by 9p, work directory at /work
export PATH=/usr/bin:/usr/sbin HOME=/tmp LANG=C.UTF-8
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev 2>/dev/null
mkdir -p /dev/shm /dev/pts; mount -t devpts devpts /dev/pts; mount -t tmpfs shm /dev/shm
mount -t tmpfs tmp /tmp; mount -t tmpfs run /run; ln -s /proc/self/fd /dev/fd; mount -t debugfs debug /sys/kernel/debug
mkdir -p /tmp/work; mount -t 9p -o trans=virtio,version=9p2000.L,msize=512000,cache=none work /tmp/work
mkdir -p /run/fw/mfc; echo fake > /run/fw/mfc/gs101-mfc.bin
echo -n /run/fw > /sys/module/firmware_class/parameters/path
cd /tmp/work/sim
M=/tmp/work/vm/drivers/media
for m in common/videobuf2/videobuf2-common common/videobuf2/videobuf2-memops common/videobuf2/videobuf2-v4l2 common/videobuf2/videobuf2-dma-contig v4l2-core/v4l2-mem2mem; do
	[ -e $M/$m.ko ] && insmod $M/$m.ko; done
insmod mfc-sim.ko || echo INSMOD-FAIL
insmod gs101-mfc.ko || echo INSMOD-FAIL
bash "$(sed -n 's/.*mfctest=\([^ ]*\).*/\1/p' /proc/cmdline)"
echo "== Ende: bugs=$(cat /sys/module/mfc_sim/parameters/bugs)"
sync; echo o > /proc/sysrq-trigger; read -t 20 < /dev/ttyS0; while :; do :; done
