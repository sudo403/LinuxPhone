# NI-03.6 — Bluetooth oriole

## Подтверждённая конфигурация

Контроллер — Bluetooth-часть BCM4389; локальный порт явно обрабатывает **BCM4389C1**. Wi-Fi и BT принадлежат одному combo chip, но используют разные host transports: Wi-Fi PCIe, Bluetooth HCI UART/serdev. Независимые программные интерфейсы не доказывают независимость всех физических rails/clocks/reset.

| Локальный источник (от `~/Apps/LinuxPhone`) | Точный факт |
|---|---|
| `work/ni03/linux/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi:1313–1331` | `serial_16`, `brcm,bcm4389-bt`; shutdown gpp16-2, device-wake gpp14-3, host-wake gpa6-6; max-speed 4000000; комментарий clock 196.608 МГц / 49. Это local DT, не независимое измерение скорости. |
| `work/ni03/linux/drivers/bluetooth/hci_bcm.c:701,770,1708–1710,1819–1842` | Локальные download/startup quirks и BCM4389 device-data; SCO у этого варианта связан с PCM/AoC, не автоматически HCI audio. |
| `work/ni03/linux/drivers/bluetooth/btbcm.c:211–214,518,678–706` | C1 subversion 0x6209, board-specific HCD filename construction и local fast-download path. |
| `outputs/oriole-interactive-03.5.2/kernel.config:1624–1662` | BT=m, HCIUART=m, SERDEV/H4/BCM включены, RFCOMM/HIDP модули; **BT_LE выключен**. BLE-клавиатуру/мышь нельзя обещать по classic HIDP. |
| `oriole-android-parts/manifest/packages/firmware-google-oriole-bt.json` | Stock-private `vendor:/firmware/brcm/BCM.hcd` → `usr/lib/firmware/brcm/BCM4389C1.google,gs101-oriole.hcd`, версия package 0395. |

Модульная конфигурация не доказывает, что modules/firmware включены в конкретный RAM rootfs или соответствуют его release. Значения BT address из bootloader/chosen, pairing keys и уникальные данные не читались и не публикуются.

## Linux, BlueZ и питание

В [upstream hci_bcm](https://raw.githubusercontent.com/torvalds/linux/master/drivers/bluetooth/hci_bcm.c) описаны serdev, shutdown/wake GPIO, внешние reference/LPO clocks и VBAT/VDDIO. Это базовая архитектура, не доказательство переноса local C1 quirks в upstream. Локальные изменения надо сверить отдельно; HCI-UART driver presence не гарантирует успешный download/baud transition на GS101.

BlueZ работает с обычным зарегистрированным kernel HCI, Android Bluetooth HAL для keyboard/mouse client не обязателен. До появления hci interface установка `bluetoothd` сама аппаратную проблему не решит. Для гарнитур нужны ещё PipeWire/WirePlumber profiles, codec plugins, routing и отдельный микрофонный путь.

[Неофициальный Raven startup report](https://github.com/derekross/omarchy-mobile/issues/77) указывает на чувствительность combo-chip startup к timing/rails/LPO. Это lead для проверки, не oriole PASS и не основание переносить чужую задержку или power cycle. Точный источник/ownership всех VBAT/VDDIO/LPO rails конкретного конечного DT здесь не подтверждён — явный блокер автоматического radio bring-up.

## Отдельный безопасный эксперимент

В main ничего не включено автоматически. До экспериментального enablement нужны matching modules, законно доступная HCD и отдельная проверка UART clock/RTS/CTS/reset/wake/runtime PM с сохранением USB recovery. Установка firmwares из private stock manifest не разрешает их Git/public redistribution: см. [условия factory images](https://developers.google.com/android/images).

Первый допуск — read-only HCI enumeration с ограниченным timeout; затем разрешённая владельцем classic keyboard/mouse pairing в RAM. BLE потребует отдельного CONFIG_BT_LE изменения и нового допуска. Не отключать аутентификацию pairing, не писать keys/адреса в диагностические артефакты. После HID отдельно проверять scan/idle CPU/RAM, reconnect, suspend/wake и совместную работу Wi-Fi. Headset A2DP и HFP/SCO — разные проверки; наличие звука через A2DP не доказывает разговорный микрофонный тракт.

Статус NI-03.6: **source research complete; physical Bluetooth NOT TESTED**, выпуск не блокируется. Радио, питание, firmware и common runtime не менялись; новых фоновых процессов/нагрузки нет.
