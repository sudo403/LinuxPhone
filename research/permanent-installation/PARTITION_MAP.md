# Карта разделов и границы знания

Физическая GPT/UFS в NI-03.6 не читалась. Нельзя выдавать структуру factory ZIP за фактические размеры/свободные области конкретного телефона. Локальные `evidence/stock.json` и `A2-index.json` подтверждают типы исследованных образов, а не право записи.

|Сущность|Что известно|Что не доказано / политика|
|---|---|---|
|boot|Есть локальный stock-index|Точные физические offset/size и актуальное содержимое не снимались|
|vendor_boot, dtbo|Есть локальные метаданные образов|Совместимость каждой будущей версии требует проверки|
|vbmeta, vbmeta_system, vbmeta_vendor|Присутствуют в stock-index|Нельзя отключать проверку или менять rollback metadata|
|pvmfw|Есть stock-index|Не место для rootfs|
|super|AOSP dynamic-partition container|Локальные размеры, группы, snapshot/merge-состояние неизвестны|
|metadata|AOSP может хранить metadata-encryption state|Не считать пустым служебным разделом|
|userdata|Android пользовательское хранилище|Зашифрованные данные не читать/переформатировать/переиспользовать|
|A/B|Владелец сообщил A active, B ранее unbootable|B НЕ резерв и НЕ свободное место|

`super` содержит logical partitions; имя `system` в factory manifest не означает отдельный свободный GPT диапазон. Virtual A/B snapshots и OTA merge дополнительно ограничивают допустимые операции. Никакого «уменьшить userdata на XGiB» без реальной карты, бэкапа и отдельного согласия.

## Только синтетическая карта опыта

Создан FILE `disk.img`: MBR, одна Linux partition type0x83, start LBA2048, length131072 sectors, ext4 64MiB, весь файл65MiB. Это произвольная карта QEMU, **не копия Pixel**. Сценарий не использует loop/mount host block devices.

Для будущего read-only исследования после разрешения нужны: нормализованные имя/тип/размер, logical metadata и OTA merge state; личные UUID/серийные номера исключить. До получения этих данных окончательная физическая карта остаётся blocker.

[AOSP dynamic partitions](https://source.android.com/docs/core/ota/dynamic_partitions/implement), [Virtual A/B](https://source.android.com/docs/core/ota/virtual_ab).

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.

## Фактический локальный factory ZIP (central directory)

Проверен уже имеющийся `oriole-cp3a.261005.002.a2-factory-3213dfd8.zip`; nested image ZIP хранится STORED. Прочитано только3101байт метаданных, extracted firmware payload=0. Скрипт scripts/factory-metadata.py ограничивает чтение и отказывает compressed nested ZIP.

**init_boot.img отсутствует в полном перечне innerZIP**. Это факт данного factoryarchive, не новый физический dump. super_empty.img — маленький metadata/sparse template, не размер super. userdata/metadata images отсутствуют в этом innerZIP; физические разделы от этого не исчезают.

|Factory image|Размер файла в архиве после ZIP decompression, bytes|Физический partition size|
|---|---:|---|
|vendor.img|648994816|Не измерен|
|system_other.img|143900672|Не измерен|
|system.img|1106501632|Не измерен|
|system_ext.img|443449344|Не измерен|
|boot.img|67108864|Не измерен|
|product.img|4308373504|Не измерен|
|vbmeta_system.img|4096|Не измерен|
|vbmeta_vendor.img|4096|Не измерен|
|vendor_boot.img|67108864|Не измерен|
|vbmeta.img|12288|Не измерен|
|super_empty.img|5080|Не измерен|
|vendor_dlkm.img|55853056|Не измерен|
|dtbo.img|16777216|Не измерен|
|pvmfw.img|1048576|Не измерен|
|abl.img|1888256|Не измерен|
|bl1.img|12288|Не измерен|
|bl2.img|544768|Не измерен|
|bl31.img|90112|Не измерен|
|gsa.img|282624|Не измерен|
|ldfw.img|4096000|Не измерен|
|modem.img|97701888|Не измерен|
|pbl.img|49152|Не измерен|
|tzsw.img|4943872|Не измерен|

Эти размеры подтверждают именно archived image files; sparse-format payload может описывать другое logicalspace. Нельзя суммировать image bytes и выводить free UFS или GPT offsets. Полный machine-readable инвентарь: factory-image-metadata.json. Firmware не извлекалось/не копировалось в repository.
