# DSIM0 на oriole. Конфигурация, передача и состояние при входе в Linux

## Вывод

Проверка только бита 26 LINK_STATUS1 некорректна как определение конфигурации. В Samsung CAL режим выбирает CONFIG[18]. На другом физическом oriole с неизменными настройками и работающим дисплеем STATUS1 принимал в том числе нулевое значение. Обратная ошибка тоже возможна. При неудачном выходе из ULPS со значением 06000000 старый тест проходил бы вопреки CMD_LOCK. Наблюдение одного нуля в ND45-A1 оставляет открытым, были ли в этот момент на самом деле сохранены конфигурация, питание PHY и тактирование.

### Карта регистров

Первоисточники — [введение CAL GS101 компанией Samsung][intro], [regs-dsim.h][reg] и [dsim_reg.c][cal] из cal_9845 Google, ревизия b7ce8097a8ec334143f2ec6397c5c72e62557b27. Номера строк относятся к этой ревизии. Это открытый код для GS101, без гарантии совпадения с бинарным драйвером конкретной сборки Android. Полной публичной спецификации DSIM 2.6 в рассмотренных источниках нет.

| Смещение DSIM0 | Что известно | Основание |
|---|---|---|
| 0000 VERSION, 0004 SWRST | Ревизия 02060000 у oriole. Запросы сброса PHY, функционального и общего сброса в битах 16, 8 и 0. Нулевой SWRST возможен и по завершении reset. | [Заголовок, 41–47][reg], [опрос сброса][reset], [r20 off][off] |
| 0008 LINK_STATUS0 | Динамический статус video [24], счётчик строк [12:0]. CAL ждёт очистки бита 24 только для video. Ноль совместим с idle. | [49–51][reg], [ожидание idle][idle] |
| 000c LINK_STATUS1 | CMD_MODE_STATUS [26], CMD_LOCK_STATUS [25], CMD_TRANSF_CNT [24:0]. Статус командного тракта и передачи. Временную диаграмму переходов битов по этому коду восстановить нельзя. | [53–58][reg], [опыты с TE][te] |
| 0010 LINK_STATUS2 | В cal_9845 есть только смещение. 00400421 в одном срезе при передаче, ноль в обоих спокойных примерах. Назначение битов неизвестно, оснований для нового чтения нет. | [60][reg], [дамп 1][dump1], [дамп 2][dump2] |
| 0014 LINK_STATUS3 | Формально PLL_STABLE [0]. Во всех семи срезах ноль, в том числе при PLL_STAT0=1. Для проверки PLL в CAL используется отдельный PHY. | [62–64][reg], [dsim_reg_is_pll_stable][lock] |
| 0018 MIPI_STATUS | FRM_PROCESSING [29], FRM_DONE [28], shadow update [25:24], instant off [21:20], TE [0]. Разовый снимок не заменяет наблюдение события завершения кадра. | [66–73][reg], [дамп 1][dump1] |
| 001c DPHY_STATUS | TX_READY_HSCLK [10], ULPS_CLK [9], STOPSTATE_CLK [8], ULPS данных [7:4], STOPSTATE данных [3:0]. 10f встречается с работающим линком в покое и при сбросе. | [75–81][reg], [опрос ULPS][ulps], [r20 off][off] |
| 0020 CLK_CTRL | Управление CLOCK_SEL [26], NONCONT [25], CLKLANE_ONOFF [24], TX_REQUEST_HSCLK [20], WORDCLK [17], ESCCLK [16], escape lanes [12:8], делитель [7:0]. 06131f04 задаёт word clock, non-continuous, запрос HS, word/escape enable и все escape lanes, делитель 4. Фактическую частоту и доступность внешних gates из этого слова не получить. | [83–93][reg], [выбор и запрос][clock], [инициализация][start] |
| 003c RESOL, 0074 CPRS_CTRL, 0078 SLICE01 | Для DSC 1080×2400 передаваемая ширина 360, RESOL=09600168, две части по 540 пикселей, CPRS_CTRL=0a, SLICE01=021c021c. | [CAL][cal], [построение режима в Nura][seq] |
| 004c CONFIG | Программируемый выбор VIDEO_MODE [18] равен 0 для command, 1 для video. Рабочее 04887cff включает CPRS [19], RGB24 (3e), VC0, EoTp и четыре линии данных плюс clock. Биты 26/23 также установлены в образце для command. При reset 04807d00 тоже имеет VIDEO_MODE=0, но линии и сжатие отключены. | [162–186][config], [режим в CAL][mode], [Nura][seq] |
| 0064 SFR_CTRL | SHADOW_REG_READ_EN [1] и SHADOW_EN [0]. В рабочих снимках 3. CAL меняет доступ к shadow при чтении для отладки. В пассивном опыте сохраняем выбранное представление. Сравнение снимков не доказывает совпадение активного и теневого банка. | [247–249][sfr], [отладочный код][shadow] |
| D-PHY +0040 PLL_STAT0 | Отдельная база 1c2e0100. Бит 0 фиксирует PLL lock. Доступ к изолированной PHY недопустим. | [PHY, 542–544][pll], [проверка lock][lock], [ограничение доступа в Nura][isolate] |

