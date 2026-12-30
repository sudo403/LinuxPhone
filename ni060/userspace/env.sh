set -eu -o pipefail
umask 077
n=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
w=$(realpath "$n/../../..")
p=$(realpath "$w/../..")
b=$w/user-build
o=$p/outputs/oriole-interactive-06.0/userspace
export P=$p NI35_TREE=$b/clean61
desktop=$w/src/oriole-safe-a2/lab/interactive/desktop
source "$desktop/env.sh"
old=$p/outputs/oriole-interactive-05.2/connectivity/nura.sqfs
mkdir -p "$o" "$b" "$W"
chmod 700 "$o" "$b"
