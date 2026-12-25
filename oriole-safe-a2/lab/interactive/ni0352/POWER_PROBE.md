# Power Probe и отчёт

Неизменённый rootfs выполняет18s наблюдение после трёх свежих разрешённых
samples. Нет Phoc/Phosh/Firefox/GPU benchmarks. Все проверки устройства,
AVB/baseline и Android-after сохранены. Никакой автоматической цепочки boot.

Терминал различает Power и GPU: topology/CPUFreq/caps/schedutil/stabilization,
наблюдение N/18s, NORMAL→WARM и WARM→NORMAL, подтверждение или точная причина.
Для validation error выводятся policy/request/observed/previous confirmed/reason.
Legacy351 не содержит previous-confirmed cache: там честно NOT RECORDED.

Основной diagnose/HTML/JSON результат Power Probe — PASS/FAIL/INCOMPLETE,
CPUFreq status, источник программного запроса возврата, температуры и Android.
Аппаратный механизм reset отдельно UNKNOWN, не выводится из return_source.

Допуск352 требует: три policy/топология/schedutil, свежие датчики, >=15s доставленной
телеметрии, нулевые errors, ограниченный допустимый pending, подтверждённые final
limits без pending, status0 и штатный return/CPUFreq gate1, проверенный Android,
совпадающие build/revision/device. Пропавший X352 или legacy proof не дают допуска.
Допуски351 не наследуются. Pending не означает PASS, но корректный bounded
переход внутри18s не считается ошибкой сам по себе.
