# Диагностическое ядро oriole A2 без UFS

[План испытания](FIRST_BOOT.md) и [разбор Fastboot](ABL_A2.md) относятся только к этому комплекту. Три передаваемых файла закреплены в images.json. Никакие файлы из checks, тестовые DTB виртуальной машины или промежуточные сборки не предназначены для телефона.

## Результаты

* Linux 7.3.10-gs101-a2-diagnostic на основе исходной версии GS101 1916756d14ca0433edbd45919662d26247eba5d9 и патчей ветки. Сборка Image, oriole DTB, модулей и modules_install завершилась с кодом 0. 17 предупреждений в ST FTS и BCM47765, включая 16 о прототипах и одно о непроверенном возврате из функции копирования. Установка новых прошивок контроллера сенсора при probe ранее выключена. Предупреждения не являются доказательством работоспособности на плате.
* CONFIG_SCSI_UFSHCD=n и CONFIG_PHY_SAMSUNG_UFS=n. Опции UFS platform/Exynos/crypto недоступны. В составе ядра, System.map, Module.symvers, встроенных и внешних списках модулей, modinfo и aliases проверено отсутствие драйверов. Системные таблицы тактирования SoC и выключенные DT-узлы могут содержать названия UFS. Ядро сохраняет общие SCSI и USB, поддержка USB-накопителей, UAS и экспорта диска в первом профиле выключена. Модули не включаются в ramdisk. CONFIG_MODULE_SIG_FORCE=y, PID 1 блокирует дальнейшую загрузку модулей через modules_disabled. Проверены ABI, подпись и зависимости 760 собранных модулей. Закрытый ключ остаётся в защищённом рабочем каталоге, его нет в поставке.
* Рабочие файлы v4 разобраны двумя путями, проверены поля заголовков, выравнивание, расположение секций и побайтовое совпадение после unpack_bootimg. Ядро и оба ramdisk сжаты LZ4 legacy. Generic содержит /init, BusyBox и клиент журнала. Vendor содержит отдельный контрольный файл, а также поставляет DTB и bootconfig через vendor_boot. Никакого Android rootfs, доступа к служебным данным, shell для хоста или автозапуска SquashFS.
* После упаковки из файлов извлечены реальные ядро и ramdisk. В QEMU virt загружен Image, без моделирования ABL. Сначала необработанный дамп дерева virt дал пустую консоль. После перепаковки DTB через dtc и настройки PL011 результаты записаны в checks. Проверено четыре сценария. В single.log при отсутствии vendor-фрагмента получен STOP vendor-fragment. В foreign.log с обычной virt и обоими фрагментами получен STOP board. В no-overlay.log на синтетической плате без метки получен STOP overlay. В fixture.log виртуальная плата с дополнительной тестовой совместимостью, меткой и отключёнными узлами позволила проверить полный путь до ожидания UDC. xHCI и HID распознали клавиатуру и планшет. После 30 секунд ожидания отсутствующего контроллера гаджета получен STOP udc. Код 124 в qemu.log — заданная внешняя остановка QEMU после фиксации STOP, поскольку PID 1 не перезагружается. Сама QEMU не доказывает работу USB-C, роли питания, DWC3 или CDC ACM на GS101.
* Итоговые файлы через установленный клиент Fastboot переданы изолированному TCP-приёмнику без изменения байтов. Проверены 46 тестов ветки, 52 файла прежнего комплекта и 26 файлов Live. Старые файлы не менялись. Сборщик мониторинга скопирован без изменений. Отдельный Live с Phosh, передачей SquashFS и OverlayFS остаётся на ядре Development со встроенным UFS. Нельзя заменять в нём ядро или подставлять модули диагностической версии.

## Повторение локальной сборки

Сборочная машина и зависимости описаны в LAB_BUILD.md основной ветки. В каталоге P остаются linux-gs101, диагностические входы, архив recovery, work/ram-review с заводскими dtbo.img и vendor_boot.img, две контрольные базы work/build2/stock и QEMU в work/build2/hostdb. Для нового запуска нужен новый каталог работы и отдельный каталог выдачи. Показаны только операции на ПК. Воспроизводимость хешей ядра между новыми сборками не предполагается из-за нового ключа. Не менять закреплённые значения ради прохождения проверок.

```bash
set -euo pipefail
umask 077
export P="$HOME/Apps/LinuxPhone"
export F="$P/oriole-safe-a2" ORIOLE_INPUTS="$P"
export W=$(mktemp -d "$P/work/probe.XXXXXXXX")
export O=$(mktemp -d "$P/outputs/probe.XXXXXXXX")
export K="$W/kbuild"
cd "$F"
export PYTHONPATH="$F"
mkdir "$O/checks" "$W/vm"
python3 -c 'from safe.prepare import configs; from pathlib import Path; import os; configs(Path(os.environ["W"])/"diagnostic","diagnostic")'
python3 -m safe.build_kernel "$W/diagnostic/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64" "$K"
python3 lab/first/audit.py
python3 lab/first/abl.py
bash lab/first/compare_tree.sh
python3 lab/first/pack.py
bash lab/first/client_check.sh "$O"
bash lab/first/vm.sh
```

Результаты тестов сравнить с набором outputs/oriole-no-ufs. Для физических проверок safe.first_probe использует единственный согласованный набор images.json в исходной ветке. Аппаратное испытание в эти команды не входит.
