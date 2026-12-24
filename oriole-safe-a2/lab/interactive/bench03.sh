#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
r=$HOME/Apps/LinuxPhone/work/ni03/desktop/root
umask 022
bash gpu-cc.sh -std=gnu11 -Wall -Werror bench03.c -o "$r/opt/ni03-gbm/bench"
cat > "$r/usr/local/bin/nura-bench" <<'SH'
#!/bin/sh
export LD_LIBRARY_PATH=/opt/ni03-gbm EGL_PLATFORM=gbm MESA_SHADER_CACHE_DISABLE=true
exec /opt/ni03-gbm/bench "$@"
SH
chmod 755 "$r/usr/local/bin/nura-bench"
