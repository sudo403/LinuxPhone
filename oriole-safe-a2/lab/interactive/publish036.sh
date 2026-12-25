#!/bin/bash
# Local artifact publication only. No device, NM or server operations.
set -euo pipefail
umask 077
A=$(realpath "${1:?validated candidate directory}")
ram=$(realpath "${2:?RAM QEMU evidence directory}")
persistent=$(realpath "${3:?persistent QEMU evidence directory}")
source "$(dirname "$0")/env.sh"
cd lab/interactive
[[ -f $A/checks/audit03.txt && ! -e $V && ! -L $V ]]
[[ -z $(git status --porcelain) ]]
cmp images.json "$A/images.json"
cmp root03.digest "$A/root03.digest"
base="$P/outputs/oriole-interactive-03.5.2"
for f in Image Image.lz4 vendor_boot.img bootconfig vendor.cpio.lz4 gs101-oriole.dtb ram-overlays.img kernel.config mesa-runtime.sha256;do cmp "$base/$f" "$A/$f";done
python3 -B validate036.py "$A" "$X/checks" "$ram" "$persistent"
dest=$V
stage=$(mktemp -d "$P/outputs/.ni036.XXXXXXXX")
V=$stage/oriole-interactive-03.6
cp -a --reflink=auto "$A" "$V"
cp ni036/*.md "$V/"
cp nura-run report.py gpu_report.py monitor.py diagnosis35.py stability351.py power352.py "$V/"
mkdir -p "$V/screenshots"
# The integrator provides ONLY selected VM PNGs, never auth/raw serial/credentials.
cp "$X/checks/public-screenshots/"{network,desktop-after,browser-lab,canvas,webgl,osk}.png "$V/screenshots/"
for f in wire036.json immutable.json root-critical-unchanged.json target-network.json qemu-system-summary.json transitions-resource.json transitions.log arm64.log power-shell.log child.log cli-help.txt validation036.json tested-source.json repository-unit-summary.json;do cp "$X/checks/$f" "$V/checks/";done
cp "$X/checks/timing-accepted.log" "$V/checks/timing036.log"
cp "$X/checks/network-final36.log" "$V/checks/network-unit.log"
cp "$X/checks/package-accepted.log" "$V/checks/packages-unit.log"
python3 -B - "$V/index.html" <<'PY2'
from pathlib import Path
import sys
page = Path('ni036/index.html').read_text().replace('../../../../research/','src/research/')
shots = (('desktop-after', 'Phosh после смены образа'), ('network', 'Сеть без подключения'),
         ('browser-lab', 'Firefox · Browser Lab'), ('canvas', 'Canvas 2D'),
         ('webgl', 'WebGL · программный контекст'), ('osk', 'Экранная клавиатура'))
gallery = '<section><h2>Снимки QEMU ARM64</h2><div class="grid">'
for name, title in shots:
    path = 'screenshots/' + name + '.png'
    gallery += f'<a href="{path}"><img loading="lazy" src="{path}" alt="{title}"><br>{title}</a>'
gallery += '</div><p><a href="checks/validation036.json">Результаты и хеши снимков</a></p></section>'
Path(sys.argv[1]).write_text(page.replace('<footer>', gallery + '<footer>'))
PY2
mkdir "$V/src"
git -C "$F/.." archive HEAD oriole-safe-a2 research/permanent-installation README.md | tar -x -C "$V/src"
git rev-parse HEAD > "$V/REVISION"
cd "$V"
find . -type f ! -path ./SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum SHA256SUMS
mv -Tn "$V" "$dest"
[[ ! -e $V ]]
rmdir "$stage"
cd "$dest"
./nura-run check
