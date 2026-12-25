#!/bin/bash
# Offline CPUFreq tests. Original pinned code is materialized only in private work.
set -euo pipefail
source "$(dirname "$0")/env.sh"
export PYTHONPATH="$F"
cd lab/interactive
mkdir -p "$X/checks"
d=$(mktemp -d "$X/checks/baseline.XXXXXXXX")
git show 8e1528fa9b586acb94149297b72ca74416a94898:oriole-safe-a2/lab/interactive/thermal35.h > "$d/original.h"
flags=(-O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all)
clang "${flags[@]}" "-DORIGINAL352=\"$d/original.h\"" test352_reproduce.c -o "$d/original"
"$d/original" > "$X/checks/baseline-reproduction.log"
clang "${flags[@]}" test352.c -o "$X/checks/transitions352"
python3 -B - "$X/checks/transitions352" "$X/checks/transitions.log" "$X/checks/transitions-resource.json" <<'PY'
import resource,subprocess,sys,time,json
before=resource.getrusage(resource.RUSAGE_CHILDREN);t=time.perf_counter()
with open(sys.argv[2],'w') as out:subprocess.run([sys.argv[1]],stdout=out,stderr=subprocess.STDOUT,check=True)
after=resource.getrusage(resource.RUSAGE_CHILDREN)
open(sys.argv[3],'w').write(json.dumps(dict(wall_s=time.perf_counter()-t,cpu_s=after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,peak_rss_kib=after.ru_maxrss,virtual_time=True,physical_device_used=False),indent=2)+'\n')
PY
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang -static -O2 -Wall -Wextra -Werror test352.c -o "$X/checks/transitions352.arm64"
LD_LIBRARY_PATH="$P/work/ni02/mesa/host/usr/lib" "$P/work/ni02/mesa/host/usr/bin/qemu-aarch64" "$X/checks/transitions352.arm64" > "$X/checks/arm64.log"
python3 -B test351_power.py > "$X/checks/power-shell.log"
clang "${flags[@]}" -ffunction-sections -fdata-sections -Wl,--gc-sections test351_child.c -o "$X/checks/child352"
"$X/checks/child352" > "$X/checks/child.log"
if [[ -n ${NI352_LOG:-} ]];then python3 -B test352_reports.py > "$X/checks/reports.log";fi
echo 'PASS CPUFreq352 original reproduction, ASan/UBSan, ARM64, Power script and freshness regressions'
