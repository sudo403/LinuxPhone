# Проверка графа GS101

Проверены файлы из outputs/oriole-interactive-03.6.1 и исходники work/ni03/linux 7.3.10 с локальными изменениями. [База K](https://github.com/Rocho-EL-Locho/linux-gs101/tree/0c13bcfaec931291f93dabf37da330ce8deed539), [предыдущая проверка происхождения](https://github.com/sudo403/LinuxPhone/blob/4590c62d/research/thermal/NURA_THERMAL_AUDIT.md). SHA-256 Image 2fe43f4198b9d8829238d73bb9b5924b5c10258a63e20d1191d39904cc4756d4, kernel.config 985b0c41018f0e8dbce709da67c117d2a78a2aecfd9d8b9d6704adda5157702e, gs101-oriole.dtb 52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8. Виртуальный Image другой. У QEMU нет GS101, даже при одинаковых опциях.

Из research/ni038 выполнить без телефона

```sh
p=$HOME/Apps/LinuxPhone
f=$p/outputs/oriole-interactive-03.6.1
"$p/work/no-ufs/kbuild/scripts/dtc/dtc" -q -q -I dtb -O dts "$f/gs101-oriole.dtb" > "$p/work/ni038/physical.dts"
python3 -B topology.py "$f/kernel.config" --dts "$p/work/ni038/physical.dts"
```

Ожидаемый код 1 и no DT GPU power data. Анализатор рассчитан на этот формат dtc и имена Oriole. Сравнивает встроенные зависимости, IPC mboxes и shmem, описание двух IRQ, phandle и номер каждого из шести датчиков, первый cooling map каждого домена, OPP phandle и коэффициенты CPU. Проверка исходников и дополнительных карт проведена отдельно.

|Домен / ACPM|Политика по коду|Мощность DT, мВт|OPP и актор|Проверка|
|---|---|---:|---|---|
|big / 0|power_allocator|2000|17, cpufreq-cpu6|CPU6–7, коэффициент 650|
|mid / 1|power_allocator|1000|14, cpufreq-cpu4|CPU4–5, 284|
|little / 2|power_allocator|200|11, cpufreq-cpu0|CPU0–3, 70|
|g3d / 3|step_wise|200|12, devfreq-1c500000.gpu|нет opp-microwatt или dynamic-power-coefficient|
|isp / 4, tpu / 5|ожидается step_wise|не оценено|нет cooling maps|наблюдать независимо|
|max170xx_battery|отдельный fuel gauge|—|нет подтверждения cooling|не TMU|

**Конфигурация.** Встроены MAILBOX, EXYNOS_MBOX, EXYNOS_ACPM_PROTOCOL и CLK, GS101_ACPM_TMU, THERMAL_OF, оба governor, CPU_FREQ_THERMAL, DEVFREQ_THERMAL, CPUFREQ_DT, PM_OPP, ENERGY_MODEL, CPU_FREQ_STAT, ARM_PSCI_CPUIDLE, PM, PM_GENERIC_DOMAINS, DRM_PANFROST и PM_DEVFREQ. EXYNOS_PMU включает gs101-mif.o. У CPU заданы PSCI C2, доступность и residency требуют runtime. THERMAL_NETLINK, THERMAL_STATISTICS, SCSI_UFSHCD и PHY_SAMSUNG_UFS выключены. DEBUG_FS_ALLOW_NONE исключает расчёт на доступный debugfs EM. EVENT_TRACING встроен, наличие смонтированного tracefs и разрешений не следует из config.

**Риск IRQ.** drivers/thermal/samsung/gs101-acpm-tmu.c, gs101_tmu_irq, gs101_tmu_ein, gs101_tmu_regler. Канал 9, два SPI 769 и 770 по три зоны. Успех одного запроса уже устанавливает irq. Отдельные ответы программирования не проверяются полностью. В DTS обычный polling-delay CPU и GPU нулевой, passive 50 мс. Успешная регистрация не доказывает пробуждение. Нужны счётчики обеих линий до и после естественного события, время IRQ → update, отсутствие ошибок IPC, подтверждение после suspend. Нулевой прирост в спокойном состоянии малоинформативен.

**Риск power_allocator.** drivers/thermal/gov_power_allocator.c проверяет cdev_is_power_actor и использует экземпляры контрольного passive trip. Нужны get_requested_power, state2power и power2state. В cpufreq_cooling.c em_is_sane проверяет реальный домен, совпадение CPU и числа состояний. Граф состояний может работать без функций мощности. Проверить также согласованность частот, монотонность мощности в мкВт и перевод в мВт, напряжения из таблицы, расчёт и наблюдаемое ограничение. Нужны данные штатных thermal_power_cpu_limit и thermal_power_cpu_get_power_simple либо эквивалентная разрешённая диагностика. Отдельные active maps Big/Mid с фиксированным state 16/13 не гарантируют исполнение при PA. На GPU карта state 11 также не доказывает переключение. В gs101_tmu_ops виден get_temp, hot отличается от critical. Путь аппаратного выключения остаётся неизвестным.

**Снимок.** capture.py ROOT собирает один снимок метаданных из дерева sys и proc, без чтения temp и без записи. В сохранённом дереве ссылки cdev должны быть разрешимы внутри экспорта. topology.py snapshot.json --previous earlier.json проверяет runtime. Пример полного синтетического формата даёт test_qualification.snapshot(). Сравнить источники с общей шкалой времени, не датировать старые файлы моментом последующего импорта. Нужны дополнительные независимые сведения em, power_actor, writers, drivers_ok, thermal_faults, irq_errors и при известном событии expected_irq. Простой снимок их не устанавливает. Пропуск блокирует полный вывод. Пустой список ошибок допустим только при реальном наблюдении. Проверка состава владельцев основана на предоставленной инвентаризации, скрытые записи таким путём не обнаружить. hardware_verified всегда false. Отсутствие GPU EM блокирует полную квалификацию мощности, не исключает испытаний state cooling в отдельном модуле.

[Power allocator](https://docs.kernel.org/driver-api/thermal/power_allocator.html) · [Energy Model](https://docs.kernel.org/power/energy-model.html)
