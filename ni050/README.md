# Сборочная записка NI-05.0

Это сценарии для существующей локальной мастерской LinuxPhone. Они используют уже подготовленные и закреплённые компоненты прежних выпусков, в том числе локальные ключи. Одной копии публичного Git для повторения недостаточно. Проверка владельца описана в docs/HANDOFF.md. Сборка не входит в программу физических испытаний.

## Входы

- База Git af1ed51391e4c4b1ef55266c768347eadab48190. Документ ni04/HOTFIX.md фиксирует linux-gs101 1916756d14ca0433edbd45919662d26247eba5d9 и проверенную разницу с 0c13bcfaec931291f93dabf37da330ce8deed539 в CHANGELOG.md. Базовое подготовленное дерево work/ni0441/linux и конфигурация NI-04.4.1 целиком проверяются по ni04/kernel.inputs. Сценарий его получения находится в oriole-safe-a2/lab/interactive/ni04/kernel.sh. Ветвь включает native.patch, response.patch, response.h, cold.h, limits.h, производные параметры из policy.py и ni02-gpu.patch. Рабочие каталоги NI-04.4.1 не пересоздавать.
- Новые производные для UFS перечислены в storage/prepare.sh, включая оба встроенных заголовка. Для Wi-Fi добавление wifi/isolate.dtsi и распаковка git archive по ревизии wifi/source.sh. Подмена исходных файлов Kbuild ограничена пространством монтирования одного процесса. Сборки работают без сетевого доступа и общего кэша объектов.
- Нужны хост Arch с Bash, Python, Clang, GCC, bwrap, bc из work/bc, NDK 29.0.14206865, openssl, zstd, lz4, avbtool, mkbootimg, unpack_bootimg, cpio, dtc и инструменты существующего окружения A2. Также нужны каталог recovery и локальные материалы work/ni02, ni03, ni042, no-ufs, no-ufs-avb, display-fix, build2, live и проверенные выходные файлы прошлых выпусков. Для Mesa необходимы архив, sysroot и host tools NI-02, patchelf, meson, ninja и пакеты из alpine.lock. Названия и версии APK фиксируются после упаковки. Для HTML установлен Python Markdown.
- Сохраняются раздельные vmlinux, System.map и конфигурация в work/ni050/symbols. Для статических init Rescue и Storage сохраняется отдельный ELF, для DHD также Module.symvers и ELF до подписания. Полного DWARF у базового ядра нет. Секретные материалы не переносить в каталог выдачи.

## Порядок разработки

Ниже показан порядок для новой **изолированной копии мастерской** с размещением work/ni050/src и свободными путями назначения. Не запускать поверх готового выпуска. При нехватке места проверить отдельно свободные метаданные файловой системы. В локальном выпуске распакованная копия rootfs была временной. Вспомогательные образы и результаты VM должны оставаться вне дерева Git.

```bash
set -euo pipefail
umask 077
P=$HOME/Apps/LinuxPhone
w=$P/work/ni050
n=$w/src/ni050
o=$P/outputs/oriole-interactive-05.0
t=$(mktemp -d)
mkdir -p "$o"/{checks,reports,vm-tests} "$w"/{desktop-tree,symbols}
W=$w/mesa/gles1 bash "$n/mesa/build.sh"
bash "$n/root.sh" "$w/desktop-tree"
python3 -IB "$n/wifi/firmware.py" "$P" "$w/private-firmware" > "$w/firmware-check.txt"
for profile in physical rescue storage-probe wifi-probe; do
    bash "$n/kernel.sh" "$profile" "$t"
    bash "$n/assemble.sh" "$profile" "$t"
done
bash "$n/rescue/vm.sh" "$o/rescue"
bash "$n/storage/gate-vm.sh" "$t/storage-probe"
bash "$n/wifi/vm.sh"
```

При несовпадении хеша Mesa или входного дерева выяснить причину. Смена компилятора может изменить машинный код. Привязки root03.digest и images.json формируются при упаковке кандидата и подлежат проверке вместе с изменениями исходников. Хеши и результаты смотреть в checks каждого каталога. Скрипты проверки виртуальных дисков и приложений описаны в соответствующих документах. Не переносить сырые журналы, содержимое виртуальных дисков и материалы лабораторной аутентификации в выпуск.

При выпуске сохранить отобранные итоги в vm-tests, профильные Markdown и docs в корне выдачи, rescue/README.md под именем RECOVERY.md. Включить переносимый архив recovery-kit и проверить после распаковки. Отчёт строится через python3 -B ni050/report.py с путём каталога выдачи. Зафиксировать проверенные изменения в Git, сверить origin и сформировать список изменений и коммитов. Только при чистом дереве запустить python3 -IB ni050/release.py final из work/ni050/src. Этот шаг фиксирует REVISION и внешнюю привязку Desktop. После него любые изменения требуют повторной проверки. Последний контроль включает nura-run check и четыре --dry-run без USB.
