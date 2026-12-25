# NI-03.6 — исследование встроенного Wi-Fi oriole

## Результат и границы доказательства

Контроллер — **Broadcom BCM4389**, Wi-Fi через **PCIe1 GS101**. Уверенность высокая для подготовленной программной платформы oriole: согласуются DT, отдельное Google-дерево bcmdhd/bcm4389 и заводской manifest. Физический PCI ID конкретного телефона в этой работе не считан; новая аппаратная проверка не проводилась. NI-03.6 не получает физический Wi-Fi PASS по старым журналам другого ядра/порта.

В основной RAM-конфигурации NI-03.5.2 `CONFIG_PCIE_GS101` выключен. Одного NetworkManager недостаточно: нет готового проверенного транспортного пути к чипу. Отдельная Wi-Fi сборка требует изменения kernel/DT и контроля питания, поэтому непроверенный bring-up не включён в контрольный вариант с USB-интернетом.

## Проверенные локальные источники

Пути относительно `~/Apps/LinuxPhone`, номера строк относятся к исследованному локальному снимку.

| Источник | Факт |
|---|---|
| `work/ni03/linux/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi:98–115` | BCM4389, WL_REG_ON: gpp14-2, `regulator-wlan-en`, задержка 200000 мкс; platform compatible `android,bcmdhd_wlan`, channel 1, host-wake gpa7-0. Комментарии помечены local: это порт, не неизменённый Google DT. |
| тот же файл:999–1005 | PCIe1: `vpcie=wlan_en`, `vdd085_pcie1`, `vdd18_pcie1`; определения rails `:405` ldo17m и `:435` ldo19m; CLKREQ/PERST/host-wake/device-wake pinctrl. Исходное `status=okay` не доказывает активность узла в конечном RAM-DTB. |
| `bcmdhd-gs101/Kconfig:22–37,79–113` | bcmdhd с PCIe, BCM4389; отдельные firmware, NVRAM, CLM пути. Это out-of-tree дерево, не доказанный модуль текущего RAM-образа. |
| `bcmdhd-gs101/dhd_custom_google.c:388–420,577–578` | Выбор NVRAM/CLM по platform info; ожидание стабилизации питания. Нельзя без проверки заменить ROW/другую SKU-вариацию. |
| `outputs/oriole-interactive-03.5.2/kernel.config:1688–1710,1808` | cfg80211 и rfkill — модули; проверка подписанного regulatory.db включена; PCIe GS101 выключен. `:2459` выключает также WLAN_VENDOR_BROADCOM; WLAN=y/PCI=y сами по себе недостаточны. |
| `oriole-android-parts/manifest/packages/firmware-google-oriole-wlan.json` | Stock-private firmware 20.101.91, пять payload entries с SHA256. Это проверка состава manifest, не повторный hash всего factory ZIP. |

Требуемые артефакты manifest: `vendor:/firmware/fw_bcmdhd.bin`, `bcmdhd.cal`, `bcmdhd.cal_ROW`, `bcmdhd_clm.blob`, `bcmdhd_clm.blob_ROW`. Конечные имена должны соответствовать выбранному драйверу; Android `/vendor` нельзя слепо перенести в RAM-rootfs. NVRAM/CLM задают плату/радиопараметры, не являются паролями Wi-Fi; отсутствие правильной пары — блокер включения передатчика. Из телефона калибровка не извлекалась.

`oriole-android-parts/manifest/factory.json` связывает набор с oriole CP3A.261005.002.A1 и factory ZIP SHA256 `1257b58e11a666ecb8fe02330bf196a78d57f2bc85c1427b2aa98d68be50c258`. В этом направлении прочитаны только JSON-метаданные, новых payload extraction/скачиваний нет.

## Google, mainline и мобильные порты

Google предоставляет отдельный [bcm4389 Kbuild](https://android.googlesource.com/kernel/google-modules/wlan/bcmdhd/bcm4389/+/refs/tags/android-13.0.0_r0.74/Kbuild): задаёт DHD и отдельные FW/NVRAM пути. [dhd_common.c](https://android.googlesource.com/kernel/google-modules/wlan/bcmdhd/bcm4389/+/refs/tags/android-13.0.0_r0.74/dhd_common.c) обрабатывает FW/NVRAM/CLM. Локальная копия требует отдельного provenance/ABI-аудита относительно этого vendor-ядра; успешная компиляция на другом ядре не предполагается.

Проверен [mainline brcmfmac PCIe](https://raw.githubusercontent.com/torvalds/linux/master/drivers/net/wireless/broadcom/brcm80211/brcmfmac/pcie.c): опубликованный список firmware mappings содержит 4387/4388, но не 4389. Локальные `brcmfmac/pcie.c` и `chip.c` также не дали совпадения 4389. Вывод узкий: штатный mainline brcmfmac не считается готовым drop-in для этого чипа; это не доказательство невозможности отдельного backport.

[omamobile Raven WIFI-PLAN](https://github.com/derekross/omamobile/blob/main/device/raven/WIFI-PLAN.md) описывает экспериментальный brcmfmac/PCIe GS101 путь и необходимость правильных ROW-данных. Raven — другое устройство, его DT/физический результат не переносится на oriole. Локальные `oriole-safe-a2/docs/wlan/` и `oriole-audio` — наследуемый неофициальный порт; прежние rXXX испытания не являются NI-03.6 PASS. Официальной поддержки NI-03.6 проектом postmarketOS здесь не установлено.

## Лицензия и блокеры

Исходник `dhd_linux.c:325` имеет `MODULE_LICENSE("GPL and additional rights")`; это не лицензия бинарной прошивки. Все три локальных firmware package manifests помечают payload `proprietary`. [Google factory images](https://developers.google.com/android/images) ограничивает использование личными устройствами и распространение/изменение бинарников. Не включать stock blobs в Git или публичный образ без отдельного установленного права; согласие на личную проверку не является правом redistribution.

До экспериментальной сборки нужны: закреплённые source+config+DTB hashes; проверка PCIe/PHY clocks, reset и rail ownership без конфликта USB/GPU; сборка ABI-совместимого одного выбранного драйвера; законно доступные точные firmware/NVRAM/CLM и regulatory.db; runtime rfkill; подтверждение bounded runtime PM/wake. Не включать одновременно bcmdhd и brcmfmac. Не обходить regulatory/подписи. Android HAL не нужен для обычного NM client при рабочем nl80211-драйвере, но vendor platform glue/firmware от этого не исчезают.

См. [WIFI_SUPPORT.md](WIFI_SUPPORT.md): отдельный план допуска. Исполняемые main-файлы, kernel/DTB, GPIO и питание не менялись. Нагрузки production нет; были только ограниченные чтения source/metadata и веб-страниц.
