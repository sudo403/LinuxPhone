#!/bin/bash
set -eu
P=$(realpath "$(dirname "$0")/../../../..")
exec 9<"$P"
flock -sn 9 || exit 1
"$P/nura-clean" --check --need-gib "${NEED_GIB:-6}" --destination "$P/work/ni060"
setsid "$@" &
job=$!
trap 'kill -TERM -- "-$job" 2>/dev/null || :' EXIT
while kill -0 "$job" 2>/dev/null; do
  for ((i=0;i<28;i++)); do
    sleep 10
    kill -0 "$job" 2>/dev/null || break 2
  done
  "$P/nura-clean" --status 2>&1 | grep -E 'Metadata,DUP|Device unallocated|Global reserve'
  "$P/nura-clean" --check --need-gib 2 --destination "$P/work/ni060"
done
wait "$job"
trap - EXIT