В [Google _dsim_enable()][enable] сначала берут runtime PM, включают PHY и только в DSIM_STATE_HANDOVER решают, можно ли пропустить init по PLL_STAT0. Затем вызывают start. Применять эту последовательность вслепую к уже работающему экрану рискованно. Подтверждение PLL относится к конкретному моменту и не доказывает работу TE, панели или DECON.

## Сравнение семи снимков с другого Pixel 6

Разобраны строки DSIM0 и DCPHY по физическому адресу из [архива исходного проекта][phase]. Это сопоставление уже снятых данных. Дампы не атомарны. В таблице все значения шестнадцатеричные, прочерк означает отсутствие измерения.

| Снимок | LINK_STATUS1 | MIPI | DPHY_STATUS | CLK_CTRL | CONFIG | RESOL | PHY PLL_STAT0 |
|---|---:|---:|---:|---:|---:|---:|---:|
| [regdump-1][dump1] | 06000351 | 20000000 | 7fc00 | 06131f04 | 04887cff | 09600168 | 1 |
| [regdump-2][dump2] | 04000000 | 0 | 10f | 06131f04 | 04887cff | 09600168 | 1 |
| [r19][r19] | 0 | 0 | 10f | 06131f04 | 04887cff | 09600168 | 1 |
| [r20 an][on] | 0 | 0 | 10f | 06131f04 | 04887cff | 09600168 | 1 |
| [r20 aus][off] | 0 | 0 | 10f | 000200ff | 04807d00 | 03000400 | — |
| [до цикла доменов][pre] | 0 | 0 | 10f | 000200ff | 04807d00 | 03000400 | — |
| [после цикла доменов][post] | 0 | 0 | 10f | 000000ff | 04807d00 | 03000400 | — |

* Из 581 слова относительно regdump-2 в r19 и r20 an изменились ровно два в каждом, LINK_STATUS1 и INTSRC. В regdump-1 меняются пять, LINK_STATUS1/2, MIPI_STATUS, DPHY_STATUS и FIFOCTRL. Срез 1 согласуется с активным кадром. Его нельзя автоматически считать аварийным, но принимать линк в середине такой передачи рискованно. В трёх выключенных срезах доступно 69 слов DSIM0, по 16 отличий от regdump-2. Подтверждение сброшенных значений есть и в [модели KUnit][model].
* [r19 и r20][retest] показывают два разных сценария. В r19 статус снят после успешного probe. В r20 — после собственного выключения и включения контроллера. В обоих случаях изображение было подтверждено пользователем. Снимка исправного первичного probe с нулём здесь нет.
* [Выход из ULPS][ulpslog] мог дать ноль и успешный DCS. При неудаче зафиксированы 06000000 и 20f. [Контроль опыта с TE][te] подтверждает связь блокировки со временем TE при повторной настройке. Произвольное ожидание или повтор через 2 мс не устранили сбой. Эти опыты проводились позднее загрузки, отключать TE на их основании на старте нельзя.

## Сравнение загрузок

