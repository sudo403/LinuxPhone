#!/bin/bash
set -euo pipefail
cd gs-virt/initrd
chmod 755 init bin/*
find . -print0 | sort -z | cpio -o --quiet --null -H newc --owner=0:0 --reproducible |gzip -1n > ../initramfs
