#!/bin/bash
# Kernel overlay for the BCM4389 C1 on the oriole connectivity image only.
set -euo pipefail
python3 -IB "$(dirname "$0")/prepare.py" "$@"