| Что сравнивали | Референс Nura | ND45-A1 |
|---|---|---|
| Прошивка, плата | [CP3A.261005.002.A1, slider-17.0-15681480][factory]. Указан [stock DTBO 0 Oriole DVT][dvt] в разборе factory. | CP3A.261005.002.A2, тот же номер slider и dtbo_idx=0. Выбор записи в таблице не удостоверяет точную ревизию PCB или совпадение всей прошивки. |
| Панель | [S6E3FC3 с чтением ID и реальными цветами][native] | DT samsung,s6e3fc3 и параметр имени панели. Отдельного ответа панели в A1 не получено. |
| Ядро | [r335 в RAM][r335] ближе всего по ветке, но его тест из журнала не даёт такого же набора регистров. Наиболее наглядны тесты r13–20 и [ранний initramfs с DSI-1 и видимым интерфейсом][initramfs]. | [Linux 7.3.10-r335][base] плюс локальные защитные патчи, статический PID 1, без модулей и UFS. |
| DT, питание | Для r13 добавили DPP, DECON, DSIM. Начиная с r19 — D-PHY, PMU, SYSREG и pinctrl. В поздней ветке появились домены, SysMMU и связи runtime PM. | [gs101.dtsi][soc] и [oriole.dts][board] в той же линии исходников. DSIM0 в pd_dpu, такты CCF у DECON. TE pinctrl, LDO22M и BUCKA описаны. Совпадение распакованных DTB на двух аппаратах не установлено. |
| Инициализация | [Модули и триггер][early]. К моменту probe в r13 TRIG_CON уже 3061, около 60 передач/с, в r14 rootfs появился через 14,7 с, DRM через 15,8 с, панель через 16,0 с. В позднем initramfs важен порядок mailbox, ACPM, PMIC и дисплея. | Встроены EXYNOS_MBOX, DRM_GS101, DRM_PANEL_SAMSUNG_S6E3FC3, DRM_GEM_DMA_HELPER и SimpleDRM. DPP, DECON и DSIM на 280,903 / 281,364 / 281,758 мс. TRIG_CON=3070, счётчик 5. Нет пользовательского хука разблокировки триггера. |
| Параметры | [cma=128M, отказ от глобальных ignore_unused][args]. В поздней Nura возможны hibernation и 90 Гц. | Тоже cma=128M, без ignore_unused. gs101_drm.nur_60hz=1, gs101_drm.hibernation=0, samsung_iommu.durchlass=0. Точную строку более раннего физического запуска r19 по этим записям восстановить нельзя. |

У [начальной проверки из pmaports][old] положительным примером был именно 06000351. Прослеживается тот же критерий от [переноса в linux-gs101][first] до [базы ND45-A1][check]. Позднейшие изменения [ULPS с TE][tecommit], [связи с DECON][pmcommit] и [переключения частоты][ratecommit] касались других фаз. [M8 на oriole][m8] тоже фиксирует 04000000, но использует этот бит как текстовую подсказку и откладывает чтения до bind из-за зависимости от тактов DECON. В [общем драйвере Samsung][generic] есть сходные STOPSTATE и управление линиями, но другая раскладка CONFIG, переносить его маски нельзя. [Патчи Exynos 7870][other] решают передачу framebuffer при полной переинициализации другой платформы. Прямого upstream-подтверждения критерия приёма DSIM 2.6 по биту 26 не обнаружено.

[André Draszik][andre] описывает отключение триггера загрузчиком Pixel 6. При отсутствии кадров экран может остаться на логотипе после записи в fb0. Это согласуется с тем, что у нас DSIM увидел покой раньше первой передачи Linux, а у референса после хука наблюдалась иная фаза. Причинная связь между TRIG_CON и конкретным значением STATUS1 при первом probe остаётся гипотезой. Свидетельств изменения поведения в другой версии ABL нет.

## Границы безопасного опыта

* Для приёма нужен согласованный профиль известной панели с проверками версии, конфигурации, геометрии, состояния линий и тактов. Режим, разрешённый CONFIG, сам по себе не отличает reset. Неизвестная комбинация или занятый тракт — повод сохранить fallback и записать причину. При подтверждённой нехватке поставщика обоснован deferred probe. Отдельный ноль STATUS1 не сообщает, какого поставщика нужно ждать.
* [gs101_pd_init][pd] при false закрепляет runtime PM без получения набора тактов. Успешное выставление active само по себе не измеряет состояние железа. Проверяем доступность зависимостей до чтения. [Наблюдавшиеся зависания][hang] исключают сканирование CMU_DISP, PMU и SysMMU. Чтение RXFIFO меняет его состояние.
* Для оценки допустимости чтения PHY различать [точечное чтение PMU 3eb8][pmuread], [второй опыт][pmuread2] и небезопасные дампы. [tensor_sec_reg_read][pmu] читает напрямую через pmu_raw_readl, SMC используется для защищённой записи. [Бит 0 ISO_BYPASS][isolate] должен быть 1. Для [точечного SYSREG_DISP +8][sysread] подтверждено значение 1, управляющее снятием reset. Изолированную или неизвестную PHY не читать. Положительное состояние Linux PM и сохранённые настройки необходимы до обращения к подсистеме.
* Завершённый кадр в DECON усилит доказательство работы тракта. Только наблюдение смены изображения на самой панели подтверждает конечный результат.

