#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
out=$HOME/Apps/LinuxPhone/work/ni03
cc -O2 -Wall -Wextra -Werror -DOFFLINE_GL bench03.c -o "$out/bench" $(pkg-config --cflags --libs egl glesv2 gbm libdrm) -lm
for width in 256 540 1080; do
 for backend in cpu gles; do
  timeout 180 bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --tmpfs /tmp --proc /proc --dev /dev --ro-bind "$out/bench" /bench --setenv LIBGL_ALWAYS_SOFTWARE 1 --setenv MESA_SHADER_CACHE_DISABLE true --setenv LP_NUM_THREADS 2 /bench "$backend" "$width"
 done
done
