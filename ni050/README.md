# Сборочная записка NI-05.1

Это сценарии для существующей локальной мастерской LinuxPhone. Они используют уже подготовленные и закреплённые компоненты прежних выпусков, в том числе локальные ключи. Одной копии публичного Git для повторения недостаточно. Проверка владельца описана в docs/HANDOFF.md. Сборка не входит в программу физических испытаний.

## Входы

- База Git 05089895b9c40ee479e3fe910dc67e9b1d86a68b. Документ ni04/HOTFIX.md фиксирует linux-gs101 1916756d14ca0433edbd45919662d26247eba5d9 и проверенную разницу с 0c13bcfaec931291f93dabf37da330ce8deed539 в CHANGELOG.md. Базовое подготовленное дерево work/ni0441/linux и конфигурация NI-04.4.1 целиком проверяются по ni04/kernel.inputs. Сценарий его получения находится в oriole-safe-a2/lab/interactive/ni04/kernel.sh. Ветвь включает native.patch, response.patch, response.h, cold.h, limits.h, производные параметры из policy.py и ni02-gpu.patch. Рабочие каталоги NI-04.4.1 не пересоздавать.
- Новые производные для UFS перечислены в storage/prepare.sh, включая оба встроенных заголовка. Для Wi-Fi добавление wifi/isolate.dtsi и распаковка git archive по ревизии wifi/source.sh. Подмена исходных файлов Kbuild ограничена пространством монтирования одного процесса. Сборки работают без сетевого доступа и общего кэша объектов.
- Нужны хост Arch с Bash, Python, Clang, GCC, bwrap, bc из work/bc, NDK 29.0.14206865, openssl, zstd, lz4, avbtool, mkbootimg, unpack_bootimg, cpio, dtc и инструменты существующего окружения A2. Также нужны каталог recovery и локальные материалы work/ni02, ni03, ni042, no-ufs, no-ufs-avb, display-fix, build2, live и проверенные выходные файлы прошлых выпусков. Используются sysroot NI-02, подписанные пакеты и готовая база Desktop 05.0 с локальной ведомостью work/ni050/mesa/gles1/overlay.sha256. ARM64-клиент жестов собирается отдельно. Нужны libwayland, libfdt, qemu-user и тестовая ARM64 VM NI-03. Названия и версии APK фиксируются после упаковки. Для HTML установлен Python Markdown.
- Сохраняются раздельные vmlinux, System.map и конфигурация в work/ni051/symbols. Для статических init Rescue и Storage сохраняется отдельный ELF, для DHD также Module.symvers и ELF до подписания. Полного DWARF у базового ядра нет. Секретные материалы не переносить в каталог выдачи.

## Порядок разработки

Ниже показан порядок для новой **изолированной копии мастерской** с размещением work/ni051/src и свободными путями назначения. Не запускать поверх готового выпуска. При нехватке места проверить отдельно свободные метаданные файловой системы. В локальном выпуске распакованная копия rootfs была временной. Вспомогательные образы и результаты VM должны оставаться вне дерева Git.

```bash
set -euo pipefail
umask 077
P=$HOME/Apps/LinuxPhone
w=$P/work/ni051
n=$w/src/ni050
o=$P/outputs/oriole-interactive-05.1
t=$(mktemp -d /dev/shm/ni051-k.XXXXXXXX)
cd "$n"
mkdir -p "$o"/{checks,reports,vm-tests/{gui,storage,persistent,wlan,network}} "$w"/{desktop-tree,symbols}
bash "$n/root.sh" "$(mktemp -d /dev/shm/ni051-root.XXXXXXXX)"
python3 -IB "$n/wifi/early.py" "$w/nura.sqfs" "$w/private-radio" > "$w/firmware-check.txt"
for profile in physical rescue storage-probe wifi-probe media; do
    bash "$n/kernel.sh" "$profile" "$t"
    bash "$n/assemble.sh" "$profile" "$t"
done
bash "$n/rescue/vm.sh" "$o/rescue"
bash "$n/storage/gate-vm.sh" "$t/storage-probe"
bash "$n/wifi/vm.sh"
python3 -IB media/vm.py
bash media/cpif.sh "$t/wifi-probe" "$t/cpif"
```

При несовпадении хеша Mesa или входного дерева выяснить причину. Смена компилятора может изменить машинный код. Привязки root03.digest и images.json формируются при упаковке кандидата и подлежат проверке вместе с изменениями исходников. Хеши и результаты смотреть в checks каждого каталога. Скрипты проверки виртуальных дисков и приложений описаны в соответствующих документах. Не переносить сырые журналы, содержимое виртуальных дисков и материалы лабораторной аутентификации в выпуск.

Каждый профиль создаёт новый подкаталог O=. Не переиспользуйте даже частично собранные каталоги после сбоев. При малом объёме tmpfs разделите профили между разными пустыми каталогами. В Media добавляется media/isolate.dtsi, для WLAN дополнительно собирается отдельное дерево BT. Ядро и модули проверяются до упаковки. Команды в этом разделе не запускают ADB или Fastboot.

## Испытания и выпуск

Из ni050 используйте инструкции в docs/PERSISTENT_SYSTEM.md, docs/USB_NETWORK.md, docs/WIFI.md, docs/USER_SECURITY.md и docs/USB_DEVELOPMENT.md. Отдельно проверьте storage/check.sh, media/check.py с пустым выходным каталогом и mesa/test-edge.py. Для проверки приложений выполните

~~~bash
taskset -c 0,2,4,6 python3 -B mesa/gui.py --await-attach --image "$w/nura.sqfs" --sha256 "$(cut -d' ' -f2 ../oriole-safe-a2/lab/interactive/root03.digest)"
~~~

Здесь номера CPU приведены для ноутбука владельца. Оставьте ресурсы QEMU, выполняйте эту проверку отдельно от тяжёлых компиляций. Сохраните в vm-tests только просмотренные снимки, числовые сводки и результаты. Для сборки отчёта из имеющегося закрытого снимка Android и ранее записанных журналов понадобятся inventory_report.py, replay51.py и растровый тест rescue/test-menu.c. Новое чтение телефона в сборку не входит.

При выпуске выполнить из ni050

~~~bash
python3 -IB release.py docs
python3 -IB report51.py "$o"
python3 -IB verify_release.py "$o"
~~~

Проверьте все изменения, включая привязки Desktop. После коммита, подтверждения origin и на чистом дереве выполните python3 -IB release.py final. Этот шаг записывает REVISION и внешнюю привязку Desktop. Последующие изменения требуют новой проверки. Завершите через ./nura-run check и --dry-run для desktop, rescue, storage-probe, connectivity, wifi-probe и media из корня комплекта.
