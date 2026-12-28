# Сборка NI-05.2 в мастерской LinuxPhone

Источники выпуска находятся в `work/ni052/src`. Мастерская требует локальных подготовленных входов. Одна копия Git не содержит материалов Google, авторизации ноутбука, рабочих ключей, предыдущих образов и кешей. Следующая последовательность предназначена для **новой изолированной копии** мастерской, в которой ещё нет каталогов результатов этой версии. На готовом комплекте выполнять только `./nura-run check` и нужные dry-run.

## Входы

- Проверенные NI-04.4.1 и NI-05.1, чистое подготовленное дерево work/ni0441/linux и ni04/kernel.inputs. Монтирование только для чтения. Отдельные локальные входы work/ni02, work/build2, work/live, work/no-ufs, work/no-ufs-avb, work/display-fix, ранее проверенные инструменты Android, запасные образы и материалы Recovery.
- Локальная копия bcmdhd-gs101 на 23fc2ef99f47e7a4c0f62a7c404f9fe718f2853b, профиль ROW, проверенные файлы из A2. Переменные NURA_DHD_SRC и NURA_WLAN_AUX описаны в WIFI_BRINGUP.md. Проверка хешей обязательна. Исходники ядра остаются общими, преобразования Bluetooth и UFS действуют внутри своих bwrap.
- Clang 23.1.1, GCC 16.2.1, NDK 29.0.14206865 с LLD 21.0.0, make, Python 3.11+, Python Markdown, Pillow, OpenSSL, zstd, lz4, cpio, avbtool, существующие проверенные инструменты сборки и QEMU. Нужны свободная память и диск для четырёх новых O= и виртуальных дисков. Кеш объектных файлов отключён.

## Новый пользовательский слой

```bash
set -euo pipefail
umask 077
P=$HOME/Apps/LinuxPhone
w=$P/work/ni052
n=$w/src/ni050
o=$P/outputs/oriole-interactive-05.2
old=$P/outputs/oriole-interactive-05.1/desktop
test ! -e "$o"
mkdir -p "$o"/{checks,reports,vm-tests/{gui,storage,persistent,wlan,network,bluetooth,media,recovery,ui}} "$w"/{desktop-tree,symbols}
(cd "$old" && sha256sum --strict --quiet -c SHA256SUMS)
export NI35_TREE=$(mktemp -d /dev/shm/ni052-user.XXXXXXXX)
printf '%s\n' "$NI35_TREE" > "$w/tree"
source "$n/../oriole-safe-a2/lab/interactive/desktop/env.sh"
sq unsquashfs -lln "$old/nura.sqfs" >"$NI35_TREE/inventory"
(umask 000; sq unsquashfs -no-progress -processors 2 -d "$R" "$old/nura.sqfs")
bash "$n/packages52.sh" plan ffmpeg v4l-utils gst-libav >"$w/solve.log" 2>&1
python3 -IB "$n/fetch52.py"
bash "$n/packages52.sh" install ffmpeg v4l-utils gst-libav
bash "$n/root.sh" "$NI35_TREE" stable
bash "$n/root.sh" "$NI35_TREE" connectivity
```

Устанавливаются только пакеты, разрешённые локальным подписанным индексом. В готовой системе сверяйте фактические версии по checks/packages.txt каждого Desktop. Упаковка SquashFS зависит от метаданных, совпадение её хеша для разных распаковок не заявляется.

## Новый каталог объектов для каждого профиля

```bash
t=$(mktemp -d /dev/shm/ni052-k.XXXXXXXX)
printf '%s\n' "$t" > "$w/kpath"
for profile in physical wifi-probe storage-probe rescue; do
    JOBS=6 bash "$n/kernel.sh" "$profile" "$t"
    NI050_BUILD="$t" bash "$n/assemble.sh" "$profile" "$t"
done
```

При нехватке места профили можно развести по разным новым родительским каталогам. Каталог storage-probe этой сборки отмечен отдельно в work/ni052/ukpath. Для нового запуска после ошибки нужен новый O=. Проверки qualify.py читают состояние готовых объектов, сгенерированных заголовков и DT. Скрипт сборки обновляет локальные привязки образов в исходниках. Сверяйте отличия перед публикацией. Никогда не переносите .o, .cmd, vmlinux или signing_key между вариантами. Используемый при сборке локальный сертификат подписи модулей и его приватная часть не входят в Git.

## Проверки и публикация

Запуски `bash vm-ram52.sh`, `bash rescue/vm.sh "$o/rescue"` и `bash storage/gate-vm.sh "$t/storage-probe"` выполняются из ni050. Для GUI используйте `python3 -IB mesa/gui.py --await-attach` с выделенными ядрами CPU. В группах wifi, bluetooth, access, generations, storage, sleep и media находятся отдельные стенды. Их зависимости и команды указаны в тематических документах. Каталоги vm-tests содержат отобранные результаты и просмотренные иллюстрации. Сырые журналы, планировщики виртуальных дисков, секреты стенда и снимки экранов с данными автоматически не экспортируются.

Для сборки отчёта из ni050 последовательно выполните `python3 -IB release.py docs`, `python3 -IB report52.py` и `python3 -IB verify_release.py "$o"`. После проверки исходников и создания чистой ревизии `python3 -IB release.py final` заново проверяет комплект, создаёт REVISION, личные привязки манифестов двух Desktop и общий SHA256SUMS. Сверьте суммы, пройдите все dry-run из PHYSICAL_TEST_PLAN.md. Изменение даже одного документа после фиксации требует повторной финализации. Эта процедура не запускает телефон.
