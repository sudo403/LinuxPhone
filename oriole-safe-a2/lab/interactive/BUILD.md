# Сборка Nura Interactive NI-02

Ветка codex/nura-interactive-02 создана от b7f236cc08729a3e652d41fe885323041a422e66 с автоматическим переходом в Fastboot. Сборка расположена отдельно от NI-01. Итоговая версия указана в REVISION. В src включены исходники проекта для диагностики, в bundle хранится полная история ветки. Это локальный комплект разработки. Независимому получателю потребуются перечисленные внешние исходники, инструменты, лицензии и собственная схема доверия. Закрытые ключи, заводские образы и журналы телефона не входят в комплект.

## Входы

Проверено на Arch x86_64. Перед крупными сборками проверялось место на томе LinuxPhone. В начале было около 71 ГиБ, перед повторной проверкой около 67 ГиБ. На этом хосте под новый каталог ядра требуется более 3 ГиБ свободного места на старте по условию скрипта. Установленные объекты с модулями занимают около 1 ГиБ, отдельный повтор Mesa требует ещё не менее 2 ГиБ, временные каталоги тестов и кэш учитываются отдельно. Не очищать предыдущие комплекты ради повторения.

Используются Bash, Python 3, Pillow, pyelftools, AdwaitaSans-Regular.ttf с проверкой хеша, cpio, lz4, zstd, gcc, clang, OpenSSL, unpack_bootimg, bwrap, AOSP avbtool 1.4.0 ревизии 0008bdd99e5fb385dfdc1d94c84e065eed271fc9, NDK 29.0.14206865, локальные hostdb и QEMU. Для сравнения CPU/GLES в симуляторе нужны libdrm, EGL, GBM, GLES, pkg-config и системная Mesa с llvmpipe. Для регрессии используются локальные distfiles, подписанные APK, диагностические входы, предыдущие эталоны, архив recovery и снимки Android. Инструкция получения userspace ARM64 в MESA_BUILD.md. Пересборка библиотеки должна воспроизводить mesa/mesa-runtime.sha256.

Ядро [linux-gs101](https://github.com/Rocho-EL-Locho/linux-gs101/tree/0c13bcfaec931291f93dabf37da330ce8deed539) расположено в ~/Apps/LinuxPhone/linux-gs101. Проверяется чистота дерева. Допустимое отличие от пина 1916756d14ca0433edbd45919662d26247eba5d9 касается только CHANGELOG.md. Сначала применяются 0001–0007 из components/pmaports-oriole/device/linux-postmarketos-gs101, затем lab/display/0008-nd45-handoff.patch, kernel/ni02-gpu.patch и kernel/ni02-power.patch из lab/interactive. KUnit-патч предназначен только для стенда UML. Для профиля используется profiles/ni02.json. Загрузочная строка сохраняет суффикс версии 7.3.10-gs101-a2-diagnostic. Конкретную ревизию отличают хеш Image и маркеры NI02-FG, nura_jobs и nura_aafv_mv.

## Проверка существующих входов и полный повтор

Команды ниже предназначены для Bash на сборочном ноутбуке. Не запускать от root. Никогда не задавать рабочим каталогом сборки уже выпущенный комплект.

~~~bash
set -euo pipefail
umask 077
source "$HOME/Apps/LinuxPhone/work/ni02/src/oriole-safe-a2/lab/interactive/env.sh"
df -h "$X"
git -C "$P/linux-gs101" rev-parse HEAD
python3 lab/interactive/release_check.py "$V"
sha256sum "$V/SHA256SUMS"
(cd "$V" && sha256sum --quiet --strict -c SHA256SUMS)
~~~

Для повторной линковки создать пустой каталог. --reference-cert подключает три входных файла локальной системы подписи модулей из kbuild-reference только для чтения внутри bwrap. Закрытый ключ в новом каталоге не сохраняется. Скрипт не обновляет пин автоматически. Без этого параметра Kbuild создаёт новый локальный ключ, изменятся подписи, сертификат внутри Image и GNU Build ID. Такое ядро не будет автоматически принято упаковщиком.

~~~bash
repro=$(mktemp -d "$X/rebuild.XXXXXXXX")
K="$repro/objects" python3 -m lab.interactive.build02 --reference-cert
python3 lab/interactive/kernel/compare_builds.py "$K" "$repro/objects"
~~~

Чтобы собрать без повторной компиляции ядра, использовать исходный K из env.sh. Для испытания только что проверенного полного повтора в следующем блоке можно предварительно указать export K="$repro/objects". Выпуск фиксирует один конкретный открытый ключ AVB и один Image. Тестовый ключ AVB отличается от ключа подписи модулей и не имеет доверия Google.

~~~bash
(
  expected="$V"
  export X=$(mktemp -d "$P/work/ni02/repack.XXXXXXXX")
  export V="$X/oriole-interactive-02" O="$X/oriole-interactive-02"
  mkdir -p "$V/checks"
  python3 -m lab.interactive.pack
  python3 lab/interactive/release_check.py "$V"
  for f in boot.img vendor_boot.img ram-overlays.img initramfs init Image.lz4 kernel.config; do
    cmp "$expected/$f" "$V/$f"
  done
  diff -qr "$expected/runtime" "$V/runtime"
)
~~~

## Тесты и выпуск

Для автономного прогона на данном хосте запустить следующий сценарий. Он использует отдельный временный каталог, проверяет файлы Fastboot по SHA-256, а транспорт внутри изолированной среды с частным /dev и сетевым пространством. Клиенты управления физическим телефоном не вызываются. Без NI_SOAK=1 выполняются короткие тесты QEMU. Длительный режим дополнительно требует более 30 минут. Для тестов модели используется локальная копия исходников с применёнными патчами в work/ni02/linux. Запуск KUnit UML описан отдельно в EEPROM_AUDIT.md.

~~~bash
cd "$HOME/Apps/LinuxPhone/work/ni02/src/oriole-safe-a2"
NI_SOAK=1 bash lab/interactive/check02.sh
~~~

Оригинальная сборка использовала отдельную копию ранее проверенных объектов ND45-A2 с повторным olddefconfig, компиляцией, линковкой и установкой модулей. Независимые проверки проводились в других каталогах. Двоичная воспроизводимость относится к Image при тех же входах, загрузочным образам и runtime. Логи, абсолютные пути, временные метки, HTML с демонстрацией и Git bundle не обязаны быть воспроизводимыми между машинами.

Для проверки комплекта сверить отдельно опубликованный SHA-256 файла SHA256SUMS. SHA256SUMS покрывает все обычные файлы выпуска, кроме самого себя. images.json задаёт размеры и контрольные суммы трёх передаваемых образов. Манифест Mesa проверяется из каталога runtime путями из mesa-runtime.sha256 в корне выпуска. REVISION сверяется с рабочим деревом при каждом запуске. Нельзя обходить несовпадение редактированием REVISION или контрольных сумм.
