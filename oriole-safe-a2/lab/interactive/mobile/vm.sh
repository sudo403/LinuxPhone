#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
source desktop/env.sh
cd "$W/src/oriole-safe-a2"
export PYTHONPATH=.:lab/interactive NI_VM_AUTO=1
exec python3 -Bu lab/interactive/vmwire03.py "$1" "$W/$2" "${@:3}"
