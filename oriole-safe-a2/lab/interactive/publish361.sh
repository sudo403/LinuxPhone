#!/bin/bash
# Package only the offline host delta over the immutable, independently verified kit.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
P=$HOME/Apps/LinuxPhone
base=$P/outputs/oriole-interactive-03.6
dest=$base.1
[[ $PWD == "$P/work/ni0361/src/oriole-safe-a2/lab/interactive" && ! -e $dest && ! -L $dest ]]
[[ -z $(git status --porcelain) ]]
[[ $(cat "$base/REVISION") == 9e2f326c0fbce5a2431baeff6ba6850232b06251 ]]
[[ $(sha256sum "$base/SHA256SUMS" | cut -d' ' -f1) == 391b62ec0c4c36e1580d03116afe14c53dc9380477f2bf28b62ddd2855f32039 ]]
(cd "$base"; sha256sum -c --quiet --strict SHA256SUMS)
stage=$(mktemp -d "$P/outputs/.ni0361.XXXXXXXX")
kit=$stage/kit
cp -a --reflink=auto "$base" "$kit"
# Preserve the original build evidence and distinguish host from image provenance.
mv "$kit/REVISION" "$kit/IMAGE_REVISION"
mv "$kit/FIRST_TRIAL.md" "$kit/FIRST_TRIAL_036.md"
mv "$kit/index.html" "$kit/NI036.html"
cp FIRST_TRIAL_361.md "$kit/FIRST_TRIAL.md"
cp nura-run stability351.py report.py power352.py "$kit/"
git -C ../../.. archive --format=tar --prefix=src/ HEAD:oriole-safe-a2/lab/interactive | tar -xf - -C "$stage"
cp -a "$stage/src/." "$kit/src/oriole-safe-a2/lab/interactive/"
git rev-parse HEAD > "$kit/REVISION"
cat > "$kit/index.html" <<'HTML'
<!doctype html><html lang="ru"><meta charset="utf-8"><title>NI‑03.6.1</title>
<style>body{max-width:48rem;margin:8vh auto;background:#10212b;color:#e2eff5;font:18px/1.65 system-ui;padding:1rem}a{color:#72edcf}</style>
<h1>NI‑03.6.1 · Power Probe</h1>
<p>Проверка исходной телеметрии на ноутбуке. Физическая проба этой ревизии ещё не выполнена. Сетевые режимы закрыты.</p>
<p><a href="FIRST_TRIAL.md">Порядок и условия остановки</a> · <a href="NI036.html">Отчёт исходной сборки</a></p>
</html>
HTML
for f in boot.img vendor_boot.img nura.sqfs Image gs101-oriole.dtb kernel.config mesa-runtime.sha256;do cmp "$base/$f" "$kit/$f";done
cd "$kit"
find . -type f ! -path ./SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum --strict --quiet -c SHA256SUMS
mv -Tn "$kit" "$dest"
[[ ! -e $kit ]]
cd "$dest"
./nura-run check
sha256sum SHA256SUMS
