# USB Device Mode на oriole A2

## Что изменилось и почему

Наиболее полезная аппаратная поправка — встроенный `CONFIG_EXYNOS_MBOX=y`. Старое ядро оставляло `exynos_mailbox` в модуле, при этом загрузка модулей в RAM-пробе заблокирована. Сопоставлены финальный Kconfig и DTB, исходники linux-gs101 0c13bcfaec931291f93dabf37da330ce8deed539, драйверы Google и upstream. Таблицу реальных phandle и шесть вариантов применения DTBO проверяет `lab/display/audit.py`. Сборка не подменяет уровни сигналов, роли, политику Type-C или напряжения.

На другом Pixel 6 отложенный probe ACPM при отсутствующем exynos_mailbox **наблюдали непосредственно**. В списке зависимых устройств были регуляторы дисплея и USB-C. После подключения mailbox появились дисплей и сенсор. Отдельный результат перечисления USB в той пробе не указан. Это сильное основание устранить разрыв, но прежняя причина тишины на нашем аппарате пока неизвестна. [Журнал разработчика Nura, строки 3007–3008](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L3007-L3008). В другой конфигурации [отсутствие PMIC и графики не мешало SSH](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L266-L268).

Предыдущий USB-вариант (`lab/first/init:14–84`) мог остановиться до ConfigFS на mount, release, подписи, блокировке модулей, vendor, плате, статусе дерева, overlay, носителях и swap. После этого оставались создание gadget, ожидание ровно одного UDC около 30 с, bind, remount, повторный контроль накопителей и открытие ttyGS0. Отказы на ранних шагах и отсутствие UDC одинаково выглядели с ноутбука. Для timer27 и timer7 вообще не предусматривался USB gadget.

В ND45-A1 сохранены условия допуска от timer7. Только после их прохождения PID 1 публикует heartbeat, запускает отдельные процессы для дисплея, журнала и USB. Проверки допуска выполняются до любых выходных каналов. При раннем защитном STOP канал USB тоже не запустится. После допуска отказ USB не останавливает отрисовку или таймер.

## Цепи зависимостей

Все номера строк драйверов ниже относятся к указанной ревизии linux-gs101. Состав входов описан в `arch/arm64/boot/dts/exynos/google/gs101.dtsi:2131–2206` и `gs101-pixel-common.dtsi:828–932,1347–1389,1503–1518`. Временные overlay меняют метку платы и фиксируют изоляцию хранилища. USB свойства во всех шести вариантах сохраняются. В этой пробе разрешён только индекс 0.

