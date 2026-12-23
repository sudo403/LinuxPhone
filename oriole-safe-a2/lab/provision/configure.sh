#!/bin/bash
set -eu
cp ../fork/lab/provision/guest-config guest/initrd/overlay/etc/oriole-lab-build
python3 split_vm.py
bash pack.sh
