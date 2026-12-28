#!/bin/bash
set -euo pipefail
d=$1/bcmdhd-gs101
rev=fecace473f446620fde4786d2c2341e4d42e68f0
test "$(git -C "$d" rev-parse HEAD)" = "$rev"
mkdir "$2"
git -C "$d" archive "$rev" | tar -xf - -C "$2"
# The Google modular profile masks even ENODEV as success. In this isolated
# diagnostic build propagate the real errno and attempt registration only once.
python3 -IB - "$2" <<'PY'
from pathlib import Path
import sys
d=Path(sys.argv[1])
for file,prior,after in [
    ('Kbuild',b'\tDHDCFLAGS += -DDHD_MODULE_INIT_FORCE_SUCCESS\n',b''),
    ('dhd_linux.c', b'_dhd_module_init(void)\n{\n\tint err;\n\tint retry = POWERUP_MAX_RETRY;',
     b'_dhd_module_init(void)\n{\n\tint err;\n\tint retry = 0;')]:
    f=d/file
    data=f.read_bytes()
    if data.count(prior)!=1:
        raise ValueError(file)
    f.write_bytes(data.replace(prior,after))
PY
