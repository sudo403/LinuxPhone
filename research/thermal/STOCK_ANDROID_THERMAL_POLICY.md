# Pixel 6 · что задаёт CP3A.261005.002.A2

**Факт.** В заводской конфигурации температура Big 73 °C уже относится к диапазону управления мощностью. В штатном профиле это на 17 °C ниже цели регулятора и на 30 °C ниже порога отдельного ограничения Big. Из этих чисел нельзя вывести гарантию безопасного времени при 73, 92 или 103 °C. Порог входа, цель, защитное действие, аварийное отключение и абсолютный предел кристалла имеют разный смысл.

## Происхождение и проверка

Локальный архив `recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip`, SHA-256 `3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8`. Вложенный image-oriole…zip прочитан как ZIP. Временные копии вне Git. Коды источников далее применяются ко всем числам в соответствующем разделе.

* **DT** — обе FDT из vendor_boot.img с наложением первой записи dtbo.img через fdtoverlay, затем dtc -I dtb -O dts. В сохранённых android.json указан dtbo_idx 0, модель overlay Oriole DVT. Обе базы GS101 дают одинаковые приведённые шесть наборов trips. Для частот важна разница баз. Номер overlay сам по себе не определяет базу.
* **HAL** — ext4 vendor.img, чтение debugfs без записи. `/vendor/etc/thermal_info_config.json`, SHA-256 `e61199d92a5f9d466bb64a7fd1d4731258f42b056d07236f264ddb7de0150614`. См. Sensors по Name, BindedCdevInfo, CoolingDevices, PowerRails. **PH** — там же powerhint.json, SHA-256 `8584099596b0c5b82f413cff151cddee31a58e3e91959d7395129dc17e972212`, Nodes и Actions.
* **RC** — vendor/etc/init/hw/init.{gs101,oriole}.rc, сервисы android.hardware.thermal-service.pixel и android.hardware.power-service.pixel-libperfmgr. В build.prop включён persist.vendor.enable.thermal.genl. В обычном сценарии исследованы базовые JSON. При `on charger` предусмотрен thermal_info_config_charge.json с отдельным набором датчиков и POWER_FOR_CHARGING_THROTTLING. Это режим загрузки зарядки. Подключение USB в работающем Android само по себе его не доказывает. WHI_A для PROTO1.0 имеет другую VIRTUAL-SKIN (45/49/51/53/58/62 °C), к DVT её не применяем. Для Power HAL есть powerhint_a0/a1 при ro.boot.hw.soc.rev 0/1, powerhint-mainline при vh_sched_available=0. Реальный набор активных свойств и votes в момент нагрузки не записан.
* **Модули** — vendor_dlkm.img, lib/modules/modules.load содержит gs_thermal, gs_acpm, gpu_cooling, gs101_spmic_thermal, usbc_cooling_dev, google_bcl, max77759-charger. В gs_thermal.ko присутствуют путь gs_tmu_v3.c, названия hardlimit, cpu_hw_throttling и связанных работников. Список загрузки и строки подтверждают поставку, исполнение и задержки не измерены.
* [Публичный GS101 dtsi Google](https://android.googlesource.com/kernel/devices/google/gs101/+/a9b5edb4a1af922091683feff8f7804ec6986aea/dts/gs101.dtsi) и [raviole gs_tmu_v2.c](https://android.googlesource.com/kernel/google-modules/raviole-device/+/refs/heads/android-gs-raviole-mainline/drivers/thermal/samsung/gs_tmu_v2.c) поясняют поля. Вторая реализация отличается от v3 из A2. Приоритет у фактически извлечённых конфигураций. Точный исполняемый код закрытой прошивки ACPM и заводская калибровка экземпляра неизвестны.

## Быстрый контур кристалла

DT, /thermal-zones/{BIG,MID,LITTLE,G3D,ISP,TPU}/trips. Порядок слотов сохранён. Каждая пара — температура в °C и гистерезис в °C после деления исходных м°C на 1000. Тип active, кроме **P** passive и **H** hot. Alert без явно показанной связи означает точку оповещения. Название узла не подтверждает физическое действие.

|Домен|0|1|2|3|4|5|6|7|
|---|---|---|---|---|---|---|---|---|
|BIG|cold 20/5|вход 70/2|цель 90/5 P|предв. 55/2|alert 95/5|HW 103/5|pause 108/5|115/3 H|
|MID|cold 20/5|вход 70/2|цель 90/5 P|предв. 55/2|alert 95/5|hw_throttling 98/5|pause 108/5|115/3 H|
|LITTLE|cold 20/5|вход 70/2|цель 95/5 P|предв. 55/2|alert 100/5|alert 103/5|alert 110/5|115/3 H|
|G3D|cold 20/5|вход 70/2|цель 90/5 P|alert 95/5|hardlimit 98/5|alert 104/4|alert 108/3|115/3 H|
|ISP|alert 20/5|alert 70/2|alert 95/5|alert 98/5|alert 103/5|alert 108/5|alert 110/5|115/5 H|
|TPU|cold 20/5|вход 70/2|цель 90/5 P|alert 95/5|hardlimit 98/5|alert 104/4|pause 108/5|115/3 H|

DT, узлы tmuctrl_0…5 (tmu_name). В показанных CPU/GPU/TPU зонах стандартные polling-delay и polling-delay-passive равны нулю. У vendor PI свои polling_delay_on 50 мс, off 0, вход по событиям. Это период планирования работы при активном PI. Из него не следует частота АЦП.

|Домен|sustainable_power, мВт|k_po / k_pu / k_i, параметры PI|i_max / integral_cutoff|hardlimit включение / снятие, °C|pause / resume, °C|
|---|---:|---|---|---|---|
|BIG|2000|60 / 60 / 50|2 / 10|103 / 98|108 / 103, CPU6–7|
|MID|1000|60 / 60 / 20|5 / 20|98 / 93|108 / 103, CPU4–5|
|LITTLE|200|20 / 20 / 20|5 / 20|не задан|не задан|
|G3D|200|60 / 60 / 20|5 / 20|98 / 93|не задан|
|TPU|200|60 / 60 / 20|5 / 20|98 / 93|108 / 103|
|ISP|—|—|—|—|—|

В открытом драйвере reset_pi_trips, gs_pi_thermal и pi_calculate выбирают последнюю active перед первой passive и контрольную passive, считают ошибку в °C, P и ограниченный I, преобразуют бюджет в state. Для P коэффициенты трактуются в мВт/°C, I зависит от дискретизации, cutoff — ошибка в °C. Числа I приведены как параметры драйвера. Ни sustainable_power, ни сумма по зонам не задают измеренный расход платы. Вход в PI может дать ещё достаточно мощности для верхнего OPP. Момент первой реальной потери частоты зависит от demand, модели мощности, интегратора и других голосов. Гистерезис trip определяет обратное событие. Отдельный код сравнения PI может снять ограничение раньше.

В BIG DT дополнительно есть cpu_hw_throttling_enable, trigger 103 и clear 98 °C, ppm_level 0x66, mpmm_level 0x10. В публичном dtsi описана модуляция dispatch. В gs_tmu_v2 чтение температуры может ставить в очередь отдельные работы аппаратного троттлинга, паузы и hardlimit. Даже при аппаратном исполнителе запуск может требовать исправной программной цепочки. Для MID имя trip не доказывает включение того же CPU HW механизма. THERMAL_NO_LIMIT у hardlimit_cooling_state требует разрешения в допустимый state конкретного cdev. Нельзя читать 0xffffffff как частоту. 115 °C имеет тип hot. Факт автономного отключения при этом значении из DT не следует.

## Поверхность и потребление

HAL, температуры ниже в °C, Multiplier 0,001 на сырых м°C. В формулах q = qi_therm, g = gnss_tcxo_therm, u = usb_pwr_therm2, d = disp_therm, b = battery, r = quiet_therm. См. [реализацию формул, cache и событий Pixel](https://android.googlesource.com/platform/hardware/google/pixel/+/refs/heads/master/thermal/thermal-helper.cpp) и [разбор конфигурации](https://android.googlesource.com/platform/hardware/google/pixel/+/refs/heads/main/thermal/utils/thermal_info.cpp).

|HAL Sensors|Расчёт в °C|
|---|---|
|QI-GNSS|0,25q + 0,75g − 4,5|
|QI-QUIET|0,25q + 0,75r|
|QI-BATT|0,22q + 0,78b − 0,5|
|USB2-DISP|0,16u + 0,84d + 1,5|
|QUIET-BATT|2,15r − 1,15b − 2|
|VIRTUAL-SKIN|max(QI-GNSS, QI-QUIET, USB2-DISP, QUIET-BATT)|
|VIRTUAL-SKIN-CHARGE|max(QI-GNSS, QI-BATT, USB2-DISP, QUIET-BATT)|

Отрицательная поправка QUIET-BATT позволяет оценке выйти за диапазон входов. Одно значение батареи не определяет поверхность. Другие входы HAL включают rf1_therm, rf2_therm и neutral_therm. В DT DVT soc_therm и neutral_therm ссылаются на одинаковый канал 0. Название soc_therm не превращает его в TMU Big. Для многих периферийных каналов (включая USB2) DT содержит passive 125 °C с гистерезисом 1 °C в user_space. Это конфигурационные точки, HAL располагает доступом к изменяемым trips. Считать их допустимым нагревом разъёма нельзя.

В порядке [Android Thermal HAL](https://source.android.com/docs/core/power/thermal-mitigation) после NONE идут LIGHT, MODERATE, SEVERE, CRITICAL, EMERGENCY, SHUTDOWN. HAL, HotThreshold и HotHysteresis. Прочерк означает NAN. В базовом файле BIG, MID, LITTLE, G3D, TPU имеют NAN во всех столбцах. Их локальная регуляция описана выше. ISP отсутствует в этом списке HAL.

|Канал или функция|Шесть ступеней °C|Гистерезис °C|опрос / passive, мс|
|---|---|---|---|
|quiet_therm, триггер|32,9 / — / — / — / — / —|0,9 на LIGHT|60000 / 7000|
|usb_pwr_therm2, триггер|35 / — / — / — / — / —|0,9 на LIGHT|60000 / 7000|
|VIRTUAL-SKIN, внешний статус|39 / 43 / 45 / 46,5 / 52 / 55|1,9 кроме 1,4 на CRITICAL|300000 / 7000|
|SKIN-HINT, Power HAL|37 / 43 / 45 / 46,5 / 52 / 55|как SKIN|300000 / 7000|
|SKIN-CPU, внутренний PID|37 / 39 / 41 / 46,5 / 52 / 140|как SKIN|300000 / 7000|
|SKIN-CPU-GPU, внутренний PID|37 / 43 / 45 / 46,5 / 52 / 140|как SKIN|300000 / 7000|
|SKIN-CHARGE, ограничение заряда|39 / 41 / 43 / 45 / 47 / 55|1,9|300000 / 7000|
|cellular-emergency|— / — / — / — / 54 / —|1,9|300000 / 7000|
|battery, статус выключения|— / — / — / — / — / 60|не задан|не задан|

Значение 140 скрытых каналов не служит рабочим пределом. TriggerSensor quiet_therm и события ядра дополняют таймеры, поэтому 300 с не следует трактовать как гарантированное время реакции. В PH действие THERMAL_VIRTUAL-SKIN-HINT_LIGHT указывает запись 60000 в trip_point_1_temp и 80000 в trip_point_2_temp BIG/MID/LITTLE/G3D, то есть 60/80 °C вместо 70 и 90/95. ResetOnInit=false. Проверить получение hint и фактические значения можно только с runtime-трассой. Другие действия сокращают dex2oat и меняют планирование. Например, LAUNCH на 5000 мс запрашивает 9999999 кГц как снятие собственного потолка Big, CAMERA_THERMAL_CPU_THROTTLE на 1000 мс задаёт 984000 кГц. Это запросы в пределах OPP, независимые ограничения сохраняются. [Разбор частот](CPU_PERFORMANCE_ANALYSIS.md).

HAL, PIDInfo, BindedCdevInfo и PowerRails. Для SKIN-CPU / SKIN-CPU-GPU цель SEVERE 41 / 45 °C, S_Power 800 / 800 мВт, Min…MaxAllocPower 800…10000 / 0…3900 мВт, K_Po=K_Pu 400 / 300, K_I 5, K_D 0, I_Max 300 / 700, I_Cutoff 2. Проверять активность PID только по явным LimitInfo нельзя. Все CPU/GPU веса 1, MaxThrottleStep и MaxReleaseStep по 1 state. Измерительные линии CPUCL0/1/2 и G3D настроены на одно значение за 7000 мс. Для PARTIAL_SYSTEM_POWER (модем, три CPU, INT, MIF и GPU) 5 отсчётов с шагом 14000 мс. Дисплей не входит в эту сумму.

* CPU0/1/2 здесь означают thermal-cpufreq-0/1/2. Для SKIN-CPU LimitInfo от CRITICAL к EMERGENCY даёт 8→10, 11→13, 14→16. Для совместного канала 8→10, 8→10, 14→16 и GPU 10→11. До CRITICAL явные значения нулевые. CdevCeiling ограничивает глубину PID. Записи идут в user_vote, фактическое соответствие state и частоты требует таблиц драйвера.
* VIRTUAL-SKIN голосует за tpu_cooling от NONE до SHUTDOWN состояниями 0/2/3/4/5/5/5. HAL и локальная PI могут действовать одновременно.

## Батарея, разъём и отключение

* **DT DVT google,battery**. chg-temp-limits в десятых °C задаёт границы 0/10/20/42/46/48/55 °C. Для шести последовательных диапазонов строки chg-cc-limits, в процентах номинальной ёмкости за час, равны 30/10/0, 50/30/30, 100/70/50, 80/50/50, 50/50/0, 30/0/0. Колонки chg-cv-limits 4,20/4,30/4,45 В. Профиль 4520 мА·ч. Применяются дополнительные ограничения, в том числе по возрасту. На Linux max77759_msc.c явно прекращает ток при T<0 и T≥55 °C. Таблица A2 сама не доказывает, какое решение принято в конкретном такте Android.
* **DT google,charger**. thermal-mitigation 4600/3680/2300/1000 мА, wlc-thermal-mitigation 1100/500/250/100 мА, wlc-fcc-thermal-mitigation 4600/3400/2300/1150/1000 мА из мкА. HAL SKIN-CHARGE от NONE даёт fcc 0/2/3/3/4/4/4, dc_icl 0/1/2/3/4/4/4, wlc_fcc 0/2/2/4/5/5/5. PowerThreshold 500 мВт до SEVERE включительно, далее 0, RELEASE_TO_FLOOR. Перевод номера в реальный ток без состояния питания и других голосов неоднозначен.
* **DT Battery Defender**. bd-temp-enable, bd-trigger-temp 35 °C, voltage 4,27 В, time 21600 с, drainto 80%, recharge 79%, resume-temp 29 °C, resume-time 14400 с, resume-abs-temp 28 °C, resume-soc 50%. Это долговременный контур при соответствующих условиях заряда. [Код Google для raviole](https://android.googlesource.com/kernel/google-modules/bms/+/refs/heads/android-gs-raviole-5.10-android13-qpr2/google_charger.c) показывает накопление времени и средней температуры. Версия драйвера и фактическое состояние A2 не сверены на телефоне.
* **HAL USB**. COUNT_THRESHOLD для защиты требует три выполненных условия, u≥35 °C, u−usb_pwr_therm≥2 °C, u−qi_therm≥10 °C. При результате 3 включается CRITICAL и state 1 usbc-port. Для UI EMERGENCY разности 3 и 12 °C при той же абсолютной границе. Периоды 60000/7000 мс. Это защита порта. Прямого показания температуры перехода MAX77759 или документированного порога отключения его кристалла для данного экземпляра не найдено. Каналы PMIC, BCL, АКБ и USB невзаимозаменяемы.
* **DT quiet_therm**. passive 56, backup-shutdown-sw critical 57, backup-shutdown-hw hot 59 °C, гистерезис 1 °C. Отдельно публичный [ThermalManagerService.shutdownIfNeeded](https://android.googlesource.com/platform/frameworks/base/+/main/services/core/java/com/android/server/power/ThermalManagerService.java) обрабатывает SHUTDOWN поддерживаемых типов, включая SKIN и BATTERY. Чтобы он сработал, статус должен быть реально опубликован и доставлен. В частности, у battery в базовом JSON нет явного Monitor. Не подтверждены автономность hardware backup, конечный порог отключения питания и действия при неработающем AP.

## Как повторить проверку завода

[verify_stock.py](verify_stock.py) проверяет SHA-256 локального ZIP и двух основных JSON, читает ext4 через debugfs без монтирования, извлекает обе базы из заголовка vendor_boot v4 и overlay 0 из заголовка DTBO, сверяет Oriole DVT и выводит поля. Нужны около 4,5 ГБ временного места, debugfs, dtc и fdtoverlay. Аргументы --dtc и --overlay принимают абсолютные пути. Вывод raw для trips сохраняет исходные единицы. Значения м°C применимы к шести TMU и термисторам, но не должны автоматически приписываться виртуальным BCL-событиям.

```sh
python3 verify_stock.py "$HOME/Apps/LinuxPhone/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip"
```

Отдельный узел DT google,mitigation связывает PMIC и питание, содержит условия UVLO, BATOILO и параметры ограничения CPU, GPU и TPU. Он объясняет, почему по изменению частоты невозможно идентифицировать температурный троттлинг. Значения его искусственных зон, например pmic_overheat, не использованы как измерения температуры зарядного контроллера. В Nura нет аналогичной трассы электрических событий. Подтверждать паритет с этим уровнем защиты рано.
