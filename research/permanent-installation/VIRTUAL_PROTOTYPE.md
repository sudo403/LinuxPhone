# Исполненный виртуальный прототип

Реально выполнены3 загрузки QEMU ARM64 virt, 1vCPU/512MiB, TCG, network none, без устройств телефона. Файловый диск65MiB с synthetic MBR и ext4 partition64MiB; static init из ramdisk монтирует `/dev/vda1`, запускает native apk и tree из отдельного minimal musl target на виртуальном диске. Это **не полноценный Desktop boot с дискового root и systemd**.

|Опыт|Фактический результат|
|---|---|
|Boot1 —2.602s|Файл document.txt, settings.ini theme=dark + точный wallpaper URI, apk install musl1.2.6-r7+tree2.3.2-r0, tree --version: PASS|
|Boot2 —2.204s|Файл/настройки/программа сохранены; root-A/root-B marker fixture, atomic current=B+fsync; QEMU SIGKILL после CRASH_READY|
|Boot3 —2.602s|ext4 снова смонтирован; A/B markers, настройки и tree сохранены; apk del tree и fallback marker A: PASS|

Payload штатных подписанных APK450797B; индекс541kB из Alpine edge main/aarch64, ключи из текущего root. Никаких allow-untrusted. APK dependency resolution install внутри guest подтвердил musl dependency; host packages не устанавливались.

## Воспроизведение

Сначала получить подписанные APKINDEX/tree/musl штатным репозиторием и сохранить имена в `downloads/{tree,musl}.filename`; сохранить provenance/hashes для повтора. Затем вызвать `scripts/run-file-prototype.py --workspace НОВЫЙ_PRIVATE_WORK --root-reference ROOT351 --kernel VIRT_IMAGE --hostdb QEMU_ROOT --qemu-modules QEMU_MODULE_DIR --cc STATIC_ARM64_CLANG`. Runner отказывается перезаписывать существующие disk.img/partition.ext4. Не менять путь на `/dev/*` и не добавлять host devices.

Исходник `scripts/persistent-init.c`; aggregate `virtual-result.json`. Диски/serial/initrd/APK остаются в ignored work/ni036/persistent, не в Git. Использовалось около8 секунд собственно VM execution; каждый boot ограничен45s. Потребление RAM задаётся512MiB guest, но total host RSS не измерялось; сравнительной оценки нагрузки Desktop нет.

## Непроверенные требования

Фактически сохранён точный wallpaper URI file:///usr/share/backgrounds/nura/nura-0.png в settings.ini и подтверждено наличие реального публичного PNG из root351. URI сохранён после reboot и forcedkill. GNOME/GSettings и визуальный Desktop не запускались. GUI screenshots «до/после» отсутствуют — console-only VM не выдаётся за графический тест. Нет полноценной системы с disk root, самостоятельного загрузчика Pixel, UFS/PHY/AVB, шифрования, реального base-image update или battery/powerfail test. Marker update — только проверка atomic filesystem protocol. Следующий этап должен загрузить полный immutable351 clone, проверить настоящие GSettings/обои и signed root switch; этот этап не заявлен выполненным.

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.

## Визуализации фактического serial-журнала

![До перезагрузки — фактический serial](assets/before-reboot.png)

![После аварийного завершения — фактический serial](assets/after-crash-reboot.png)

Это визуализации сохранённого serial, не снимки GUI/framebuffer. Исходные журналы остаются private. Публичные packagehashes — download-provenance.json; первоначальный опыт без wallpaperURI сохранён отдельно в privateworkspace.
