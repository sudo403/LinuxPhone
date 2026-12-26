#!/bin/bash
set -eu
cd "$HOME/Apps/LinuxPhone/work/ni037n/src/research/native"
exec /usr/bin/python3 -Bu run.py "$@"
