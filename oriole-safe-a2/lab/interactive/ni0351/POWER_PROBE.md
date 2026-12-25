# Power Probe

`./nura-run boot --power-probe` выполняет один отдельно подтверждаемый RAM boot.
Сохраняются identity, baseline, AVB и Android-after проверки. Те же loop,
SquashFS, overlay и systemd, unprivileged diagnostic service; GPU executable,
Phoc, Phosh и Firefox не запускаются. DRM coldplug не является GPU benchmark.

Supervisor также закрывает допуск при остановке thermal samples: freshness1.5s,
проверка отказа после начальной3s границы. Зависший worker не считается живым
только потому, что процесс ещё существует.

Три последовательных свежих разрешённых sample после CPUFreq admission;
далее status10, наблюдение 18 секунд, новая свежая проверка, status0.
Supervisor отдельно возвращает Android. Его active deadline для power30s,
общая probe deadline40s сохранена. Нет циклических физических загрузок.

Обязательные критерии допуска:

- policy0 CPUs0–3, policy4 CPUs4–5, policy6 CPUs6–7;
- max подтверждён и не превышает запрошенный, minimum неизменен;
- schedutil доступен и фактически выбран; ошибки операций отсутствуют;
- датчики свежие, thermal worker жив, thermal errors/invalid/limited отсутствуют;
- по каждому кластеру доставлено >=15 секунд наблюдения;
- завершение status0, штатная причина возврата1, CPUFreq gate1;
- Android сравнен с baseline; STOP отсутствует; build/revision/device совпадают.

Отсутствие любого свидетельства означает FAIL/INCOMPLETE, не допуск к GPU.
Новый запуск не получает PASS из NI-03.4.2 или NI-03.5.
Таблица policy формируется в power-probe.json, сырые операции — cpufreq-operations.json.
