# Источники и сборка

## Как разделена ответственность

|Подсистема|Исходная реализация|Изменения NI-06.0|
|---|---|---|
|Платформа|[Документация порта Rocho-EL-Locho](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/tree/b31ea407459288e702c2dd048519a6cb49979efa), [рецепты](https://github.com/Rocho-EL-Locho/pmaports-oriole/tree/5503e040a1a3ddf42f73195837679120f58cc2ce)|Фиксированный срез device-google-oriole 6-r74. Сборка сравнения использует опубликованные пакеты на подготовленной гостевой базе без установочных скриптов. Оригинальный установщик порта не запускался|
|Ядро и DT|[linux-gs101 r339](https://github.com/Rocho-EL-Locho/linux-gs101/tree/aa3faa189b75408646eec0577bb38f0eaab7cc2e), GPL-2.0-only по рецепту. BCMDHD 1.4 и CPIF 1.1 из того же среза|Исходники ядра неизменны. Отдельный профиль конфигурации, проверка подписей, исправление графа зависимостей через depmod, чистый O=. Дельта опций в config-delta.json|
|Службы|oriole-system 1.12.0, модем 1.3.0, AoC, Phosh, камера, датчики, GNSS, отпечаток. Рецепты GPL-3.0-or-later, для GNSS и отпечатка также GPL-2.0-only|Локальная упаковка make install. В userspace/integrate.py условия запуска, запрет автоматического подтверждения слота, калибровки, выбор сети, вход и доступ по USB|
|Зависимости|[oriole-packages](https://github.com/Rocho-EL-Locho/oriole-packages/tree/05a2de8f19cbdf4a5248060e27e6e8efe3a639c0), Alpine, postmarketOS, systemd|Зафиксированные бинарные форки NetworkManager r104, FFmpeg r107 и libcamera r56. Пакеты сторонних проектов сохраняют собственные лицензии из APK. Источники, версии и хеши в DEPENDENCIES.lock, reference/packages.json, userspace/SERVICES.json и FORKS.json|
|Графика|Phosh и Phoc, Mesa и Panfrost, NI-05.1 и NI-05.2|У Nura сохранены nura-edge, графические параметры GBM, локаль, оболочка, USB и ограничения доступа. В основной системе Mesa 26.3.2. В сравнительной — 26.3.3-r100|
|Загрузка|mkbootimg, avbtool, oriole-fde и unl0kr, исходные модули NI-05.2|Собственный PID 1, профили, контроль SHA-256, отдельный ранний Rescue и контроллер файлового тома. Старые скрипты прямого обновления ядра исключены|
|Закрытые файлы|Google A2, [официальные образы](https://developers.google.com/android/images#oriole), локальный oriole-android-parts|Отдельные 11 APK, перечень в userspace/FIRMWARE_MANIFEST.json и FACTORY_COMPATIBILITY.md. Сами файлы, приватные ключи и образы не входят в Git. Права на распространение не проверены|

Переход от r335 (1916756d14ca0433edbd45919662d26247eba5d9) к r339 захватывает изменения r337 для P9412, S2MPG11, термисторов, пределов зарядки, OIS и вспышки, r338 для GPU и шага строки CSIS, r339 для завершающего нуля bootconfig и поздней инициализации индикатора заряда. Старые экспериментальные запреты UFS и PCIe в профиль Nura не перенесены. Общая работа порта не доказывает пригодность новых версий на A2. В частности, в [инструкции порта](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/b31ea407459288e702c2dd048519a6cb49979efa/docs/install.md) меняется vbmeta. Запись boot LU и devinfo ради отметки успешного слота исключена с учётом [аварии загрузчика](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/b31ea407459288e702c2dd048519a6cb49979efa/docs/2026-12-21-slot-merker-rettung.md).

## Условия повторения

Сценарии рассчитаны на эту мастерскую Linux x86-64 с Btrfs и reflink. Требуются Python 3.12+ с Markdown и Pillow, Node.js для проверки JavaScript, GNU make, компиляторы GCC и Clang, Android NDK 29.0.14206865, binutils, OpenSSL, kmod, bubblewrap, cpio, lz4, zstd, mkbootimg и unpack_bootimg, dtc, squashfs-tools, e2fsprogs, systemd-analyze, apk и изолированные QEMU system/user. Обычный git clone недостаточен. Используйте чистые каталоги результатов в отдельной подготовленной мастерской. Не перезаписывайте текущий выпуск.

Нужны стабильные входы work/dependencies/{gs101-r339,guest,mesa,qmods,rescue-base,signing,vm}, work/build2, work/no-ufs, work/no-ufs-avb, work/bc и distfiles. В gs101-r339 размещаются три архива из APKBUILD и чистое дерево linux-gs101-7.3.11-r339 без generated и .config. Проверяются SHA-512 и каждый файл. Сохранить закрытые ключи подписи модулей и локального тестового AVB отдельно. Из 05.2 используются connectivity/nura.sqfs, Rescue, правила доступа и контрольная сумма клиента. Для сравнения нужны также конфигурации 05.1 и 05.2. Общие входы используются только для чтения после подготовки.

В work/ni060/donor поместить чистые checkout документации и pmaports-oriole из lock под именами репозиториев, а также файлы ИМЯ.refs с результатами git ls-remote --tags для отмеченных тегами исходников, включая развёрнутые ссылки. В distfiles или user-build нужны архивы восьми служб по рецептам. В корне требуется oriole-android-parts 7c49729c17dac70f00fdfa52b0e3499d0a30d4c8, в recovery проверенный заводской ZIP A2. Новый локальный ключ APK изменит хеши. Подвижные зеркала edge требуют сохранения индексов и самих APK. Не подменяйте отсутствующие версии близкими.

## Порядок сборки

Команды Bash ниже рассчитаны на новое дерево work/ni060/src на этой ветке. При новом запуске пересчитать пик для текущего кэша. Оценка 18 ГиБ при возобновлении относится к последовательным этапам с подготовленными общими входами. Запас SSD сверх оценки составляет 30 ГиБ. Между длительными этапами повторять проверку Btrfs.

```bash
set -euo pipefail
P=$HOME/Apps/LinuxPhone
cd "$P"
./nura-clean --check
./nura-clean --status
W=$P/work/ni060
N=$W/src/ni060
O=$P/outputs/oriole-interactive-06.0
exec 9<"$P"
flock -sn 9 || exit 1
./nura-clean --check --need-gib 18 --destination "$W"
umask 077
mkdir -p "$O"/{storage,native,vm} "$W/user-build"
cd "$W"
python3 -IB "$N/reference.py"
bash "$N/userspace/private.sh"
python3 -IB "$N/userspace/packages.py"
bash "$N/userspace/unpack.sh"
bash "$N/userspace/install.sh" verify
bash "$N/userspace/install.sh" plan
python3 -IB "$N/userspace/fetch.py" solve.log
python3 -IB "$N/userspace/forks.py"
bash "$N/userspace/complete.sh" plan
python3 -IB "$N/userspace/fetch.py" complete.plan
bash "$N/userspace/complete.sh" install
bash "$N/userspace/complete.sh" check
python3 -IB "$N/userspace/test-greeter.py"
bash "$N/userspace/pack.sh"
bash "$N/userspace/smoke.sh"

bash "$N/ref-build/build.sh" prepare
bash "$N/ref-build/refresh.sh"
bash "$N/ref-build/build.sh" plan
python3 -IB "$N/ref-build/fetch.py"
bash "$N/ref-build/build.sh" install
bash "$N/ref-build/build.sh" check
bash "$N/ref-build/pack.sh"
bash "$N/ref-build/smoke.sh"

NEED_GIB=6 bash "$N/guard.sh" bash "$N/kernel.sh" native "$W/new-r339"
bash "$N/modules.sh"
bash "$N/rescue/preview.sh"
python3 -IB "$N/rescue/build60.py"
bash "$N/rescue/package.sh"
python3 -IB "$N/rescue/test-kit.py" "$O/rescue/kit"
bash "$N/rescue/vm.sh" "$O/rescue"
bash "$N/storage/regress.sh"
bash "$N/storage/build-reader.sh" "$W/reader"
cp "$W/reader/nura-gpt-arm64" "$O/storage/"
cp "$N/storage/nura_storage.py" "$N/../ni050/storage/layout.py" "$O/storage/"
python3 -IB "$N/images.py" installed-A installed-B live ufs
python3 -IB "$N/compare.py"
```

Проверить вывод планировщика APK и отсутствие недостающих файлов. В сравнительном профиле из проверенного свежего индекса использован libxml2-utils 2.15.4-r1. При несовпадении остановиться. Каталог прогона storage/regress.sh содержит unit.json, virtual.json и results.json для storage. Перенести только проверенные сводки. Убедиться, что в storage также присутствуют layout.py, nura_storage.py и nura-gpt-arm64. Следом создать том как в storage/INSTALLATION.md, направив переменную v в новый каталог $O/virtual. Использовать комплект A и размер 3072 МиБ, остановиться после install. Запустить из work/ni060 следующие проверки.

```bash
python3 -IB "$N/virt.py" native
python3 -IB "$N/virt.py" volume "$O/virtual"
NEED_GIB=3 bash "$N/guard.sh" python3 -IB "$N/screen.py" "$O/virtual" --provision --login --unlock
```

После визуальной проверки копировать только безопасные снимки без ввода или личных данных в vm. Отразить результаты текущего прогона в отчёте перед `python3 -IB "$N/release.py"`. Затем `python3 -IB "$N/test-report.py"`, `python3 -IB "$N/test-live.py"` и `bash "$N/test-release.sh"` на копии. Ключи, сырые журналы и снимки с секретами не публиковать.

## Последующее обновление

Проверить авторство, лицензии и изменения APKBUILD, upstream и совместимость A2 при смене тега. Закрепить новый commit, хеши архива, индекса, доверенного публичного ключа и зависимости в скриптах. Повторить обе сборки и проверить дельты compare.py перед принятием нового lock. Сравнить DT, ABI, зависимости depmod, CMS и поведение Recovery. Пересоздать все профили с новыми хешами и повторить сценарии отказов. Смена r339 требует обновить также ожидаемый release в early.py. Никакого автоматического обновления с ветки upstream на телефон нет.
