# Повтор сборки на ПК

**Актуальный план** — [диагностика в RAM](FIRST_BOOT.md), затем [Live RAM с Phosh](LIVE.md). Внешний диск исключён из текущего испытания. Упоминания внешнего варианта ниже относятся к предыдущему комплекту. Проверка RAM не разрешает установку.

Этапы для разработчика. Все файлы вывода должны быть новыми, включая образы ext4. Не применять к блочным устройствам. Сборка использовала Arch x86_64, Bubblewrap, инструменты Android mkbootimg и unpack_bootimg, GNU cpio, e2fsprogs, cryptsetup, OpenSSL, kmod, lz4, zstd и Python с pyelftools. Без root на хосте. Точные хеши текущего комплекта сохраняются в SHA256SUMS. Битовой идентичности повторной сборки нет из-за ключа модулей, PIN, метаданных ext4, времени и соли verity. Повтор требует заново сформировать согласованную пару USB и external.

## Дерево и среда

Исходный checkout назвать fork, рядом создать новый закрытый каталог build2. В него скопировать lab/provision из fork по содержимому. Вне репозитория задать абсолютные пути P и ORIOLE_INPUTS на проверенные исходники из BUILD_INSTRUCTIONS.md, O на новый пустой каталог выдачи. K и ORIOLE_VM_DIR — два новых каталога внутри одного приватного каталога tmpfs с правами 0700. Экспортировать переменные. Отключить Python -O. Использовать bash с set -euo pipefail. После любой ошибки остановиться. Для существующей сборки USB и ключи заново не генерировать.

Из fork выполнить подготовку профилей по BUILD_INSTRUCTIONS.md. Затем выполнить следующие операции из fork.

```sh
python3 -m safe.build_kernel "$stage/development/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64" "$K"
python3 -m safe.check_modules "$K" > ../build2/modules.sha256
mkdir -p "$O"/{ram,external,offline-only,checks}
cp "$K/arch/arm64/boot/Image" "$O/Image"
cp "$K/arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb" "$O/"
cp "$K/.config" "$O/kernel.config"
cp "$K/certs/signing_key.x509" "$O/modules.x509"
lz4 -l -9 -c "$O/Image" > "$O/Image.lz4"
python3 -m safe.lab_dt "$K" "$O/offline-only/lab-dtbo.img"
```

## Пользовательское окружение

Далее рабочий каталог build2. Сохранённые inputs.sha256 и rootfs.lock относятся к конкретному снимку. Зеркала edge могут удалить версию. При отсутствии точной копии нужен новый проверенный граф. Подмена версии в обход проверки исключена. Для повторения использовать локальный кэш индексов indices, архивов hostrepo, host-index.gz, apk-host.apk, dm.apk, linux-virt и apk-tools-static по inputs.sha256 и архивы repo по rootfs.lock. Происхождение — Alpine v3.24 x86_64 для QEMU, edge aarch64 для гостя, Nura main и extra-repos/systemd/main для среды, Alpine v3.24 aarch64 для статических BusyBox и dmsetup. plan.py, gethost.py и fetch.py относятся к получению пакетов. Гостевой запуск не требует сети.

```sh
sha256sum -c inputs.sha256
mkdir -p host hostdb emptydb guest/initrd/{dev,sys,proc,tmp,repo,target,bin,etc/apk/keys}
python3 indexes.py
bash hostlab.sh --initdb --no-scripts add qemu-system-aarch64
cp ../fork/lab/provision/rootfs.lock plan.json
python3 lock.py
cmp rootfs.lock ../fork/lab/provision/rootfs.lock
python3 verify_guest.py
python3 dmverify.py
python3 asset.py
cp "$P/pmbootstrap/pmb/data/keys/"{alpine-devel@lists.alpinelinux.org-616ae350.rsa.pub,build.postmarketos.org.rsa.pub} guest/initrd/etc/apk/keys/
cp world guest/initrd/
cp vm-install guest/initrd/init
bash pack.sh
D="$ORIOLE_VM_DIR"
test ! -e "$D/root.ext4"
test ! -e "$D/repo.ext4"
truncate -s 600M "$D/repo.ext4"
mkfs.ext4 -q -b 4096 -L APKREPO -d repo "$D/repo.ext4"
truncate -s 2560M "$D/root.ext4"
mkfs.ext4 -q -b 4096 -L ORIOLE_A2 "$D/root.ext4"
bash vm.sh >install.log 2>&1
grep VM_RESULT=OK install.log
cp -a overlay guest/initrd/
python3 provision.py
bash configure.sh
bash vm.sh >profile.log 2>&1
grep GUEST_CONFIG_OK profile.log
grep VM_RESULT=OK profile.log
tar --sort=name --owner=0 --group=0 --mode='u+rwX,go+rX,go-w' --exclude='*/build' --exclude='*/source' -C "$K/modules-root/lib" -cf guest/initrd/modules.tar modules
zstd -T2 -6 guest/initrd/modules.tar -o "$O/modules.tar.zst"
cp vm-modules vm-config
python3 split_vm.py
bash pack.sh
bash vm.sh >modules.log 2>&1
grep VM_RESULT=OK modules.log
e2fsck -fn "$D/root.ext4"
```

Проверить все строки INSTALLED относительно rootfs.lock и число 788. Не публиковать account.pin, guest/initrd/credential, промежуточный guest/initramfs или закрытый ключ подписи. Временный PIN хранить отдельно с режимом 0600. Проверить, что сравнение stock.py и overlays.sh выполнено на том же DTB. Команда seal.sh один раз дописывает дерево к новому файлу VM, после этого vm.sh с возможностью записи запрещён.

```sh
python3 stock.py
mkdir -p dtcheck check
cp "$O/gs101-oriole.dtb" dtcheck/oriole.dtb
bash overlays.sh "$K" >dtcheck/apply.log
bash seal.sh
gcc -Wall -I"$P/linux-gs101/tools/bootconfig/include" "$P/linux-gs101/tools/bootconfig/main.c" "$P/linux-gs101/lib/bootconfig.c" -o bootconfig
bash validate.sh
mkdir -p gs-virt/initrd
python3 gsprobe.py
bash gspack.sh
./bootconfig -a "$O/external/bootconfig" gs-virt/initramfs
bash gsprobe.sh >virt.log 2>&1
grep ORIOLE_GUEST_OK virt.log
```

Проверить также sig_enforce, процессы lab, wayland-0, корень ro и системные ошибки в журнале. Отрицательный тест negative.sh запускает неизменённый RAM-init с трейлером XBC на чужой плате. Ожидается ORIOLE STOP board и завершение внешним тайм-аутом с кодом 124. GSprobe использует отдельные файлы только для virt. В образах Pixel нет тестовой службы и допуска виртуальной платы. На хосте не создаются loop, mapper или реальные USB-цели. Весь процесс повторной сборки с нуля одним скриптом не прогонялся.
