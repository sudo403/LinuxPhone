#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
python3 lab/interactive/usb_pty.py
python3 lab/interactive/kernel/power_test.py "$P/work/ni03/linux" "$K"
python3 lab/interactive/host_test.py
python3 lab/interactive/transition_test.py
clang -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all -O2 lab/interactive/thermal_test.c -o "$X/thermal"
"$X/thermal"
python3 lab/interactive/test_delivery03.py
python3 lab/interactive/power03/test_report.py
python3 lab/interactive/test_launcher03.py
python3 lab/interactive/test_channel31.py
clang -O2 -fsanitize=undefined -fno-sanitize-recover=all lab/interactive/check31.c -o "$X/check31"
"$X/check31"
python3 lab/interactive/simulate.py "$X/render"
echo PASS
python3 lab/interactive/test32.py
python3 lab/interactive/test33.py
python3 lab/interactive/test34.py
python3 lab/interactive/test341.py
clang -O2 -fsanitize=undefined -fno-sanitize-recover=all lab/interactive/test342.c -o "$X/test342"
"$X/test342"
python3 lab/interactive/test342.py
clang -O2 -Wall -fsanitize=undefined,address -fno-sanitize-recover=all lab/interactive/test35.c -o "$X/test35"
(cd "$(mktemp -d "$X/test35.XXXXXXXX")"; "$X/test35")
python3 lab/interactive/test35.py
