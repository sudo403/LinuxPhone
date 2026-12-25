# Открытые блокеры

1. Нет подтверждённой физической partition map/OTA merge state/free space; неизвестные размеры нельзя заполнять догадкой.
2. Текущий kernel сознательно UFS-off; GS101 source/DT присутствуют, но read-safe аппаратный путь не доказан.
3. Нет самостоятельной проверенной boot chain и независимой recovery; Android slot B небезопасен по исходному контексту.
4. VM — минимальный target/storage fixture: не Desktop/systemd disk-root, не GSettings/отрисовка обоев/screenshots, не signed base update.
5. Реальные произвольные crash points, interrupted update/low-space/fault injection, filesystem comparative tests ещё нужны.
6. Native apk trust/dependency/run/persistence подтверждены маленьким guest; network index/search и RAM-session helper ещё требуют end-to-end проверки вместе с USB интернетом.
7. Восстановление Android/own Linux encryption, ключевая политика и backup restore должны быть отдельно утверждены и испытаны; Android encrypted data не трогаем.
8. Charge/battery/thermal/suspend/wakeup/kernel admission до автономного использования остаётся общесистемным обязательством; не выводить PASS из одного приложения.

Не блокирует исследование: отсутствие cellular/camera для computer edition, отсутствие физического корпуса/трекбола. Не объявлять blocker только потому, что нет идеального dualboot: конечная replacement архитектура допустима после решения владельца.

Ни один пункт не разрешает physical writes. Для следующего шага нужен полный VM root clone с настоящим config/app persistence; для storage hardware — новое конкретное разрешение владельца и независимый rollback plan.

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.
