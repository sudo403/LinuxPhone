#!/bin/bash
set -eu
source "$(dirname "$0")/env.sh"
export X="$X/physical-vm"
export NI_SOAK=1
python3 lab/interactive/qemu.py Image ni "$X/soak"
