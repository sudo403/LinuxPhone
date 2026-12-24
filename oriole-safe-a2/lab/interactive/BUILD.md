# Сборка NI-01 в отдельном каталоге

Рабочая ветка codex/nura-interactive от 1bd9fa6c31e110e80b7b9aaa5a89d70ba9e4da66. REVISION фиксирует итоговое дерево. Свободно до начала 71 ГиБ. Ядро не перекомпилировалось. Использованы опубликованные ранее объекты ND45-A2 и конфигурация Linux 7.3.10-gs101-a2-diagnostic, linux-gs101 0c13bcfaec931291f93dabf37da330ce8deed539. Путь к исходникам приложения внутри дерева oriole-safe-a2/lab/interactive. В выдаче также есть отдельная копия src. Полное дерево проекта восстанавливается из bundle. Локальные входы и ключи туда не помещены.

На этом ноутбуке использовать Bash с Python 3, Pillow 12.3, pyelftools, AdwaitaSans-Regular.ttf (отпечаток проверяется prepare.py), cpio, lz4, clang, gcc, NDK 29 для android34, локальный AOSP avbtool 1.4.0 на 0008bdd99e5fb385dfdc1d94c84e065eed271fc9, OpenSSL, unpack_bootimg, bwrap и прежние hostdb. Нужны также неизменённые приватные входы recovery, no-ufs-avb, контрольные комплекты, рабочее дерево объектов и исходные DT-фикстуры. Соль AVB этого образа зафиксирована для повторяемости. Закрытый ключ разработки остаётся вне Git и выдачи. Повторная сборка с теми же входами сверена побайтово.

```bash
set -euo pipefail
umask 077
export P="$HOME/Apps/LinuxPhone"
export H="$P/work/display-fix" Z="$P/outputs/oriole-display-fix" T="$P/outputs/oriole-pid1-timer7"
export K="$H/kbuild" W="$P/work/no-ufs" B="$P/work/no-ufs-avb"
export F="$P/work/interactive/src/oriole-safe-a2" ORIOLE_INPUTS="$P" PYTHONPATH=.
export X=$(mktemp -d "$P/work/interactive/rebuild.XXXXXXXX")
export V="$X/oriole-interactive"
mkdir -p "$V/checks" "$X/vm"
cd "$F"
python3 -m lab.interactive.pack
cmp "$P/outputs/oriole-interactive/boot.img" "$V/boot.img"
python3 -c "from lab.display.audit import kernel,images,V;kernel();images(V,b'NI-01')"
O="$V" python3 lab/first/audit.py
python3 lab/interactive/verify.py
python3 lab/display/handoff_replay.py
python3 lab/interactive/simulate.py "$V/screenshots"
python3 lab/interactive/sample.py "$V"
python3 lab/interactive/host_test.py
python3 lab/interactive/transition_test.py
python3 lab/interactive/usb_pty.py "$V/monitor.py"
bash lab/first/client_check.sh "$V"
cp "$H/vm/"{Image,cmd} "$X/vm/"
cmp "$K/arch/arm64/boot/Image" "$X/vm/Image"
bash lab/display/vm.sh init
bash lab/display/vm.sh combine "$V" "$V" "$X/vm/ni"
python3 lab/interactive/qemu.py Image ni "$V/checks/soak"
bash lab/interactive/fault.sh
bash lab/interactive/loop.sh
ORIOLE_TEST_LUKS=1 ORIOLE_FACTORY="$P/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip" python3 -m unittest discover -v
```

Это повторная сборка и офлайн-проверка. Никакого автоматического утверждения новых хешей или запуска. Контрольный launcher привязан к исходному каталогу релиза. Снимки зависят от часов, /proc и тестовых значений. Полная регистрация времени, журналы и архив Git не обязаны быть побайтно одинаковыми. Для проверки выданного комплекта использовать nura-run check по FIRST_TRIAL.md. Сохранённое дерево ND45-A2 по-прежнему используется для безопасного повторного запуска его собственных тестов.

## Только хостовый launcher

Для проверки изменения после 7104bebe не нужны пересборка или операции с устройством. Из корня oriole-safe-a2 запустить обе программы проверки ниже. Подмена клиентов, USB sysfs, процессов и времени в transition_test.py оставляет в работе штатные разбор ответов, сравнение с baseline и генерацию отчёта.

```bash
python3 -B lab/interactive/host_test.py
python3 -B lab/interactive/transition_test.py
```
