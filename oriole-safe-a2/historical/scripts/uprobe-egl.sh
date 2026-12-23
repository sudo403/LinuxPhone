#!/bin/sh
# Kamera K.4 (root): uprobes auf EGL/GDK-Kontextwechsel, Snapshot-Absturz verfolgen.
#   uprobe-egl.sh an | aus | zeigen  – Offsets gelten nur für libEGL (Mesa 26.2.4-r101) und libgtk 4.24.1-r0
# Offsets neu bestimmen: llvm-nm -D libEGL.so.1.0.0 bzw. llvm-nm auf libgtk-4.so.1.*.debug (gtk4.0-dbg);
# erstes LOAD-Segment bei Offset 0 → Symbolwert = Dateioffset. Befund 2026-10-20: egl_term aus dem
# Snapshot-Hauptthread auf GTKs EGLDisplay, danach egl_mc_r ret=0 (Fix gst-plugins-base r100).
T=/sys/kernel/tracing
EGL=$(readlink -f /usr/lib/libEGL.so.1)
GTK=$(readlink -f /usr/lib/libgtk-4.so.1)
case "$1" in
an)
	echo 0 > $T/tracing_on
	echo > $T/trace
	echo 16384 > $T/buffer_size_kb
	cat > $T/uprobe_events <<EOF
p:k4/egl_mc $EGL:0xb4a0 dpy=%x0 draw=%x1 ctx=%x3
r:k4/egl_mc_r $EGL:0xb4a0 ret=\$retval
p:k4/egl_dc $EGL:0xb300 ctx=%x1
p:k4/gdk_mc $GTK:0x537660 gctx=%x0
p:k4/gdk_rmc $GTK:0x5381e8 gctx=%x0 sl=%x1
r:k4/gdk_rmc_r $GTK:0x5381e8 ret=\$retval
p:k4/gdk_disp $GTK:0x535c6c gctx=%x0
p:k4/gdk_clr $GTK:0x538d50
p:k4/gdk_realize $GTK:0x5374f0 gctx=%x0
p:k4/rtex $GTK:0x5f25a0
p:k4/egl_term $EGL:0x8660 dpy=%x0
p:k4/egl_init $EGL:0x9fe0 dpy=%x0
p:k4/egl_getpd $EGL:0x7760 plat=%x0 nat=%x1
r:k4/egl_getpd_r $EGL:0x7760 ret=\$retval
p:k4/egl_getd $EGL:0x7620 nat=%x0
p:k4/egl_rel $EGL:0x7a00
EOF
	echo 1 > $T/events/k4/enable
	echo 1 > $T/tracing_on
	;;
aus)
	echo 0 > $T/tracing_on
	echo 0 > $T/events/k4/enable
	echo > $T/uprobe_events
	;;
zeigen)
	cat $T/trace
	;;
esac
