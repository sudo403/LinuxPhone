# Повторяемые офлайн-проверки ND45-A1

Исходники находятся в ветке oriole-safe-a2 монорепозитория LinuxPhone. Отдельный рабочий каталог создан от 14aa2dda. Базовый main уже содержит предыдущий проект в подкаталоге oriole-safe-a2. Историческая ветка local-oriole-history с 78924177 осталась локальной, история в origin не переписана.

Требуются локальные входы из предыдущих этапов, в том числе checkout linux-gs101, прежние DT-фикстуры, NDK 29, изолированный набор инструментов и стенд AOSP. Исходное дерево ядра и отдельный закрытый ключ разработки не входят в bundle. Сохранить ключ локально. Ниже только операции на ноутбуке. Воспроизводить сборку с новым X и чистым каталогом назначения, не поверх сдаваемого комплекта. Случайная соль AVB и автоматически созданный временный ключ подписей модулей влияют на бинарный результат.

Из Bash для чтения существующих результатов

```bash
export P="$HOME/Apps/LinuxPhone"
export X="$P/work/display-usb" W="$P/work/no-ufs" T="$P/outputs/oriole-pid1-timer7"
export V="$P/outputs/oriole-display-usb" B="$P/work/no-ufs-avb"
export F="$X/src/oriole-safe-a2" K="$X/kbuild" ORIOLE_INPUTS="$P"
cd "$F"
export PYTHONPATH=.
python3 -m lab.display.timeline
python3 lab/display/audit.py
O="$V" python3 lab/first/audit.py
(cd "$V" && sha256sum -c SHA256SUMS)
```

Последовательность для отдельного повторного стенда, с сохранением F и P. Сначала создать приватный новый X и указать новый путь V с тем же конечным именем. Параметры новой сборки не разрешают автоматически использовать её на телефоне.

```bash
set -euo pipefail
umask 077
export X=$(mktemp -d "$P/work/nd45-repeat.XXXXXXXX")
export K="$X/kbuild" V="$X/oriole-display-usb"
mkdir -p "$V/checks" "$X/vm"
python3 -c 'import os,pathlib,safe.prepare as p; p.configs(pathlib.Path(os.environ["X"])/"diagnostic","diagnostic")'
python3 -u -m safe.build_kernel "$X/diagnostic/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64" "$K"
python3 lab/display/audit.py --only kernel
python3 -m lab.display.pack
python3 lab/display/audit.py --only images
python3 lab/display/screen_test.py "$V"
python3 lab/display/usb_fixture.py
python3 lab/display/usb_pty.py "$V/monitor.py"
bash lab/display/final-vm.sh
bash lab/first/client_check.sh "$V"
python3 -m lab.display.fixtures
python3 lab/display/dummy-build.py
python3 lab/display/screen_vm.py Image-dummy test-loop "$X/results-loop"
grep 'LOOPBACK PASS' "$X/results-loop/screen-vm.log"
lz4 -qdc "$T/Image.lz4" >"$X/vm/Image-pre"
bash lab/display/vm.sh fixture test-fault Image-pre reboot "$X/results-fault.log"
python3 lab/display/screen_vm.py Image-pre test-exit "$X/results-exit"
```

Для сравнения пинов и проверки libavb используется lab/display/verify.py на первоначальном комплекте с его images.json. Не обновлять утверждённые контрольные суммы автоматически. Все дополнительные программы для фикстур вынесены за пределы боевого архива. Содержимое готового boot независимо распаковывает audit.py.
