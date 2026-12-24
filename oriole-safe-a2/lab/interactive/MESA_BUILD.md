# NI-02 · Воспроизведение ARM64 Mesa 26.3.2

Основной процесс остаётся статическим. Графический помощник собирается отдельно для aarch64-alpine-linux-musl с libdrm 2.4.134, musl 1.2.6, Mesa EGL, GBM и GLESv2 с точками входа GLES3. Передача данных осуществляется через IPC с фиксированными типами. Новые библиотеки не линкуются с bionic.

## Входы

Сборка проверена на Arch Linux x86_64 с clang 23.1.1, Meson 1.12.1, Ninja 1.13.2, Python 3.14.7, Mako, Python packaging, pkg-config, libdrm, flex, bison, spirv-tools, glslang, libLLVM и libclang-cpp 23. Нужны bash, curl, GNU tar, patch, zstd, readelf, bwrap и ld.lld из локального NDK 29.0.14206865. Кэш и ключи проверки пакетов используются локально.

* Официальный [архив Mesa](https://archive.mesa3d.org/mesa-26.3.2.tar.xz) уже есть в distfiles. SHA-256 равен `a517285df253e605b5f5cb3ed600c2b2d44540e32ce46aa118d244bec89b103d`.
* В components/pmaports-oriole/forks/mesa берётся 9001-panfrost-mali-g78-gs101.patch с SHA-256 `66f766757f7f8a0058a8caef72178e143ad37f7ad82c61d4cc5d206fadeb5a95`. Обе суммы SHA-512 сверяются с APKBUILD. Не связанные с G78 дистрибутивные патчи для Rockchip и RISC-V не применяются.
* Временные инструменты Arch, включая llvm-config, LLVMSPIRVLib, Python PLY и YAML, qemu-user и capstone, фиксирует arch.lock. SHA-256 получены из локальной базы pacman. Пакеты распаковываются в рабочий каталог без установки в ОС.
* Входы Alpine ARM64 зафиксированы в alpine.sha256. Из локального work/build2 используются apk-tools и ранее сохранённые пакеты. Отдельно в work/ni02/mesa закэшированы linux-headers, libdrm-dev, zlib-dev, expat-dev. Проверяется подпись каждого APK с ключами из pmbootstrap/pmb/data/keys. Сохранить кэш, поскольку старые ревизии пакетов Alpine Edge могут пропасть с зеркал.

## Команды

```bash
set -euo pipefail
export P="$HOME/Apps/LinuxPhone"
cd "$P/work/ni02/src/oriole-safe-a2"
export NI_MESA_CACHE="$P/work/ni02/mesa"
export NI_MESA="$(mktemp -d "$P/work/ni02/mesa-repeat.XXXXXXXX")"
bash lab/interactive/mesa/build.sh
bash lab/interactive/mesa/noop.sh
bash lab/interactive/mesa/helper.sh
bash lab/interactive/gpu-cc.sh -std=gnu11 -Wall -Wextra -Werror lab/interactive/gpu.c -o "$NI_MESA/nura-graphics"
```

Использовать новый каталог и минимум 2 ГиБ свободного места на этой файловой системе для дополнительной копии сборки Mesa. Скрипт проверяет локальные контрольные суммы. При отсутствии кэшированных архивов инструментов и некоторых заголовков он может запросить их по HTTPS. Дерево системных пакетов и предыдущие выходы не меняются.

## Два этапа и состав

Сначала на x86_64 с LLVM собираются mesa_clc, vtn_bindgen2 и panfrost_compile (686 задач). Затем cross-файл Meson выбирает clang и sysroot Alpine, а указанные компиляторы выполняются на хосте. Так [рекомендует документация Panfrost](https://docs.mesa3d.org/drivers/panfrost.html). Из 1403 задач ARM64 собраны Gallium с единственным драйвером panfrost, EGL для DRM и surfaceless, DRI backend GBM и GLES. Отключены Vulkan, LLVM на телефоне, VA, GLX, desktop GL, GLES1, X11, Wayland, shader cache, Rusticl и программные драйверы Gallium. Резервный интерфейс Nura на CPU по-прежнему независим от EGL. Для Phosh понадобится другая сборка с Wayland и проверенным путём вывода.

В Mesa этой версии EGL, GLES и модуль usr/lib/gbm/dri_gbm.so используют libgallium-26.3.2.so. Встроенный Panfrost в ней не требует отдельной копии panfrost_dri.so. Для загрузки вспомогательного процесса нужны /lib/ld-musl-aarch64.so.1, дерево /usr/lib и подкаталог gbm. Загрузчик musl сам предоставляет libc. runtime.py проверяет архитектуру, тип, права сегментов, отсутствие RPATH, RUNPATH, TEXTREL и собирает только разрешённые зависимости. Манифест mesa/mesa-runtime.sha256 фиксирует **10 обычных файлов, 20 867 056 байт**. SHA-256 манифеста `88bfbe1e5503195e1e964401a880a4d72b0f0e5efc0c7f1f1e156351dd7a246b`.

Поток из десяти файлов в отсортированном порядке после LZ4 legacy -9 занимает 6 315 291 байт. Это оценка вклада в generic initramfs без заголовков cpio и исполняемого помощника. Размеры полного boot.img и AVB проверяются отдельно упаковщиком. Для доставки библиотек не нужен отдельный раздел, накопитель или сетевой сервис. Компиляторы, заголовки, qemu-user и симулятор не входят в загрузочный комплект.

Повторная сборка через mesa/build.sh из чистого каталога work/ni02/mesa/recheck повторила все 686 и 1403 задачи и дала одинаковые SHA-256 всех десяти файлов runtime. Самостоятельно сверены оба манифеста. Эта проверка касается библиотек и загрузчика musl. Контроль полного boot.img выполняется отдельно.
