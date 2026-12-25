#!/bin/bash
# Historical control. Only the isolated no-op DRM shim, never the device.
set -euo pipefail
cd "$(dirname "$0")"
source desktop/env.sh
m=$P/work/ni02/mesa
d=$(mktemp -d "$W/replay.XXXXXXXX")
bash gpu-cc.sh reproduce34.c -o "$d/old"
bash gpu-cc.sh -DREAL34 test34.c -o "$d/new"
cd "$m"
sed '/case DRM_CAP_PRIME:/a\      gc->value = 3; return 0;' mesa-26.3.2/src/drm-shim/device.c > "$d/device.c"
python3 - "$d" <<'PY'
import sys,json,subprocess,shlex
d=sys.argv[1]
args=shlex.split(next(x['command'] for x in json.load(open("arm/compile_commands.json")) if x['file'].endswith('/pan_model.c')))
args=args[:args.index('-MD')]
args += ['-I../mesa-26.3.2/include','-Doff64_t=off_t','-fno-color-diagnostics','-I../mesa-26.3.2/src/drm-shim','-I../sysroot/usr/include/libdrm','-shared','-fPIC','-Wl,-z,defs','-o',d+'/shim.so','shim.c',d+'/device.c','../mesa-26.3.2/src/panfrost/drm-shim/panfrost_noop.c','src/util/libmesa_util.a','src/c11/impl/libmesa_util_c11.a','-ldrm','-lstdc++','-lz','-lm']
subprocess.run(args,cwd='arm',check=True)
PY
ulimit -c 0
run_fixture(){
 local binary=$1 backend=$2 expected=$3 rc=0
 timeout 20s bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --symlink usr/lib /lib \
 --symlink usr/lib /lib64 --ro-bind "$PWD/host/usr" /host \
 --ro-bind "$R" /guest --ro-bind "$d/$binary" /test --ro-bind "$d/shim.so" /shim.so --dev /dev --proc /proc --tmpfs /tmp --chdir /tmp \
 --clearenv --setenv LD_LIBRARY_PATH /host/lib /host/bin/qemu-aarch64 \
 -L /guest -E LD_LIBRARY_PATH=/opt/ni03-gbm:/usr/lib:/lib -E GBM_BACKENDS_PATH="$backend" -E LD_PRELOAD=/shim.so -E PAN_GPU_ID=9202 /test >"$d/$binary.out" || rc=$?
 cat "$d/$binary.out"
 test "$rc" = "$expected"
 if [[ $binary == old ]];then grep -q 'symbol=dri2_map_image .*null-context=1' "$d/old.out";fi
}
run_fixture old /usr/lib/gbm 139
run_fixture old /opt/ni03-gbm/gbm 139
run_fixture new /opt/ni03-gbm/gbm 62