[intro]: https://android.googlesource.com/kernel/google-modules/display/+/661047c0c1c4939aa81fcc822bb21dc5a484f913
[enable]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/exynos_drm_dsim.c#302
[phase]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/tree/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/phase5
[base]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/CHANGELOG.md
[generic]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/drivers/gpu/drm/bridge/samsung-dsim.c#L34-L85
[m8]: https://github.com/m8l8th814n-eng/linux-mainline/blob/ee98ae304d7eda74b290df9cc15f99d02b052f1d/drivers/gpu/drm/gs101/gs101_dsim.c#L252-L328
[andre]: https://patchew.org/linux/20250117-gs101-simplefb-v4-0-a5b90ca2f917@linaro.org/
[other]: https://kernelthread.org/t/20260809-exynos-dsim-fixes-v5-0-6e63dc6c238f%40disroot.org
[isolate]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/superpowers/specs/2026-10-13-pixel6-phase5b-dsim-dphy-design.md#L49
[pmu]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/drivers/soc/samsung/gs101-pmu.c#L332-L384
[soc]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/arch/arm64/boot/dts/exynos/google/gs101.dtsi#L2960-L3006
[board]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/arch/arm64/boot/dts/exynos/google/gs101-oriole.dts#L224-L238
[reg]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/regs-dsim.h#41
[config]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/regs-dsim.h#162
[sfr]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/regs-dsim.h#247
[pll]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/regs-dsim.h#542
[cal]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#1
[reset]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#635
[idle]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#1041
[lock]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#767
[ulps]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#1469
[clock]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#1283
[start]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#2107
[mode]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#1611
[shadow]: https://android.googlesource.com/kernel/google-modules/display/samsung/+/b7ce8097a8ec334143f2ec6397c5c72e62557b27/cal_9845/dsim_reg.c#2515
[te]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L2462-L2468
[retest]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L282-L298
[ulpslog]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L2344-L2349
[factory]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L36-L42
[dvt]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L1014
[native]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L243-L258
[r335]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L3375-L3385
[initramfs]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L3000-L3010
[early]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L223-L245
[hang]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L218-L223
[pmuread]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L2144-L2147
[pmuread2]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L2508
[sysread]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md#L276-L280
[seq]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/drivers/gpu/drm/gs101/gs101_dsim_seq.c#L32-L61
[model]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/drivers/gpu/drm/gs101/gs101_dsim_seq_test.c#L30-L56
[check]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/drivers/gpu/drm/gs101/gs101_hw.c#L423-L430
[pd]: https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/drivers/gpu/drm/gs101/gs101_drm_drv.c#L60-L100
[dump1]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/phase5/2026-10-13-regdump-1.txt
[dump2]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/phase5/2026-10-13-regdump-2.txt
[r19]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/phase5/2026-10-13-dsim-regs-r19.txt
[on]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/phase5/2026-10-13-dsim-regs-r20-an.txt
[off]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/phase5/2026-10-13-dsim-regs-r20-aus.txt
[pre]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/phase5/2026-10-13-vorab-5d2/dsim-regs-vor-pd.txt
[post]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/phase5/2026-10-13-vorab-5d2/dsim-regs-nach-pd.txt
[args]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/patches/pmaports/0326-local-Bauanleitungen-aus-pmaports-oriole-1.0.0-engli.patch
[old]: https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/patches/pmaports/0028-local-linux-postmarketos-gs101-gs101-drm-Bausteine-b.patch
[first]: https://github.com/Rocho-EL-Locho/linux-gs101/commit/ce01b5fa9d7b2716550720ee5359252c3ac45595
[tecommit]: https://github.com/Rocho-EL-Locho/linux-gs101/commit/27ab88b4a587da60735c9d09f67226499f67dcde
[pmcommit]: https://github.com/Rocho-EL-Locho/linux-gs101/commit/c73f349f90f93538e7444e03275c240ff5e01452
[ratecommit]: https://github.com/Rocho-EL-Locho/linux-gs101/commit/4cbb72849509d1b9f0d01bfd1ab013a053c539e3
