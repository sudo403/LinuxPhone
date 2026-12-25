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

## Границы минимального опыта

В `settings.ini` сохранился URI `file:///usr/share/backgrounds/nura/nura-0.png`.
В минимальной VM не было графической оболочки. Маркеры A/B проверяют только
атомарную замену файла. SIGKILL в одной контрольной точке не моделирует все
варианты потери питания.

## Полный сеанс Phosh на виртуальном диске

Второй опыт использует ARM64 `virt`, 8 vCPU, 3584 МиБ RAM, виртуальный GPU,
`-nic none` и изолированный `bwrap`. Файл SquashFS передаётся только для чтения,
копируется в RAM и становится нижним слоем OverlayFS. Верхний слой — раздел
ext4 размером 512 МиБ в отдельном файле. Изменённый `handoff.h` создаётся
только в закрытом каталоге VM. Никаких монтирований этого диска на хосте нет.
Датчики и допуск температуры имитируются только тестовой программой гостя.

1. На образе `f59e90d6…` первая загрузка (126,564 с) записала документ от
   пользователя рабочего стола, обе настройки фона через GSettings и поставила
   локальный подписанный пакет `tree` через `apk --no-network`.
2. Вторая загрузка (119,497 с) проверила содержимое документа, URI для обеих
   тем, наличие пакета и запуск `tree --version`. На снимках до и после
   перезагрузки видны обои «Заря». На снимке с именем `boot2-network.png`
   осталась «Сводка»: подтверждением работы вкладки он не служит.
3. После исправления перезаписи переменной с путём к исходной VM запущена
   **копия** её диска с другим SquashFS `6c975bea…` (182,656 с). Состояние
   сохранилось, на снимке открыта «Сеть» без подключения. Совпадение SHA-256
   исходного диска и исходного отчёта проверено до и после опыта.
4. Для финальной проверки `501bd287…` создана ещё одна независимая копия
   двухзагрузочного диска. После входа в Phosh пиксели рабочего стола ниже
   верхних 70 строк (включая фон) совпали с первой загрузкой. Сравнение
   проводилось по RGB для всех четырёх кадров 720×1600; верхняя строка с
   часами исключена. Это дополнение к проверке сохранённых значений GSettings.
   За 180,155 с гость подтвердил документ, настройки и запуск `tree`,
   открыл «Сеть» со всеми пятью читаемыми вкладками и штатно выключился.
   Хеши исходного диска и отчёта не изменились. Служба хоста использовала
   до 2,8 ГиБ памяти, swap 0 и 224,211 с процессорного времени.

Сводка четырёх загрузок Phosh: [full-result.json](full-result.json).
Отдельный результат минимального опыта: [virtual-result.json](virtual-result.json).

Время включает автоматизацию интерфейса и ожидание штатного выключения.
Опыты не проверяют автономную загрузку с диска, подпись обновления системы,
миграцию несовместимого верхнего слоя, восстановление Pixel или шифрование.
Данные APK и профиля в этой VM сохраняются независимо от ограничений
`nura-packages`: этот помощник доступен только с верхним слоем в RAM.

### Повторение только на файловых образах

Из корня рабочего дерева NI-03.6, с уже подготовленными локальными входными
файлами, под ограничениями службы пользователя (5 ГиБ RAM, swap 0, 400% CPU,
256 задач, до 480 с на загрузку). Не запускать одновременно с другой тяжёлой VM.

```bash
python3 -B research/permanent-installation/scripts/run-full-persistent.py \
  --workspace ../persistent/НОВЫЙ_КАТАЛОГ \
  --interactive-source oriole-safe-a2/lab/interactive \
  --squashfs ../nura.sqfs --expected-sha256 "$(cut -d' ' -f2 oriole-safe-a2/lab/interactive/root03.digest)" \
  --kernel "$PWD/../../ni03/virtual/arch/arm64/boot/Image" \
  --hostdb "$PWD/../../build2/hostdb" --qemu-modules "$PWD/../../ni03/qmods/usr/lib/qemu" \
  --cc /opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang \
  --tree-apk ../persistent/downloads/tree-2.3.2-r0.apk --capture-network
```

Без `--reuse-passed-workspace` создаётся новый диск и выполняются две загрузки.
Для смены нижнего слоя добавить этот параметр с путём к закрытому каталогу
двух успешных загрузок на другом SquashFS. Новый каталог должен отсутствовать.
Использовать только собственные доверенные файлы: хеширование проверяет
неизменность локальных данных, но не аутентифицирует их источник. Диски,
initrd, временные исходники с кодом входа и serial остаются локальными.

`python3 -B research/permanent-installation/scripts/test_full_persistent.py`
проверяет пять отказов до запуска VM: несовпадение хеша, отсутствие успешного
отчёта, символическая ссылка, занятый каталог назначения и неизвестный APK.

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.

## Визуализации фактического serial-журнала

![До перезагрузки — фактический serial](assets/before-reboot.png)

![После аварийного завершения — фактический serial](assets/after-crash-reboot.png)

Это визуализации сохранённого serial, не снимки GUI/framebuffer. Исходные журналы остаются private. Публичные packagehashes — download-provenance.json; первоначальный опыт без wallpaperURI сохранён отдельно в privateworkspace.
