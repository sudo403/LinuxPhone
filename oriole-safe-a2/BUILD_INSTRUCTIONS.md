> Архив первого этапа. Актуальные результаты полной сборки см. в [BUILD_RESULT.md](BUILD_RESULT.md), процедуру в [LAB_BUILD.md](LAB_BUILD.md), условия физического испытания в [FIRST_BOOT.md](FIRST_BOOT.md). Запрет на физическую запись сохраняется.

# Локальное воспроизведение

Готовый форк расположен в `~/Apps/LinuxPhone/oriole-safe-a2`. При переносе на другой ПК развернуть bundle в новый каталог командой `git clone -b oriole-safe-a2 oriole-safe-a2.bundle oriole-safe-a2`. Он содержит историю форка и базу. Внешние исходники и закрытые образы в него не включены.

## Среда и входы

Испытано на Arch x86_64 с Python 3.14, cryptography, pyelftools, Git, GNU cpio, OpenSSL, cryptsetup, Bubblewrap, make, GCC, Clang, flex, bison и NDK 29.0.14206865. `ORIOLE_INPUTS` по умолчанию указывает на `~/Apps/LinuxPhone`. Нужны linux-gs101, distfiles и recovery из исходного проекта. Версии в sources.lock, 30 архивов в archives.lock. Входы диагностики в diagnostic-inputs. Не выполнять старые install.md, tools и исторические сценарии.

* BusyBox static 1.37.0-r35 AArch64, GPL-2.0, [Alpine v3.24](https://dl-cdn.alpinelinux.org/alpine/v3.24/main/aarch64/), [рецепт](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.24-stable/main/busybox). Индекс APKINDEX.tar.gz сохранён как alpine-index.tar.gz. Контрольные суммы APK, индекса и публичного ключа из pmbootstrap зафиксированы в safe/ramdisk.py. Перечисленные двоичные файлы предназначены для локального использования.
* `bc` взят без установки из Arch extra bc-1.08.2-1-x86_64.pkg.tar.zst. SHA-256 пакета `b9e5f0d61a674c9be1a0608f3fcab766d989d9a002c37e55a74ccfc8e87027ab`, подпись проверена gpgv с ключом E75CD4814A77AD943C7AB5A3E0959FEA8B550539. Хеш извлечённого файла проверяется в safe/kernel_check.py при отсутствии системного bc.
* Образ Google выбирается по точному имени и хешам. Приватные архивы и ключи не помещать в Git. Снимок индекса, toolchain и окружение должны совпадать для сравнения хешей. Пересозданный индекс Alpine с другим хешем будет отклонён.

## Проверенные команды из корня форка

```sh
export ORIOLE_INPUTS="$HOME/Apps/LinuxPhone"
export ORIOLE_DIAG="$ORIOLE_INPUTS/diagnostic-inputs"
export ORIOLE_FACTORY="$ORIOLE_INPUTS/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip"
stage=$(mktemp -d)
python3 -m safe.prepare "$stage"
python3 -m safe.ramdisk "$ORIOLE_DIAG" "$stage/diagnostic.cpio.gz"
python3 -m safe.check_parts "$ORIOLE_FACTORY"
python3 -m safe.compare "$ORIOLE_FACTORY" "$stage/actual.json"
cmp evidence/A2-index.json "$stage/actual.json"
ORIOLE_TEST_LUKS=1 python3 -m unittest discover -s tests -v
python3 -m unittest discover -s components/oriole-fingerprint/tests -v
```

Каждую команду выполнять только после успеха предыдущей. Каталог stage должен быть новым. В нём создаются три набора с profile.json, контролируемыми APKBUILD и SHA256SUMS. Сводные хеши в evidence/prepared.log. Генератор проверяет архивы и выпускает локальное дерево рецептов. Файлы distfiles в него не дублируются. Профили описывают целевой состав, без разрешения на установку. Собранный diagnostic.cpio.gz имеет SHA-256 `a72f295c862d033823b13a31fe00099b5fdf84d841643ccc9f3c0743ba396449`.

## Проверка ядра без root

```sh
df -h . /tmp
for profile in diagnostic development hardened
do
    python3 -m safe.kernel_check "$stage/$profile/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64" || exit 1
done
python3 -m safe.kernel_check "$stage/development/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64" --objects
```

Bubblewrap запускает Kbuild с отдельным PID и сетевым пространством, минимальным /dev и без личных файлов. Исходники и инструменты доступны для чтения. Временная сборка идёт в выделенном каталоге с двумя заданиями. После завершения остаётся протокол. Исходный checkout должен быть чистым. Сбой изоляции останавливает тест. Опция --objects рассчитана на Development. Эти проверки используют конфигурацию профиля до подстановки пакетного LOCALVERSION.

## Что ещё отсутствует

На разделе оставалось около 4,2 ГиБ. Полная сборка ядра, APK всех зависимостей, Phosh rootfs и boot не запускалась. Для неё нужны отдельный том, одноразовая ВМ без USB, домашнего каталога и секретов, закреплённые подписанные индексы Alpine/Nura и пакеты с полным графом версий. Перенести в ВМ только проверенные входы. Подменить soc-google-gs101 и рецепты устройства в чистом дереве, исключить конкурирующие публичные пакеты с теми же именами. Собирать без сети, проверять ключи, итоговую .config, файлы initramfs, SELinux, unit-файлы и состав зависимостей. Независимо повторить сборку с фиксированными SOURCE_DATE_EPOCH и ключами, сравнить результаты. Воспроизводимость готовой ОС пока не подтверждена.
