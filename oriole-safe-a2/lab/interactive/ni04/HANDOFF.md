# NI-04.2 · Real Desktop Trial

Ветка codex/nura-ni04.2 от bcd94074. Комплект ~/Apps/LinuxPhone/outputs/oriole-interactive-04.2/. Сверка Git использует ~/Apps/LinuxPhone/work/ni042/src. Ревизия в REVISION, суммы в SHA256SUMS. Сохраните оба каталога.

Команда и порядок возврата приведены в PHYSICAL_TEST_PLAN.md и RECOVERY.md. Один сеанс без таймера. THERMAL_ARCHITECTURE.md описывает действующие границы. ACTIVE_POLICY.md перечисляет также слоты прошивки и OPP. PI A2 не активирован.

После запуска журналы находятся в ~/Apps/LinuxPhone/logs/ni042-suite-*/ и связанном ni.*. Проверяйте NI04 cold, NI04 polls, NI04 GPU QoS kHz, NI04 bootstrap QoS released, NI04 policy, NI042 critical и NI042 hot в kmsg. При быстром возврате последние сообщения могут не дойти. В C351/X036 различайте actual_max и actual_frequency. Средние в gpu.samples.json не влияют на защиту.

Исходная NI-04.1 и история физических попыток не изменены. В доступной физической записи NI-03.9.1 видна регистрация шести зон ACPM и четырёх охлаждающих устройств. Последняя попытка NI-03.9.2 не доказывает работу защиты этой версии. Данных о физических запусках NI-04.2 нет.
