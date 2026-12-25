# Загрузочная архитектура

Текущий RAM путь отделяет загрузочный код/ядро от переданного SquashFS и tmpfs upper. `lab/interactive/kernel03.sh` прямо запрещает включённые UFS config. Виртуальная init-программа не подключается к handset init.

Нужный постоянный путь: загрузчик → совместимый boot/vendor_boot/DT → kernel+initramfs → драйвер UFS и PHY → проверка выбранного Linux root → разблокировка собственных данных при необходимости → systemd. Ошибка любого шага должна вести в известный recovery, а не к автоматическому изменению Android.

`boot`, `vendor_boot`, `dtbo`, `vbmeta` и firmware имеют разные роли. Наличие файла `pvmfw` в локальном stock-index не означает, что его можно заменить Linux rootfs. Нельзя переносить общий рецепт `init_boot` с новых устройств на этот экземпляр: точный состав подтверждается локальным manifest, а отсутствующее имя остаётся неизвестным. Vendor ramdisk/DT зависят от версии формата и устройства.

## Совместимость и trust

Сохранять необходимые vendor firmware/DT/загрузочные зависимости до доказанного native replacement. Ключи штатной платформы не извлекаются. AVB и dm-verity рассматриваются как штатные механизмы проверки целостности; не предлагается обход. Собственная подпись образов Nura требует утверждённого пути доверия и управления обновлениями, а не только вычисления hash рядом с изменяемым образом.

Android boot A/B и будущие Nura root-A/root-B — **разные сущности**. Нельзя считать Android B резервом: по исходным сведениям он небезопасен. Recovery не может зависеть исключительно от него.

PASS будущего этапа: автономный cold boot, initramfs диагностирует выбранную генерацию, неподходящий образ отвергается, recovery доступна без rootfs. STOP: неизвестный формат/несовместимая DT/потеря recovery/неподтверждённые требования rollback. Этот этап не выполнен.

Источники: [vendor_boot](https://source.android.com/docs/core/architecture/partitions/vendor-boot-partitions), [AVB](https://source.android.com/docs/security/features/verifiedboot/avb), [boot flow](https://source.android.com/docs/security/features/verifiedboot/boot-flow).

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.

Проверка полного local factory innerZIP central directory подтвердила отсутствие init_boot.img; boot/vendor_boot header version4 отмечены existing stockindex. Точные archiveimagebytes перечислены в PARTITION_MAP.md; размеры физических разделов остаются неизвестными. Дополнительно обнаружены abl/bl1/bl2/bl31/gsa/ldfw/modem/pbl/tzsw/vendor_dlkm images; их замена не входит в scope.
