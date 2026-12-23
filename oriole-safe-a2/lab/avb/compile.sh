#!/bin/bash
set -euo pipefail
cd "$B/avb"
test "$(git rev-parse HEAD)" = 0008bdd99e5fb385dfdc1d94c84e065eed271fc9
git diff --quiet HEAD -- libavb
gcc -std=gnu11 -DAVB_COMPILATION -DAVB_ENABLE_DEBUG -I. -Ilibavb -Ilibavb/crypto -O2 \
  libavb/*.c libavb/crypto/*.c "$F/lab/avb/model.c" -o "$B/model"
