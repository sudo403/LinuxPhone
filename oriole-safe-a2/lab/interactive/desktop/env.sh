set -eu
P=${P:-$HOME/Apps/LinuxPhone}
W=${NI342_TREE:-$P/work/ni0342}
R=$W/root
B=$P/outputs/oriole-live
H=$P/work/live/hostdb
D=$P/work/build2
sq(){ "$H/lib/ld-musl-x86_64.so.1" --library-path "$H/usr/lib:$H/lib" "$H/usr/bin/$1" "${@:2}"; }
