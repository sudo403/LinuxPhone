# Офлайн-проверки352

Production-код используется напрямую. До изменения оригинал351 воспроизвёл132104;
исправленный код на той же последовательности даёт0. Baseline header берётся
из pinned commit, а не правится для получения нужного результата.

|Сценарий|Ожидаемый результат|
|---|---|
|1. NORMAL/WARM/NORMAL immediate|CONFIRMED, errors0|
|2–8. Delay1/5/20/50/100/250/500ms|PENDING→CONFIRMED, errors0|
|9. Delay за пределом1s|READBACK_TIMEOUT, отмена/защитный отказ|
|10. Разные задержки трёх кластеров|Все подтверждены независимо|
|11–12. Async down/up|Старое значение не считается подтверждением|
|13. Уже действующий внешний cap|Сохранён, не повышается|
|14. Внешнее изменение во время pending|EXTERNAL_LIMIT, fail closed|
|15. Постороннее/промежуточное повышение|MAX_ABOVE_CONFIRMED/REQUEST, отказ|
|16. Reheat во время восстановления|Новый строгий target сразу заменяет pending|
|17. Governor change|GOVERNOR_CHANGED, отказ|
|18–19. Read/write error|Точный errno, отказ|
|20. Нет ожидаемого изменения|Конечный timeout, без бесконечных записей|
|21. seq%16 после подтверждения|Ошибок нет|
|22. Три policy одновременно|Корректные независимые состояния|
|23.1000циклов со смешанными задержками|Errors0, ровно2 max writes/policy/cycle|
|24. NORMAL/WARM/THROTTLE/CRITICAL|Реальные OPP не выше бюджетов|
|25. Последовательное охлаждение|Подтверждённое восстановление без stale cache|

ASan/UBSan и ARM64 QEMU user-mode выполняют тот же transition test.
Существующие test03 регрессии проходят; неизменённый18s shell, pending freshness,
host сообщения, раздельные временные снимки и fail-closed proof проверяются отдельно.
Реальный последний Power-сеанс переобработан только в новом каталоге; SHA всех
оригинальных файлов до/после совпали. Дополнительно проверены exact target после deadline при sparse poll (отказ),
точное подтверждение на границе1s (допуск) и bounded число writes.
Новый результат FAIL/VALIDATION ERROR/
CPUFreq controller/thermal NO/Android VERIFIED/hardware UNKNOWN.

Также выполнена системная ARM64 QEMU virt загрузка с initramfs/RAM root/systemd
PID1. Нет host USB/network/writable disks. GS101 policies/датчики не эмулируются,
успех физической Power Probe не заявляется. QEMU virt не использует handset
identity bypass: отдельный существующий VM fixture не включён в boot.img.

Boot/initramfs собираются дважды и сравниваются. SquashFS не пересобирается,
а сохраняется побайтно351. Исходная физическая цель остаётся непроверенной352.
