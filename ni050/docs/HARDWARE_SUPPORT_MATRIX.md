# Карта поддержки

**PHYSICAL PASS** относится только к прежним измерениям с указанной версией. **READY FOR PHYSICAL TEST** означает возможность контролируемой попытки. **BUILD PASS** подтверждает состав, **OFFLINE PASS** — локальные испытания, **QEMU PASS** — сценарий на модели или ARM64-эмуляторе. **PARTIAL** означает, что работает часть цепочки. **BLOCKED** исключает физический опыт. **NOT IMPLEMENTED** обозначает отсутствующую функцию. **FAILED** отмечает конкретную неудачу. Пользовательское качество звука и плавность проверяются отдельно.

| Подсистема | Свидетельство | NI-05.2 на Pixel |
|---|---|---|
| Phosh, Phoc, Mali-G78, touch | PHYSICAL PASS NI-05.1. Сверены объекты Panfrost и драйвер ядра, реальная оболочка испытана с программной графикой в VM | READY FOR PHYSICAL TEST в двух Desktop |
| CPUFreq и тепло | PHYSICAL PASS NI-05.1. OFFLINE PASS, политика сверена с обоими DTB | READY FOR PHYSICAL TEST. Нагрузка с двумя радиотрактами новая |
| USB ACM, NCM, SSH | PHYSICAL PASS NI-05.1. OFFLINE PASS проверки маршрута и NAT | READY FOR PHYSICAL TEST |
| Wi-Fi | BUILD PASS DHD 1.4 с PCIe1. QEMU PASS HWSIM, DHCP и TLS | READY FOR PHYSICAL TEST, только Connectivity |
| Профиль сети | OFFLINE PASS, QEMU PASS при синтетическом SSID. Передача с реального ноутбука ещё не испытывалась | READY FOR PHYSICAL TEST при подтверждении в терминале |
| Bluetooth | BUILD PASS UART16 и HCD. QEMU PASS виртуальный H4 | READY FOR PHYSICAL TEST для HCI. HID после появления адаптера |
| Bluetooth Audio | QEMU PASS регистрации A2DPSource, PARTIAL для полного тракта | Попытка после сопряжения и появления выхода |
| USB-звук | OFFLINE PASS передачи PCM через SSH и FIFO | READY FOR PHYSICAL TEST для Nura_USB на ноутбуке. Внешний USB Audio Class BLOCKED |
| Встроенные динамики, микрофоны | OFFLINE PASS формы калибровки, нет аппаратной карты | BLOCKED |
| UFS | QEMU PASS команд и двух GPT. Подготовлен отдельный образ с отказом до host | BLOCKED, только dry-run |
| Установка | QEMU PASS поколений и отказов. План записи пуст | BLOCKED |
| Recovery | PHYSICAL PASS NI-05.1. Независимое меню и проверки выхода NI-05.2 | READY FOR PHYSICAL TEST, отдельно. Ремонт диска NOT IMPLEMENTED |
| Камеры | OFFLINE PASS и QEMU PASS преобразования синтетических RAW10/GB10 | BLOCKED, включая фронтальную |
| GPS | OFFLINE PASS синтетического NMEA. Нет источника fix | BLOCKED |
| LTE | Контроль окон памяти и пассивных сообщений SIT. Нет рабочего канала CP | BLOCKED. Звонки и IMS NOT IMPLEMENTED |
| Видео | PHYSICAL PASS воспроизведения NI-05.1. QEMU PASS программного FFmpeg | Просмотр готов. MFC BLOCKED |
| Сон | PHYSICAL PASS отключения экрана NI-05.1. QEMU PASS s2idle/PL031 | Для дисплея READY FOR PHYSICAL TEST. Системный сон BLOCKED |
| Аккумулятор | PHYSICAL PASS прежнего считывания. OFFLINE PASS сверки единиц и расхождений | READY FOR PHYSICAL TEST телеметрии. Здоровье PARTIAL |
| Датчики и яркость | PARTIAL. Доступно чтение состояний UPower и IIO | Ручная яркость доступна для проверки. Автоматические функции BLOCKED |
| Клавиатура и жесты | PHYSICAL PASS обеих сторон NI-05.1. OFFLINE PASS тестов отмены. OSK синхронизируется с D-Bus | READY FOR PHYSICAL TEST обычного жеста и OSK. Сворачивание и свободный свайп PARTIAL, вне образов |
| Учётные записи | QEMU PASS PAM, Polkit, LUKS2 и USB-разработки в стенде | PARTIAL. В RAM оставлена лабораторная сессия |
