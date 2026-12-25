# Обновления Nura

Цель: отделить immutable base от пользовательских данных и не выдавать marker test за готовый updater.

Проектируемый протокол: загрузить candidate в новый файл/область, ограничить размер/время, проверить подпись/manifest/совместимость boot и data schema, завершить запись с fsync, атомарно объявить candidate; загрузить ограниченное число попыток; health-check после полноценной загрузки; лишь затем подтвердить successful. Сохранять previous known-good, recovery и запас места.

Внутренний Nura A/B не должен менять Android active-slot. «Два root файла» не дают сами по себе bootloader retry accounting, antirollback или recovery. AVB/dm-verity требуют доверенного boot path; они рассматриваются только как штатная интеграция, без обхода.

Данные приложения: миграции должны иметь явно определённый forward/backward contract. Откат базы не означает безопасный откат изменённой БД. При несовместимой миграции требуется backup и отдельный recovery plan; не удалять пользовательские данные ради старого root.

VM доказал лишь atomic manifest marker A→B с fsync directory, сохранением A и последующим fallback marker. **Не доказаны** signed image admission, настоящий root switch, interrupted image download, watchdog, boot-count rollback или несовместимые data migrations.

STOP: нет места на candidate+reserve, неподтверждённая подпись/хэш, неизвестная версия данных, отсутствует предыдущая рабочая система, ошибки I/O/питания. Не переходить к physical update, пока эти сценарии не проверены в расширенной VM.

[AOSP A/B](https://source.android.com/docs/core/ota/ab/ab_implement), [dm-verity](https://docs.kernel.org/admin-guide/device-mapper/verity.html).

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.
