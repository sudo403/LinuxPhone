# Повторяемые офлайн-проверки ND45-A2

Новая ветка codex/nd45-a2 создана от 6c02e0b8. Контрольная oriole-safe-a2 осталась в другом рабочем дереве. Точный commit этой выдачи в REVISION. Ядро linux-gs101 0c13bcfaec931291f93dabf37da330ce8deed539, справочные дампы в port на ff523c1437d8649a3a1feb090233b46a1d229d9b. Семь патчей пакета и отдельный 0008 в lab/display. Его включает только --nd45-a2 и VM-тест.

Требуются локальные входы из предыдущих этапов, в том числе checkout linux-gs101, прежние DT-фикстуры, NDK 29, изолированный набор инструментов и стенд AOSP. Исходное дерево ядра и отдельный закрытый ключ разработки не входят в bundle. Сохранить ключ локально. Ниже только операции на ноутбуке. Воспроизводить сборку с новым X и чистым каталогом назначения, не поверх сдаваемого комплекта. Случайная соль AVB и автоматически созданный временный ключ подписей модулей влияют на бинарный результат.

Из Bash для чтения существующих результатов

```bash
export P="$HOME/Apps/LinuxPhone"
export Y="$P/work/display-usb" X="$P/work/display-fix" W="$P/work/no-ufs" T="$P/outputs/oriole-pid1-timer7"
export V="$P/outputs/oriole-display-fix" B="$P/work/no-ufs-avb"
export F="$X/src/oriole-safe-a2" K="$X/kbuild" ORIOLE_INPUTS="$P"
cd "$F"
export PYTHONPATH=.
python3 -m lab.display.timeline
python3 lab/display/handoff_replay.py
python3 lab/display/audit.py
O="$V" python3 lab/first/audit.py
(cd "$V" && sha256sum -c SHA256SUMS)
```

Последовательность для отдельного повторного стенда, с сохранением F и P. Сначала создать приватный новый X и указать новый путь V с тем же конечным именем. Параметры новой сборки не разрешают автоматически использовать её на телефоне.

```bash
set -euo pipefail
umask 077
export X=$(mktemp -d "$P/work/nd45-repeat.XXXXXXXX")
export K="$X/kbuild" V="$X/oriole-display-fix"
mkdir -p "$V/checks" "$X/vm"
python3 -c 'import os,pathlib,safe.prepare as p; p.configs(pathlib.Path(os.environ["X"])/"diagnostic","diagnostic")'
python3 -u -m safe.build_kernel "$X/diagnostic/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64" "$K" --nd45-a2
python3 lab/display/audit.py --only kernel
python3 -m lab.display.pack
python3 lab/display/audit.py --only images
python3 lab/display/screen_test.py "$V"
python3 lab/display/preview_test.py
python3 lab/display/usb_fixture.py
python3 lab/display/usb_pty.py "$V/monitor.py"
bash lab/display/final-vm.sh
bash lab/first/client_check.sh "$V"
python3 -m lab.display.fixtures
python3 lab/display/dummy-build.py
python3 lab/display/screen_vm.py Image-dummy test-loop "$X/results-loop"
grep 'Totals:' "$X/results-loop/screen-vm.log"
grep 'LOOPBACK PASS' "$X/results-loop/screen-vm.log"
bash lab/display/vm.sh fixture test-fault Image reboot "$X/results-fault.log"
python3 lab/display/screen_vm.py Image test-exit "$X/results-exit"
```

В выданной сборке Kbuild использовал отдельную копию дерева объектов A1 без modules-root и закрытых ключей. Для повторения с чистого листа достаточно показанной команды без копирования объектов. dummy-build.py использует Y для виртуального стенда. Для чистой сборки потребуется больше времени. Только VM содержит KUnit, dummy_hcd и host CDC. Все команды QEMU работают в bwrap с отдельным /dev.

Из F для регрессии с локальными закрытыми входами

~~~bash
ORIOLE_TEST_LUKS=1 ORIOLE_FACTORY="$P/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip" python3 -m unittest discover -v
~~~

Для сравнения пинов и проверки libavb используется lab/display/verify.py на первоначальном комплекте с его images.json. Не обновлять утверждённые контрольные суммы автоматически. Все дополнительные программы для фикстур вынесены за пределы боевого архива. Содержимое готового boot независимо распаковывает audit.py.
