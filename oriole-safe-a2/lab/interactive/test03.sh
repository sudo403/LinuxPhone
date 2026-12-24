#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
python3 lab/interactive/usb_pty.py
python3 lab/interactive/kernel/power_test.py "$X/linux" "$K"
python3 lab/interactive/host_test.py
python3 lab/interactive/transition_test.py
clang -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all -O2 lab/interactive/thermal_test.c -o "$X/thermal"
"$X/thermal"
python3 lab/interactive/test_delivery03.py
python3 lab/interactive/power03/test_report.py
echo PASS
