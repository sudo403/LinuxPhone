# Матрица устранения рисков

Номера A и R — строки исходных AUDIT_REPORT.md и RISK_REPORT.md из набора evidence/input-reports.sha256. Ссылки относятся к текущему форку. FIXED относится только к названной локальной ошибке. MITIGATED означает частичное снижение риска, ISOLATED обозначает исключённый путь, BLOCKED требует новых доказательств. Тексты исходных операций служат идентификаторами и не предназначены для запуска.

В таблице K обозначает components/pmaports-oriole/device/linux-postmarketos-gs101. Номер патча в K указывает его префикс. T обозначает tests/test_ с расширением .py.

|Источник и проблема|Статус|Файл и коммит|Проверка|Остаток|
|---|---|---|---|---|
|A3, 19–24 · locked A, состояние B и откат|BLOCKED|safe/installer.py 58f8bd9c|T installer|Нет чтения ARB и независимой версии B.|
|A22–23 · общие разделы и COW|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|A24, 78 · контакт USB|BLOCKED|safe/installer.py 58f8bd9c|T installer, faults|Нужен исправный USB и контроль питания.|
|A28–32 · ветки, версии и доверие к пакетам|MITIGATED|safe/prepare.py d13fb2e3|T profiles|Нет полного транзитивного замка зависимостей и rootfs.|
|A32, 36 · нет проверенного чистого старта|BLOCKED|safe/kernel_check.py 7a0e68e8|evidence/kernel-development.log|Полная компоновка, пакеты и аппаратные испытания отсутствуют.|
|A36, 40 · требование A1 и сравнение загрузчика|MITIGATED|safe/compare.py 67edfc15|T parts|Совпадение интерфейсов не доказывает работу на A2.|
|A41 · вложенный план и system_other|MITIGATED|safe/recovery.py e72fcf81|T recovery, evidence/validation.json|Проверены данные ZIP, конкретный путь восстановления не подтверждён.|
|A42, 46 · флаги верхнего vbmeta|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|A43 · различия разделов|MITIGATED|safe/compare.py 67edfc15|T parts|Совпадение интерфейсов не доказывает работу на A2.|
|A44 · отказ в распознавании A2|FIXED|components/oriole-android-parts/oriole_android_parts/factory.py 67edfc15|T parts, apks|Извлечение подтверждено, запуск не проверен.|
|A52 · обе цепочки и прямой devinfo|ISOLATED|scripts/slot-fastboot.sh 24dc6531|T retired, faults|Внешний инструмент или загрузчик может менять состояние.|
|A52 · подтверждение, fallback и смешанная пара|MITIGATED|safe/transaction.py 5c92a6a0|T faults|Только память. Нет атомарной пары, физического readback и подтверждения старта.|
|A52 · bBootLunEn|MITIGATED|K/0001 f5ee18f9|T kernel, evidence/kernel-development.log|Закрыт sysfs. Действия загрузчика остаются неизвестными.|
|A53 · Goodix, mfg_data, persist, RPMB|ISOLATED|components/oriole-fingerprint/src/storage.py 3497bb68, 662cb539|T isolation, test_storage.py|Нет доказательства корректности Trusty и RPMB.|
|A54 · PTY и несвоевременная копия|MITIGATED|safe/backup.py 29566ce7, 395baeae|T backup|Два чтения и хеши не заменяют согласованный снимок до разблокировки.|
|A54 · rootfs и PIN|MITIGATED|safe/luks.py c2cb7e9f|T luks|Проверен только новый файл. Нет миграции и восстановления на телефоне.|
|A54 · модемные шаблоны|ISOLATED|safe/prepare.py d13fb2e3|T profiles, apks|Не подтверждены EFS, выбор modem и взаимодействие RIL.|
|A54 · Weaver|ISOLATED|components/oriole-fde/src/weaver.h c2cb7e9f|T luks|Titan закрыт. Не реализована разблокировка корня.|
|A55 · глобальная политика GNSS и FP|FIXED|components/oriole-gnss/src/gnss-oriole-start 3497bb68|T isolation|Автозагрузка dummy.pol устранена. Нет рабочей политики HAL.|
|A56 · DECON, PCIe, питание, часы, камеры|MITIGATED|profiles/soc.APKBUILD de84b376, K/0002 94608832|T profiles, kernel|Прямой хук снят. MMIO драйверов и терморежим требуют стенда.|
|A56 · запись состояния батареи|MITIGATED|K/0001 f5ee18f9, bb49a970|T kernel, profiles|Путь драйвера закрыт. Физические транзакции не измерены.|
|A57 · тестовые перезапуски и EUB|ISOLATED|historical/scripts 24dc6531, ba4e7212|T retired|Вручную переданный интерпретатору архивный файл всё ещё опасен.|
|A58 · ядро и права|MITIGATED|profiles/hardened.json d13fb2e3|T profiles, evidence/configs.log|Окончательная политика, подписи модулей и права не аттестованы.|
|A59 · пароль в SSH, обёртки и lax|ISOLATED|historical/scripts 24dc6531, ba4e7212|T retired|Вручную переданный интерпретатору архивный файл всё ещё опасен.|
|A63 · сетевые рецепты и остатки старого дерева|MITIGATED|safe/prepare.py d13fb2e3|T profiles|Нет полного транзитивного замка зависимостей и rootfs.|
|A64 · произвольный URL и предупреждение о хеше|FIXED|components/oriole-android-parts/oriole_android_parts/cli.py ddd007fa, c490d04a|T parts, apks|URL и неверный хеш отвергаются. Закрытый код всё ещё недоверенный.|
|A65 · LTO, SUPL, время и Wi-Fi|MITIGATED|components/oriole-system/Makefile de84b376|T profiles, isolation|Нет автозапуска в локальном пакете. Не проверен сетевой трафик всей ОС.|
|A66 · сторонние помощники|ISOLATED|evidence/prebuilt.tsv c490d04a|T parts, apks|Не воспроизведены 15 ELF из исходников.|
|A67 · неизученное поведение и трафик|MITIGATED|components/oriole-system/Makefile de84b376|T profiles, isolation|Нет автозапуска в локальном пакете. Не проверен сетевой трафик всей ОС.|
|A71–73 · границы статического анализа|BLOCKED|safe/kernel_check.py 7a0e68e8|evidence/kernel-development.log|Полная компоновка, пакеты и аппаратные испытания отсутствуют.|
|A77 · утрата данных владельца|BLOCKED|safe/backup.py 395baeae|T backup|Нет доступа до первого старта, нет копии ключей и eSIM.|
|A78 · место и вторая копия|BLOCKED|safe/kernel_check.py 7a0e68e8|evidence/kernel-development.log|Полная компоновка, пакеты и аппаратные испытания отсутствуют.|
|A79 · OEM и B|BLOCKED|safe/installer.py 58f8bd9c|T installer|Нет чтения ARB и независимой версии B.|
|A79 · незавершённое OTA|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|A80 · нет допуска к запуску|BLOCKED|safe/kernel_check.py 7a0e68e8|evidence/kernel-development.log|Полная компоновка, пакеты и аппаратные испытания отсутствуют.|
|R6 · обрыв USB|BLOCKED|safe/installer.py 58f8bd9c|T installer, faults|Нужен исправный USB и контроль питания.|
|R7 · ARB|BLOCKED|safe/installer.py 58f8bd9c|T installer|Нет чтения ARB и независимой версии B.|
|R8 · Virtual A/B|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R9 · уникальные данные|BLOCKED|safe/backup.py 395baeae|T backup|Нет доступа до первого старта, нет копии ключей и eSIM.|
|R10 · утрата Fastboot|ISOLATED|scripts/slot-fastboot.sh 24dc6531|T retired, faults|Внешний инструмент или загрузчик может менять состояние.|
|R18 · 3–23, 25–30. Подготовка|MITIGATED|safe/compare.py 67edfc15|T parts|Совпадение интерфейсов не доказывает работу на A2.|
|R19 · 31. `fastboot flashing unlock`|ISOLATED|safe/installer.py 58f8bd9c|T installer|Смена блокировки вне программы угрожает данным.|
|R20 · 32. unzip и cd|MITIGATED|safe/recovery.py e72fcf81|T recovery, evidence/validation.json|Проверены данные ZIP, конкретный путь восстановления не подтверждён.|
|R21 · 33. `./flash-all.sh`|ISOLATED|safe/installer.py 58f8bd9c|T installer, evidence/zip.log|Нет записи. Повреждение ранних разделов может быть необратимым.|
|R22 · 36. Повторная блокировка|ISOLATED|safe/installer.py 58f8bd9c|T installer|Смена блокировки вне программы угрожает данным.|
|R23 · 38–51. clone, build, prebuilt|ISOLATED|evidence/prebuilt.tsv c490d04a|T parts, apks|Не воспроизведены 15 ELF из исходников.|
|R24 · 53–70. init, clone, install-into-pmaports, mkdir, cp, index, install, export|MITIGATED|safe/prepare.py d13fb2e3|T profiles|Нет полного транзитивного замка зависимостей и rootfs.|
|R25 · 74–80. cp, printf и dd в файл|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|R26 · 81. `fastboot getvar current-slot`|MITIGATED|safe/installer.py 58f8bd9c|T installer|Текущий слот не подтверждает здоровье B.|
|R27 · 82. `fastboot flash vbmeta_a …`|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|R28 · 83. `fastboot erase dtbo_a`|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R29 · 84. `pmbootstrap flasher flash_rootfs`|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R30 · 85. `fastboot flash boot_a …`|MITIGATED|safe/transaction.py 5c92a6a0|T faults|Только память. Нет атомарной пары, физического readback и подтверждения старта.|
|R31 · 86. `fastboot flash vendor_boot_a …`|MITIGATED|safe/transaction.py 5c92a6a0|T faults|Только память. Нет атомарной пары, физического readback и подтверждения старта.|
|R32 · 87–91. `fastboot reboot`|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R33 · 95–102. ssh -t … dd if=… > файл|MITIGATED|safe/backup.py 29566ce7, 395baeae|T backup|Два чтения и хеши не заменяют согласованный снимок до разблокировки.|
|R34 · 104–105. GN1 calibration|ISOLATED|safe/prepare.py d13fb2e3|T profiles, apks|Нужны проверка OIS и валидатор калибровки.|
|R35 · 109–114. Подключение репозитория, `oriole-upgrade --check`|MITIGATED|safe/prepare.py d13fb2e3|T profiles|Нет полного транзитивного замка зависимостей и rootfs.|
|R36 · 114–120. upgrade и rollback|ISOLATED|components/oriole-system/src/oriole-upgrade 24dc6531|T retired, profiles|Безопасное обновление rootfs и откат пакетов пока отсутствуют.|
|R37 · 122–126. `fastboot flash --slot=b bootloader …`|ISOLATED|safe/installer.py 58f8bd9c|T installer, evidence/zip.log|Нет записи. Повреждение ранних разделов может быть необратимым.|
|R38 · 127. `fastboot flash --slot=b radio …`|ISOLATED|safe/installer.py 58f8bd9c|T installer, evidence/zip.log|Нет записи. Повреждение ранних разделов может быть необратимым.|
|R39 · 128. unzip -o|MITIGATED|safe/recovery.py e72fcf81|T recovery, evidence/validation.json|Проверены данные ZIP, конкретный путь восстановления не подтверждён.|
|R40 · 129. цикл flash --slot=b pvmfw|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R41 · 129. тот же цикл vbmeta_system|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|R42 · 129. тот же цикл vbmeta_vendor|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|R43 · 130. flash vbmeta_b|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|R44 · 131. erase dtbo_b|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R45 · 132. flash boot_b|MITIGATED|safe/transaction.py 5c92a6a0|T faults|Только память. Нет атомарной пары, физического readback и подтверждения старта.|
|R46 · 133. flash vendor_boot_b|MITIGATED|safe/transaction.py 5c92a6a0|T faults|Только память. Нет атомарной пары, физического readback и подтверждения старта.|
|R47 · 136. kernel-update --status|MITIGATED|safe/installer.py 58f8bd9c|T installer|Текущий слот не подтверждает здоровье B.|
|R48 · 138–141. flash-all.sh|MITIGATED|safe/recovery.py e72fcf81|T recovery, evidence/validation.json|Проверены данные ZIP, конкретный путь восстановления не подтверждён.|
|R56 · flash-all.sh 1–20, проверка версии|MITIGATED|safe/recovery.py e72fcf81|T recovery, evidence/validation.json|Проверены данные ZIP, конкретный путь восстановления не подтверждён.|
|R57 · 21. flash bootloader|ISOLATED|safe/installer.py 58f8bd9c|T installer, evidence/zip.log|Нет записи. Повреждение ранних разделов может быть необратимым.|
|R58 · 22–23. reboot-bootloader и sleep 5|ISOLATED|safe/installer.py 58f8bd9c|T installer, evidence/zip.log|Нет записи. Повреждение ранних разделов может быть необратимым.|
|R59 · 24. flash radio|ISOLATED|safe/installer.py 58f8bd9c|T installer, evidence/zip.log|Нет записи. Повреждение ранних разделов может быть необратимым.|
|R60 · 25–26. reboot-bootloader и sleep 5|ISOLATED|safe/installer.py 58f8bd9c|T installer, evidence/zip.log|Нет записи. Повреждение ранних разделов может быть необратимым.|
|R61 · 27. fastboot -w update, предобработка|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R62 · fastboot-info 1–3. version 1, flash boot|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R63 · 4. flash dtbo|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R64 · 5. flash pvmfw|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R65 · 6. flash vendor_boot|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R66 · 7. flash --apply-vbmeta vbmeta|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|R67 · 8. flash vbmeta_system|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|R68 · 9. flash vbmeta_vendor|ISOLATED|safe/installer.py 58f8bd9c|T installer, parts|Подписи кандидата Linux отсутствуют.|
|R69 · 10. reboot fastboot|ISOLATED|safe/recovery.py e72fcf81|T recovery, installer|Операция отсутствует. При внешней записи возможна потеря Fastboot или AVB.|
|R70 · 11. update-super|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R71 · 12. flash system|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R72 · 13. flash system_ext|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R73 · 14. flash product|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R74 · 15. flash vendor|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R75 · 16. flash vendor_dlkm|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R76 · 17. flash --slot-other system system_other.img|BLOCKED|safe/recovery.py e72fcf81|T installer, recovery|Нельзя доказать завершение merge или независимость super.|
|R77 · 18. if-wipe erase userdata|BLOCKED|safe/backup.py 395baeae|T backup|Нет доступа до первого старта, нет копии ключей и eSIM.|
|R78 · 19. if-wipe erase metadata|BLOCKED|safe/backup.py 395baeae|T backup|Нет доступа до первого старта, нет копии ключей и eSIM.|
|R88 · oriole-system/src/oriole-mark-boot-successful:15–58, dd|ISOLATED|scripts/slot-fastboot.sh 24dc6531|T retired, faults|Внешний инструмент или загрузчик может менять состояние.|
|R89 · oriole-kernel-update:150–163, 240–248|MITIGATED|safe/transaction.py 5c92a6a0|T faults|Только память. Нет атомарной пары, физического readback и подтверждения старта.|
|R90 · kernel-update, 75–82,122–128,249–253|ISOLATED|scripts/slot-fastboot.sh 24dc6531|T retired, faults|Внешний инструмент или загрузчик может менять состояние.|
|R91 · kernel-update, 105–109,251–253 и drivers/ufs/core/ufs-sysfs.c:1825–1858|MITIGATED|K/0001 f5ee18f9|T kernel, evidence/kernel-development.log|Закрыт sysfs. Действия загрузчика остаются неизвестными.|
|R92 · oriole-upgrade:300–363, 378 и далее|ISOLATED|components/oriole-system/src/oriole-upgrade 24dc6531|T retired, profiles|Безопасное обновление rootfs и откат пакетов пока отсутствуют.|
|R93 · oriole-modem/src/modem-env:24–33,53–66,80–97|ISOLATED|safe/prepare.py d13fb2e3|T profiles, apks|Не подтверждены EFS, выбор modem и взаимодействие RIL.|
|R94 · oriole-system/src/oriole-haptics-calibration, oriole-audio/src/oriole-audio, oriole-sensors/src/oriole-sensors-prepare|ISOLATED|profiles/development.json 9db76e62|T profiles, isolation|Потребуются безопасные чтения persist и выделение AoC.|
|R95 · oriole-fingerprint/src/fp-storage:8–29, storage.py:195–297|ISOLATED|components/oriole-fingerprint/src/storage.py 3497bb68, 662cb539|T isolation, test_storage.py|Нет доказательства корректности Trusty и RPMB.|
|R96 · oriole-fde/src/oriole-weaver.c и weaver.h|ISOLATED|components/oriole-fde/src/weaver.h c2cb7e9f|T luks|Titan закрыт. Не реализована разблокировка корня.|
|R97 · kernel-cmdline.conf, max17042_battery.c, max77759_fg_model.c|MITIGATED|K/0001 f5ee18f9, bb49a970|T kernel, profiles|Путь драйвера закрыт. Физические транзакции не измерены.|
|R98 · port/scripts/ram-boot.sh:14–51|ISOLATED|historical/scripts 24dc6531, ba4e7212|T retired|Вручную переданный интерпретатору архивный файл всё ещё опасен.|
|R99 · port/scripts/slot-fastboot.sh:11–32|ISOLATED|scripts/slot-fastboot.sh 24dc6531|T retired, faults|Внешний инструмент или загрузчик может менять состояние.|
|R100 · port/scripts/kaltstart-rettung.sh:13–47|ISOLATED|scripts/slot-fastboot.sh 24dc6531|T retired, faults|Внешний инструмент или загрузчик может менять состояние.|
|R101 · port/scripts/fde-abbild.sh и fde-pin-probe.sh|MITIGATED|safe/luks.py c2cb7e9f|T luks|Проверен только новый файл. Нет миграции и восстановления на телефоне.|
|R80 · продолжение скрипта после ошибки|MITIGATED|safe/recovery.py e72fcf81|T recovery, evidence/validation.json|Проверены данные ZIP, конкретный путь восстановления не подтверждён.|
|R105 · зависимость от привилегированного чтения|MITIGATED|safe/backup.py 29566ce7, 395baeae|T backup|Два чтения и хеши не заменяют согласованный снимок до разблокировки.|
|R107 · временный старт после прежних изменений|BLOCKED|profiles/init a3b0f2b3|T ramdisk, kernel|Изолированный архив не подтверждает RAM-старт без записей.|