| Участок | Проверенные связи и точки отказа |
|---|---|
| Канал управления | `mailbox@17610000` с pclk и IRQ → `google,gs101-acpm-ipc` (mboxes и shmem) → `clk-acpm`, MFD_SEC_ACPM, PMIC S2MPG10/11 и GPIO. Драйверы `drivers/mailbox/exynos-mailbox.c:143–197`, `drivers/firmware/samsung/exynos-acpm.c:662,774–790`, `drivers/mfd/sec-acpm.c`. При ошибке mbox_request_channel создание поставщика ACPM обрывается. |
| Энергия USB | L7M, L8M, L9M, L10M у S2MPG10 → отдельное `google,gs101-pd-hsi0-supplies` → управление HSI0 через `drivers/pmdomain/samsung/exynos-pm-domains.c:500–668`. Реальные четыре питания находятся здесь. Локальный драйвер допускает работу домена до получения регуляторов. Поэтому недоступность ACPM лишает управления этими линиями, но сама по себе не доказывает остановку контроллера. |
| Такты и доступ | oscillator и CMU TOP → CMU HSI0@11000000, sysreg и power-domain@2080 PMU@17460000, DTZPC. От этого домена зависят и PHY, и wrapper. Переносить питания прямо на узел домена нельзя без повторной проверки порядка probe. На [r227/228 задержка fw_devlink действительно заблокировала CMU и USB](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L1941-L1947). |
| PHY | `google,gs101-usb31drd-phy@11100000`, PMU syscon, clocks phy/ref/ctrl_aclk/ctrl_pclk/scl_pclk, оба индекса PHY, orientation-switch. Шесть supply PHY и два supply wrapper указывают на placeholder_reg, как у [upstream](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi#L877-L914). Это не показания напряжений. UFS PHY полностью отдельный. |
| DWC3 | `google,gs101-dwusb3@11110000` → `dwc3-exynos.c:55–166,260–266,296`, при наличии и USB_DWC3_GOOGLE решающим является compatible. Имена bus_early, susp_clk, link_aclk, link_pclk соответствуют `Documentation/devicetree/bindings/usb/samsung,exynos-dwc3.yaml:73–90`. Дочерний `snps,dwc3@0` получает ref, SPI 0x1cf level-high, usb2-phy и usb3-phy. В этих узлах нет обязательной внешней линии resets или свойства iommus. Драйвер сам управляет внутренними сбросами. Отсутствие явной привязки IOMMU не даёт гарантии поведения DMA и прошивки. |
| Type-C | USI@10d500c0, HSI2C@10d50000 с двумя тактами, SPI 0x28f, pinctrl → MAX77759 по адресу 0x25 (maxim,max77759-tcpci и maxim,max33359, прерывание GPA8.2 level-low) → TCPM/TCPCI. Проверены `Documentation/devicetree/bindings/usb/maxim,max33359.yaml`, `drivers/usb/typec/tcpm/tcpci_maxim_core.c:504–563`. Endpoint 0x95↔0xab задаёт ориентацию, 0x96↔0xad роль. В `tcpm.c:8934` возможен возврат ошибки из поиска role switch. |
| VBUS и данные | vbus-supply у TCPC ведёт к MAX20339_OTG, питаемому от chgin-otg MAX77759. Его GPIO предоставляют MAX77759 и S2MPG10. В `tcpci_maxim_core.c:205–241` запрос регулятора отложен до смены состояния, а для sink допускается и его отсутствие. Это не исключает зависимости через fw_devlink. Линии USB для подходящего партнёра управляются штатными `tcpci_maxim_core.c:306–319` и `maxim_bc12.c:127–187` (SDP/CDP). Последний публикует power supply с именем usb, которого ждёт `dwc3/core.c:2237–2272` с возможностью позднего notifier. |
| Роль и UDC | Встроены DWC3 dual-role, ROLE_SWITCH, TYPEC, TCPM/TCPCI Maxim. OTG с default peripheral и try-power-role sink. `drivers/usb/dwc3/drd.c:454–489` выбирает device по умолчанию, но при NONE может отпустить удержание runtime PM. У default peripheral нет статуса физического подключения. При холодном старте glue позволяет runtime PM только при привязанном core. [На другой сборке oriole такой порядок проверен десятью стартами](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L1999-L2013). |
| Канал до хоста | CONFIGFS_FS, USB_LIBCOMPOSITE, USB_CONFIGFS_ACM, USB_F_ACM и USB_U_SERIAL встроены. Зарегистрированная функция извлекается до запроса загрузки модуля (`drivers/usb/gadget/functions.c:39–55`). USB_ACM на стороне хоста и gadget ACM в Linux телефона — разные драйверы. На телефоне создаётся только acm.usb0. [Документация ядра ConfigFS](https://docs.kernel.org/usb/gadget_configfs.html), `drivers/usb/gadget/function/f_acm.c:818–825`, `u_serial.c:1466–1542`. |

Для mailbox, ACPM, PHY, wrapper, DWC3 core, MAX TCPCI и BC1.2 в указанных драйверах отдельной загрузки blob через request_firmware не найдено. Остаётся зависимость от запущенной платформенной прошивки ACPM, доступности IP и состояния после ABL. В ABL A2 штатные Android compatible другие. Анализ раздельных буферов описан в `lab/first/ABL_A2.md:15–26`. Только таймерный сдвиг и отсутствие ранней ошибки сами по себе не показывают финальные свойства дерева. Worker читает реальные узлы через sysfs, куда указывает /proc/device-tree.

## Почему сохранена штатная схема Type-C

[Андре Драшик описал включение USB на Pixel 6](https://patchew.org/linux/20240423-usb-dts-gs101-v1-0-3421b0371298%40linaro.org/20240423-usb-dts-gs101-v1-2-3421b0371298%40linaro.org/). В [актуальном общем DTS](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi#L649-L730) регулятор vbus иной, однако сохранены граф connector и два его порта. Для Pixel 6 назначение ориентации затрагивает также внутреннее представление наличия VBUS у USB2, см. `phy-exynos5-usbdrd.c:1585–1604,1930–1982`. Внутренний сигнал BVALID отличается от внешней подачи питания на кабель. Worker не управляет ни тем, ни другим.

Принудительный peripheral-only может исключить регистрацию role switch, к которому обращается TCPM. Простое ограничение скорости до high-speed не устраняет зависимости от ориентации, питания и переключателя линий. [Предложенные 18.12.2026 исправления PIPE3 v4](https://lore-kernel.gnuweeb.org/phone-devel/20261218-gs101-usb-phy-orientation-v4-2-21a630cee35f%40linaro.org/T/) касаются потери SuperSpeed при уже подключённом кабеле и запоздалой ориентации. В имеющемся коде PHY mux выбирается при init (1729–1761), повторного PIPE3 init в callback нет. У автора оставался high-speed, поэтому серия сама по себе не объясняет полное отсутствие перечисления и не перенесена в пробу.

[Google GS101 DWC3](https://android.googlesource.com/kernel/google-modules/soc/gs/+/204078758737776959ecc85c527a00fd2cabb62f/drivers/usb/dwc3/dwc3-exynos.c#1210) проверяет питание HSI0 при соответствующем Kconfig и запрещает runtime PM на этапе инициализации. [PHY Google](https://android.googlesource.com/kernel/google-modules/soc/gs/+/204078758737776959ecc85c527a00fd2cabb62f/drivers/phy/samsung/phy-exynos-usbdrd.c#1643) имеет другую реализацию. Для узла этого ядра применима привязка [основной ветки](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/drivers/usb/dwc3/dwc3-exynos.c). [Android Common](https://android.googlesource.com/kernel/common/+/9dd05ae3a1de/drivers/usb/gadget/configfs.c#322) тоже регистрирует gadget при записи UDC. Источники Google использованы для сравнения, совпадение vendor-драйверов с конкретным A2 не заявляется. Сохранены файлы исследования в `work/display-usb/research/usb` и контрольные суммы в `checks/usb-reference.sha256`.

Изменений Type-C, PD, GPIO, регуляторов USB и PHY нет. Только уже проверенный прямой кабель к тому же ноутбуку. Если sysfs явно показывает host или source, worker не начинает bind и прерывает выдачу. Это наблюдение с опросом, не аппаратная блокировка dual-role контроллера. Подключать периферию, зарядку или переходники во время опыта нельзя.

## Как читать телеметрию

В `usb.c` опрос состояния UDC идёт каждые 250 мс, снимки атрибутов обновляются примерно раз в 2 с. Независимые ступени могут достигаться не по порядку. Код цифры heartbeat соответствует 0 UNKNOWN, 1 WAITING, 2 READY, 3 ERROR. Для примерного `1111221000` на virt уже готовы ConfigFS и ACM, но нет UDC.

| Ступень | Проверка |
|---|---|
| USB01 | Найден platform device с compatible google,gs101-dwusb3 |
| USB02 | Обнаружена ссылка driver у платформенного устройства USB PHY |
| USB03 | Обнаружена ссылка driver у snps,dwc3 |
| USB04 | Ровно один UDC. Несколько запрещают bind |
| USB05 | Смонтирован ConfigFS и создан отдельный gadget |
| USB06 | Установлены строки, конфигурация, ACM и ссылка. Номер ttyGS прочитан из port_num |
| USB07 | UDC успешно записан и его имя прочитано обратно. После этого запрошен remount ConfigFS только для чтения |
| USB08 | Состояние UDC attached, powered, default, addressed или configured. Это наблюдение соединения через UDC |
| USB09 | UDC сообщает configured, см. `drivers/usb/dwc3/ep0.c:677`, `Documentation/ABI/stable/sysfs-class-udc` |
| USB10 | UNKNOWN на телефоне. Односторонний протокол не подтверждает запись на диске ноутбука. Подтверждение даёт разбор журнала хоста |

Привязка через symlink может наблюдаться во время probe, поэтому USB02/03 не подтверждают работоспособность PHY. Оборудование может вернуться к ожиданию. Последняя ошибка USB — положительный errno, она сохраняется при последующем успехе. Поле queued_bytes означает байты, принятые tty, не подтверждение доставки. Если имеется только USB06, первыми проверять журнал probe и наличие UDC. При USB07 без USB08/09 проверить TCPM, ориентацию и перечисление по журналу хоста. При USB09 без сообщений проверить cdc_acm, доступ к порту и конфликт программ.

Передача открывается на ttyGS только на запись, без обработки входящих команд. Пара `ORIOLE HEARTBEAT` и `NURA ND45-A1 PID=1` использует номер опубликованной PID 1 строки. Дополнительно передаются версия, результаты пройденных проверок, состояние дисплея, tty, коды ошибок, выборка platform/I²C, Type-C, DRM, реального DT и параметров загрузки. При CONFIG_DEBUG_FS_ALLOW_NONE файл devices_deferred может быть недоступен. Факт недоступности отмечается отдельно. Ограничения составляют 16 КиБ на снимок, до 2047 байт на атрибут, 4 МиБ на начальный журнал ядра. Нет произвольного обхода содержимого sysfs или полной передачи DT. При ошибке ConfigFS либо отсутствии UDC остаются экран, таймер и данные в RAM. Зависание ядра этим не устраняется.

Номер ttyACM хоста определяется заново `monitor.py` по 1d6b:0104, Oriole Linux lab, RAM status only. Не указывать --image. Журнал содержит конфиденциальные строки загрузки. После остановки монитора в Bash выполнить

```bash
python3 "$C/usb_summary.py" "$R" | tee "$R/usb-summary.txt"
```

Скрипт работает офлайн, требует одну сессию и засчитывает три возрастающих номера и uptime одного boot_id. Повторы не учитываются. Выход 0 означает достижение этого критерия. В `phone-kmsg.txt` сохраняются доступные диапазоны по offset с отметками пропусков. Существующий файл не заменяется. При обрыве неполная посылка исключается, противоречащие перекрытия отбрасываются. Размер observed_extent характеризует лишь известный из журнала объём. Формат текстовый, без криптографической аутентификации, для доверенного кабеля. Снимки остаются в events.jsonl. При отключении ранее принятые данные сохраняются, а неподтверждённые сообщения могут потеряться.

## Результаты стенда

* `usb_pty.py` запускает тот же encoder под ASan/UBSan с настоящим monitor.py на PTY, без USB оборудования. Проверены позднее открытие, отсутствие читателя, сообщения при отказавшем дисплее, обрыв, последующее аварийное завершение монитора, дубли, неполные записи и смешение boot_id. Намеренный обрыв на тестовом потоке 4 МиБ может оставить неполный пакет. Подробности в `checks/usb-pty.txt`.
* `usb_fixture.py` проверяет чтение синтетического sysfs, неизвестное состояние, поздний и неоднозначный UDC, host role и смену состояний. Протокол ConfigFS этим тестом не эмулируется. Результат в `checks/usb-fixture.txt`.
* В отдельной ARM64 virt (checks/loopback/screen-vm.log) с dummy_hcd и USB_ACM, собранными только для гостя, зарегистрировался ttyACM0. Через 6 с подключился гость-читатель. Получены три возрастающих сообщения PID 1, версия Linux из ранних сообщений, идентификатор и снимок. Одновременно изменялись кадры SimpleDRM. Прямой вывод в QEMU проверяет программную цепочку, но не заменяет MAX77759, DWC3, порт ноутбука и дисплей конкретного аппарата.
