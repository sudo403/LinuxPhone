# Аппаратная поддержка · состояние NI-05.1

В столбце Android приведены наблюдения с подключённого oriole MP1.0. Там, где указана версия 05.0, речь о журнале физического Linux. Все испытания 05.1 на телефоне имеют статус NOT TESTED.

| Компонент | Android A2 или NI-05.0 | NI-05.1 | Следующая проверка и код |
|---|---|---|---|
| Desktop | 05.0 PHYSICAL PASS для Phosh, GTK и Panfrost | RAM · BUILD PASS | На Pixel сверить GPU, GTK, прокрутку и браузер раздельно. mesa, interactive |
| Ввод | 05.0 377 касаний, 0 ошибок | Новый жест OFFLINE PASS | Проверить при открытой OSK и в Firefox. mesa/edge.c |
| Recovery | 05.0 112 сообщений, экран с логотипом | Меню OFFLINE PASS, возврат QEMU PASS | Проверить fbdev, громкость и возврат. rescue/menu.h |
| Питание | WFI, три политики, deep только в Android | Нет глубокого сна | Офлайн сверить wake IRQ. Физически измерить ток без USB. interactive/ni04 |
| USB | 05.0 HTTPS после исправления FORWARD | OFFLINE PASS | Проверить автоматическое правило и очистку на Arch. host03/forward51.py |
| UFS | exynos-ufs, LU 0–3, 49 разделов по именам | Отказ QEMU PASS, доступ BLOCKED | Требуются VCC, reset, PHY, DMA и сверка геометрии на стенде. storage |
| Постоянная система | Virtual A/B и FBE Android | QEMU PASS на мини-базах и полных 05.0 → 05.1 → 05.0 | В VM совместить полный A/B с графическим входом и dm-crypt. Выбор ядра до PID 1 не реализован. generations |
| Wi-Fi | PCIe1 pcieh и bcmdhd4389, ROW | HWSIM QEMU PASS, RF BLOCKED | Без телефона проверить раннюю загрузку и отказ питания. На стенде отдельно HSI2 и INTx. wifi |
| Bluetooth | ttySAC16 и bcmbtlinux | H4 и BlueZ QEMU PASS, UART BLOCKED | Проверить serdev, HCD, адрес и wake до HID. wifi/radios.c |
| Камеры | LWIS, GN1, IMX355, IMX386 | RAW10 OFFLINE PASS, захват BLOCKED | Проверить граф CSI и IOMMU до питания IMX355. media/frame.c |
| GNSS | spi5.0, lhd, ttyBCM, IGnss | GGA OFFLINE PASS, позиция BLOCKED | Проверить бинарный транспорт и runtime до TTFF. media/gga.c |
| Модем | G5123B, CPIF, s51xx | LTE BLOCKED | Вне устройства проверить SIT и загрузку CP. На стенде начать со статуса. media/cpif.sh |
| Аудио | AoC, CS35L41 на SPI13 | ALSA null QEMU PASS, динамики BLOCKED | До внешней карты проверить USB host и питание. media/usb-audio.sh |
| Датчики | LSM6DSR, MMC56X3X, TMD3719, VD6282 | Автоповорот и автояркость NOT IMPLEMENTED | Офлайн проверить USF и принадлежность шин AoC. inventory.py |
| Отпечаток | goodix_fp и Goodix HAL | BLOCKED | Установить совместимость Trusty и libfprint без биометрии. FINGERPRINT.md |
| Учётные записи и разработка | RAM-пользователь lab | PAM, SFTP OFFLINE PASS | Вне устройства интегрировать Polkit и локальный диалог принятия ключа. access |
