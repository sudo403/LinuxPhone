# Телеметрия NI-03.5.1

C351 — 32 подписанных числовых поля. Порядок задан COLUMNS в stability351.py:
monotonic sample, policy, original min/max, requested/actual max/current;
mask ошибки, operation, open/write errno, write bytes, close/readback errno,
readback, result, schedutil availability/change, thermal level, sched mask,
общая маска, cpuinfo min/max, время операции, detected CPU bitmask,
original/requested/actual governor, frequency/governor result, sequence,
sensor timestamp. Governor: 0 unknown/other, 1 ondemand, 2 schedutil.
Operation1 frequency, 2 governor, 3 policy validation/read.
Result0 equal/untouched, 1 open, 2 write, 3 short, 4 close, 5 read,
6 deadline mismatch, 7 safe lower (rounding/external origin UNKNOWN), 8 validation.

Каждая policy публикуется отдельно через атомарные поля и generation guard;
reader не принимает odd/changing generation. Metadata не путает последнюю
операцию третьего кластера с первыми двумя. Обычная выдача раз в секунду,
плюс изменение thermal state/ошибка; ring flight сохраняет прежнюю bounded модель.

L351 — monotonic, PID, exit code, signal, source, return reason, CPUFreq gate,
handoff, return_source. Source1 waitpid, 2 waitpid error, 3 handoff start.
Return_source0 unknown,1 probe completion,4 CPUFreq denial,5 unexpected worker exit,6 waitpid error.
Last child exit fields and the return request source are independent; return does not erase the exit/signal.
Неизвестный код отмечается unknown, PID не означает, что процесс был жив после
данной записи. Полный state PID1/systemd и GPU остаётся также в startup/G33/kmsg.
Не гарантируется фиксация аппаратной смерти PID1/supervisor после последнего
доставленного sample. Это явная граница наблюдения, не выдуманный watchdog cause.

Приоритет: завершение/CPUFreq → heartbeat → история/frames/kmsg. Частично
передаваемый record заканчивается перед переключением. Ни I/O, ни USB не
добавлены в PID1; возврат не ждёт host ACK. Всё в RAM.

Отчёт различает NOT STARTED, STARTED, PARTIAL, PASS, FAIL, INTERRUPTED, UNKNOWN.
Счётчик jobs — нижняя граница по полученным источникам; их monotonic clocks
сохраняются отдельно. Android verified не заменяет статус теста.

S351 добавляет раз в heartbeat 27 чисел: время, наблюдаемую живость PID1,
PID/state supervisor, thermal, startup, logger, input, power и USB workers;
время thermal sample и последней операции каждой policy; jobs; последний
queued G33 record; число queued blocks четырёх кадров; GPU status.
Проверка `kill(pid,0)` не посылает сигнал; ESRCH=0, другие errno отрицательные
и означают UNKNOWN, а не смерть. Queued не означает delivered/завершённый draw.
Структура публикуется только в RAM; значения процессов не экспортируются в Git.
