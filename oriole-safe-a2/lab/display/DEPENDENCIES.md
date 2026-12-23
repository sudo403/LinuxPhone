# Зависимости дисплея и USB для oriole MP1.0 B1

Срез исходников — [linux-gs101 0c13bcfae](https://github.com/Rocho-EL-Locho/linux-gs101/tree/0c13bcfaec931291f93dabf37da330ce8deed539), Linux 7.3.10 r335, локальные патчи 0001–0007. Все пути без ссылки ниже отсчитываются от этого дерева. Вход для проверки — готовые конфигурация Kbuild, DTB и таблица из шести RAM DTBO. Из Android A2 известны индекс 0 и панель S6E3FC3. Таблица не заменяет заводской DTBO на устройстве.

## Изменение конфигурации

Сравнение разрешённого Kconfig с timer7 даёт ровно четыре замены m → y. Набор модулей, собранных отдельно, не попадает в initramfs. При таком способе загрузки каждый обязательный поставщик должен быть встроен.

| Изменение | Что было недоступно | Что проверять на устройстве |
|---|---|---|
| EXYNOS_MBOX | Нет контроллера для google,gs101-mbox | Привязка mailbox, затем ACM-сообщения о probe ACPM и PMIC |
| DRM_GS101 | Нет нативного управления DPP, DECON и DSIM | Имя fbdev, видимое обновление, ошибки IOMMU |
| DRM_PANEL_SAMSUNG_S6E3FC3 | Не было драйвера конечной панели для bind | Принятие и удержание VCI/VDDI, наличие DSI-коннектора |
| DRM_GEM_DMA_HELPER | Библиотека выделения DMA-буферов оставалась модулем | Выбран Kconfig для встроенного DRM_GS101, отдельно не запрашивается |

Сам факт встраивания не показывает последовательность probe на конкретной плате. Linux может отложить привязку до появления поставщика. Включать debugfs для анализа нельзя из-за DEBUG_FS_ALLOW_NONE. Отсутствие devices_deferred не исключает отложенные устройства. Для наблюдения используются kmsg и sysfs.

## Общая цепочка питания

1. Ранний CMU_TOP, затем CMU_APM. В дереве mailbox@17610000 использует pclk от clock-controller@17400000 и IRQ. [Привязка mailbox](https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/Documentation/devicetree/bindings/mailbox/google%2Cgs101-mbox.yaml) и drivers/mailbox/exynos-mailbox.c, строки 132–184.
2. Узел /firmware/power-management ссылается на этот контроллер и разделяемую с прошивкой память. В drivers/firmware/samsung/exynos-acpm.c на строках 662 и 774–794 неудача запроса канала прерывает probe до регистрации ACPM clock и дочерних PMIC. Поэтому EXYNOS_ACPM_PROTOCOL=y без EXYNOS_MBOX=y в закрытом для модулей RAM-наборе недостаточно. Это установленный дефект состава timer7 и предыдущего USB-комплекта.
3. [Привязка PMIC как дочернего устройства ACPM](https://patchew.org/linux/20250409-s2mpg10-v4-0-d66d5f39b6bf%40linaro.org/20250409-s2mpg10-v4-3-d66d5f39b6bf%40linaro.org/) соответствует Documentation/devicetree/bindings/firmware/google,gs101-acpm-ipc.yaml, строки 24–81. drivers/mfd/sec-acpm.c, строки 576–640, получает handle и IRQ. drivers/mfd/sec-common.c, строки 41–56, перечисляет S2MPG10/11, RTC, GPIO и регуляторы. GPIO_S2MPG11 поддерживает также S2MPG10. Драйверы REGULATOR_S2MPS11 и MFD_SEC_ACPM уже встроены.
4. Дополнительно становятся доступны ACPM DVFS через drivers/clk/samsung/clk-acpm.c, строки 112–148, и температурные каналы через drivers/thermal/samsung/gs101-acpm-tmu.c. [Проверки ACPM clocks на oriole](https://patchew.org/linux/20251010-acpm-clk-v6-0-321ee8826fd4%40linaro.org/20251010-acpm-clk-v6-5-321ee8826fd4%40linaro.org/) подтверждают назначение драйвера. Это отдельный механизм от частот CMU_HSI0/DPU. Общая зависимость дисплея и USB от PMIC не означает, что все их такты непосредственно выдаёт ACPM.

## Дисплей

[Серия André Draszik для simple framebuffer](https://patchew.org/linux/20250117-gs101-simplefb-v4-0-a5b90ca2f917%40linaro.org/) объясняет передачу кадра, подготовленного загрузчиком. В собранной версии gs101-oriole.dts на строках 132–151 задаёт 1080×2400, 4320 байт на строку, a8r8g8b8 и no-map область splash размером 10 368 000 байт. /chosen/framebuffer-0 и DECON используют одну reserved-memory через memory-region. Для DECON перечислены три SysMMU DPU, а в области splash есть iommu-addresses для сохранения исходной трансляции. Диагностический userspace не обращается к физическим адресам DT.

- SimpleDRM → VCI от LDO22M S2MPG10, VDDI от BUCKA S2MPG11. На ошибке EPROBE_DEFER инициализация останавливается до повтора (drivers/gpu/drm/sysfb/simpledrm.c, строки 433–445). Драйвер FB_SIMPLE в профиль не добавлен. Работают DRM_FBDEV_EMULATION, DRM_CLIENT_DEFAULT_FBDEV, FB_DEVICE, VT и fbcon.
- CMU_DPU и домен DPU → DPP/DECON с тактами pclk, busp, busd, aclk_dma, aclk_dpp → DSIM с pinctrl для сигнала TE → панель S6E3FC3. Нативная панель запрашивает те же VCI/VDDI и reset GPIO, принимает исходное состояние при первом включении (drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c, строки 595–633, 915–940).
- Переход владения в drivers/gpu/drm/gs101/gs101_drm_drv.c, строки 434–483. После component_bind_all и до регистрации нового DRM удаляются конфликтующие устройства и simple-framebuffer. При неудаче до захвата SimpleDRM может остаться рабочим. После удаления прежнего дисплея автоматический откат не гарантирован. Обязателен повторный поиск fbdev. Встроенный режим 60 Гц и выключенная гибернация дисплея задаются параметрами из gs101_dsim.c, строки 77–78, и gs101_hiber.c, строки 310–327. Фактические аргументы после ABL неизвестны до сбора /proc/cmdline.

## USB

- Pinctrl и USI@10d500c0 → I²C@10d50000 с HSI2C и HSI2C_PCLK → MAX77759 TCPCI@25 с IRQ от GPA8 и compatible maxim,max33359 → TCPM. Две пары взаимных endpoint отвечают за ориентацию PHY и смену роли DWC3. У разъёма dual и try-power-role=sink. Встроены TYPEC_TCPCI_MAXIM и USB_ROLE_SWITCH.
- VBUS TCPC → MAX20339_OTG → chgin-otg-регулятор и GPIO от MAX77759 плюс два GPIO от S2MPG10. В drivers/usb/typec/tcpm/tcpci_maxim_core.c, строки 205–241, есть особое поведение при отсутствии VBUS-регулятора в sink. Неисправность этой ветви не доказывает отказ device mode. Напряжение VBUS пользователем не задаётся.
- CMU_TOP → CMU_HSI0, домен HSI0 и TZPC → PHY@11100000 и wrapper@11110000. У CMU_HSI0 и CMU_DPU есть runtime PM (drivers/clk/samsung/clk-gs101.c, строки 5140–5158). У PHY перечислены phy, ref, ctrl_aclk, ctrl_pclk и scl_pclk. У wrapper присутствуют bus_early, susp_clk, link_aclk, link_pclk. У дочернего snps,dwc3 есть ref, IRQ и два индекса этого PHY. В физическом DTB отдельные resets и iommus для этих трёх USB-узлов не объявлены.
- **Реальные источники питания USB существуют помимо placeholder_reg**. Реализация порта добавляет /pd-hsi0-supplies с четырьмя регуляторами от S2MPG10, L7M–L10M. См. arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi, строки 1503–1518, и drivers/pmdomain/samsung/exynos-pm-domains.c, строки 500–524, 619–668. При отсутствии mailbox этот поставщик не может получить четыре регулятора. Сам домен намеренно способен работать до появления PMIC. В старых экспериментах ранняя регистрация контроллера при питании, оставленном ABL, оставалась возможной.
- Фактический compatible google,gs101-dwusb3 → dwc3-exynos.c, строка 296. Далее DWC3 → периферийная роль → UDC → ConfigFS → usb_f_acm → u_serial → ttyGS. USB_ACM=m относится к стороне хоста, а USB_F_ACM и USB_U_SERIAL встроены. Смена режима USB и принудительный источник питания не нужны. Подробности приведены в USB_RESEARCH.md.

## Границы аудита

Скрипт lab/display/audit.py выводит разрешённые пути phandle, имена и индексы тактов, IRQ, GPIO, домены, IOMMU и подключения. Для всех шести вариантов он применяет fdtoverlay из дерева сборки к DTB, извлечённому из согласованного комплекта, и проверяет, что нормализованный DTS изменился только одной меткой chosen. Это проверка кода и входных файлов. Содержимое DT после возможных исправлений ABL, работа прошивки ACPM и успешная привязка драйверов доступны только при физической проверке. Статический поиск imports в ключевых объектах ограничен прямыми запросами firmware и NVMEM. Он не проверяет скрытые действия сопроцессоров и не эмулирует их протокол.
