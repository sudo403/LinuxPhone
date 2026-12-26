# NI-03.8 · Native Thermal Qualification & Shadow Control

Рабочее дерево ~/Apps/LinuxPhone/work/ni038/src, ветка codex/nura-interactive-03.8-thermal. Состав, результаты и код в research/ni038. Базовая система NI-03.7 сохранена побайтно, разовый код гостя вносит VM harness из research/native/run.py. Phosh, GNOME Settings, GNOME System Monitor, UPower, NetworkManager, journald, GSettings/dconf и Diagnostics по запросу остаются в Native. Второго монитора и службы Shadow в корневой системе нет.

## Запуск на этой станции

```sh
cd /home/diezel/Apps/LinuxPhone/outputs/oriole-interactive-03.8-thermal
sha256sum --strict -c SHA256SUMS
./run-vm
```

Только QEMU TCG, проверка версии исходников, manifest, ядра и корневого образа. Любые аргументы отклоняются. Отсутствуют boot.img, vendor_boot, nura-run, телефонный initramfs и транспорт. Запуск не предоставляет физического допуска. Для повторной упаковки после чистого коммита выполнить ./package.sh из research/ni038. Открывать index.html локально, подключение к сети не требуется. Подкаталог tools содержит автономные модули. Для тестов из репозитория см. REGRESSION_REPORT.md.

* [Статус](THERMAL_QUALIFICATION.md), [схема](NATIVE_THERMAL_ARCHITECTURE.md), [топология](THERMAL_TOPOLOGY.md).
* [Shadow](SHADOW_MODE.md), [CPUFreq](CPUFREQ_INTEGRATION.md), [GPU](GPU_DEVFREQ_ANALYSIS.md), [PPD](POWER_PROFILES_INTEGRATION.md).
* [Телеметрия](TELEMETRY_REPORT.md), [история](THERMAL_REPLAY_REPORT.md), [расходы](PERFORMANCE_COMPARISON.md), [регрессии](REGRESSION_REPORT.md).
* [Следующая допустимая проба](THERMAL_FIRST_TRIAL.md) относится только к NI-03.6.1 после отдельного согласования. [Переход](NATIVE_CONTROL_TRANSITION_PLAN.md) остаётся закрытым до аппаратных доказательств.
