# Матрица NI‑03.6 и повторной приёмки

Номера относятся к разделам исходного задания. Пути к коду даны от
oriole-safe-a2/lab/interactive, пути research от корня соответствующей ветки.
Для каждого пункта указана граница подтверждения. HARDWARE VERIFIED относится
только к явно названным прошлым сеансам. SIMULATED означает тестовую модель.
QEMU VERIFIED относится к реально исполненному коду гостя. REGRESSION обозначает
обнаруженный дефект контроля, в последней колонке дано решение.

|ТЗ и требование|Статус|Реализация и место|Доказательство|Ограничение и действие|
|---|---|---|---|---|
|1. Сохранить ядро, DT, Mesa|IMPLEMENTED|kernel.config, images.json, mesa-runtime.sha256|9 совпадений с 03.5.2|Новый тест Mali ещё нужен|
|1, 2. Три кластера и возврат|HARDWARE VERIFIED|NI‑03.5.2, logs/ni.jrpod4jm|93 записи, schedutil, штатный возврат|Только история, итог INCOMPLETE|
|2. Разобрать все причины отказа|IMPLEMENTED|report.py, test361.py|Повтор 44 неизменённых файлов, 5 отказов|Не пересчитывать старый допуск|
|2. Монотонность и длительность|IMPLEMENTED|diag.h, flight35.h, thermal35.h|test036_timing, test036_wire, 60 X036|Проверить на GS101|
|2, 18. QoS, deadline, нагрев, внешние лимиты|SIMULATED|thermal35.h, test352.c|25 сценариев и 1000 циклов, ASan/UBSan, ARM64|Модель sysfs, нужен Power Probe|
|2, 19. Достоверность PASS|REGRESSION|stability351.py, launcher.py|test361, ложный итог без исходного потока и конфликт завершения|Исправлено в 03.6.1, локальные файлы требуют доверенного хоста|
|3. NCM вместе с двумя ACM|PARTIAL|usb.c, handoff.h, host03/session.py|Код gadget и PTY, virtio в VM|Нужна проверка перечисления и одновременной нагрузки USB|
|3. Профиль, MTU, IPv4/IPv6, SSH|SIMULATED|host03/session.py, nura-usb|test_network36, test_launcher03|Нужны настоящий NM, проверка адресов и host key|
|3. Cleanup, отключение, Ctrl+C, default route|PARTIAL|Session.close, lease D-Bus, netlab.py|Модели, PTY, veth down/up и сравнение маршрута|Проверить SIGKILL и возврат с реальным NM|
|3. NAT, DNS, TLS|IMPLEMENTED|research/ni037/netlab.py|Два veth, nft, dnsmasq, HTTPS с проверкой CA|Изолированное ядро хоста, без внешней сети и ACM|
|3. Фильтрация на госте|MISSING|CONFIG_NF_TABLES=m, modules_disabled|Гостевой отказ nft|Онлайн закрыт кодом 03.6.1, нужен отдельный встроенный фильтр|
|4. BCM4389 и firmware|PARTIAL|WIFI_RESEARCH, WIFI_SUPPORT, HARDWARE_ROADMAP|DT и локальный конфиг|Нужны проверенные SKU, NVRAM и питание|
|4. Wi-Fi клиент WPA и Phosh|MISSING|PCIe1 и драйвер не активны|Аудит ядра|Проверить отдельным вариантом, без ключей в журналах|
|5. Сеть в Monitor|QEMU VERIFIED|mobile/bin/nura-monitor, mobile/network36|Пять вкладок и отсутствие интерфейса на снимке|Сигнал, скорость, адрес и DNS реального NCM не проверены|
|5. GNOME, D-Bus, права lab|PARTIAL|nura-usb, GNOME Settings|Снимок Network Unavailable|В автономном госте NM не запущен, нужна проверка с интерфейсом|
|6. Phosh, Phoc, Wayland, терминал, файлы|QEMU VERIFIED|vmwire03.py, research/ni037/desktop.py|Вход, uname -m, Home, изменение обоев в VM|Физический экран отдельно|
|6. Firefox, viewport, touch, Canvas|QEMU VERIFIED|browser-tests.html, desktop.py|360×666 CSS, счётчик касания, прокрутка и увеличение двумя контактами|WebGL в VM программный, аппаратный декодер не проверен|
|6. Экранная клавиатура|QEMU VERIFIED|Squeekboard, форма Browser Lab|Снимок osk.png и журнал запуска|Не проверен ввод пароля Wi-Fi|
|6. Реальный HTTPS Firefox, порталы и загрузки|PARTIAL|FIREFOX_REPORT, browser-tests.html|Локальный файл, TLS только на отдельном стенде|FUSE=m, портал документов отсутствует, нужны E2E clipboard и download|
|7. Основа и штатный APK|QEMU VERIFIED|ni036/nura-packages, apkcheck.py|aarch64 musl, APK 3, tree и musl, подписи и удаление|Новый индекс и смена версии ещё нужны|
|7. Ограничение ресурсов RAM|SIMULATED|ni036/test_packages.py|Порог памяти, места, размера и защита системных пакетов|В полной RAM VM выполнен status, установка по сети не проверена|
|7. Прерывание и целостность|PARTIAL|apkcheck.py, recovery.py|Прерывание на блокировке, сравнение БД и ENOSPC ext4|Нужна проверка посередине записи APK|
|8. Bluetooth|PARTIAL|BLUETOOTH_RESEARCH, HARDWARE_ROADMAP|UART16 и проверка конфига|HCD, BlueZ, HID и coexistence не испытаны|
|9. Звук|PARTIAL|AUDIO_RESEARCH, HARDWARE_ROADMAP|DT AoC и CS35L41|Нужны IPC, PCM, питание и защита динамиков|
|10, 11. Карта A2, AVB, Virtual A/B|IMPLEMENTED|research/permanent-installation/PARTITION_MAP, BOOT_ARCHITECTURE|23 файла фабричного архива, нет init_boot|Нет проверки живой разметки, B не резерв|
|12. Исследование UFS|PARTIAL|UFS_RESEARCH, scripts/ufs-research.fragment|Исходники, DT, запрет в ядре|PHY, PM и путь восстановления требуют отдельного этапа|
|13, 14. Архитектуры, ФС и место|IMPLEMENTED|INSTALLATION_FEASIBILITY, STORAGE_ARCHITECTURE, FILESYSTEM_COMPARISON|Варианты A–E и бюджеты 16/32 ГиБ|Оценка, нет подтверждённого свободного места|
|15. Установка и перезапуск|QEMU VERIFIED|installer.py, instrument.py|Три загрузки двух баз, сохранены файл, Phosh, Nautilus, tree|Хост задаёт ядро и initrd|
|15. Авария и восстановление|PARTIAL|crash.sh, recovery.py|Остановка после sync, обрыв переключения, восстановление ext4|Нет обрыва питания в середине записи и независимого recovery|
|16, 17. Переход к карманному ПК|PARTIAL|INSTALLATION_ROADMAP, HARDWARE_READINESS|План и перечень аппаратных зависимостей|Проверить сон, пробуждение, USB Host, хаб, заряд и ориентацию|
|18. Работники, датчики и supervisor|SIMULATED|test351_child, test35, thermal_test|Ошибки чтения, аварийные выходы, сигналы|Физическая потеря питания не испытывалась|
|1, 18. Архив Mali и Android 03.4.2|HARDWARE VERIFIED|gpu-diagnostics и session-status трёх сеансов|12 пар RGBA, статусы 0, Panfrost, Android verified|Только история, у следующей пробы 03.5 статус −1|
|18. Графика A–H, KMS, DMA-BUF, GLES|PARTIAL|test33, test34, test341, test342, gate34|22 кадра Mesa, ошибки модификатора и импорта, неполные jobs|Это регрессии хоста, нужен аппаратный повтор|
|19. Раздельные режимы и offline|IMPLEMENTED|nura-run, eligibility341, launcher|check и eligibility, тесты отказа без Power|Онлайн временно запрещён, переходы вручную|
|20. RAM-only и защита|IMPLEMENTED|kernel.config, init, тестовый boot.img|UFS/PHY выключены, AVB отверг изменённую копию, modules_disabled в VM|Физический тест не проводился|
|21–23. Документы, передача и Git|IMPLEMENTED|ni036, research/permanent-installation, research/ni037|Проверка комплектов, отчёт, отдельные ветки|HANDOFF-036 не найден, добавлен HANDOFF.md|
