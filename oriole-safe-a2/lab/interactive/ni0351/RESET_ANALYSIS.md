# Неожиданный возврат: причина UNKNOWN

Подтверждено исходными событиями: Linux, transfer+SHA, loop/SquashFS/overlay,
systemd, diagnostic и renderer начали работу. Получены G0–G12 без pixel mismatch;
G11 jobs=39, G12 jobs=43. Startup: 55.753s preparation/jobs0;
56.003s active/status10/jobs0; 56.253s active/status10/jobs39.

Последний fast sample: Big34/Mid35/Little34/GPU34°C, АКБ25.1°C.
Heartbeat максимумы: Big45/Mid39/Little39/GPU35°C. Доставленные fault,
invalid, limited и reason равны нулю. Panic/Oops/GPU-fault/thermal shutdown
в доставленном kmsg не подтверждены. 71003/71003 байта означают доставку
объявленного буфера, а не сохранение последнего события перед reset.

| Гипотеза | За | Против / предел | Проверка и результат | Уверенность |
|---|---|---|---|---|
| Асинхронный CPUFreq readback | Все policy error16, ядро откладывает QoS | Нет errno и actual readback | Детерминированный async fixture; новый код проходит | Высокая для дефекта, недостаточная для reset |
| RO namespace / permissions | Существует RO observer /sys | Используется отдельный RW /newroot/sys | Порядок mount/unshare проверен по коду; EROFS injection корректно закрывает допуск | Не установлена физически |
| GPU fault или поздний panic | Графическая активность перед обрывом | В полученном kmsg нет fault; G0–G12 успешны | ASan/UBSan, frame/child-signal regressions проходят; GS101 не воспроизведён | Открыта |
| Температурная защита | WARM/cause8 при быстром росте | Низкие последние температуры, reason0/limited0 | Старые пороги и защитные тесты сохранены | Не наблюдалась до границы данных |
| Плановый timeout / request | Есть штатные 14/40s guards | Последняя активная часть короче соответствующих сроков, причина не доставлена | Виртуальные часы и return-policy tests проходят | Не доказана |
| Завершение worker/supervisor/PID1 | PID1 возвращается при выходе supervisor | Старый журнал не сохраняет wait status | Отслеживаются thermal/startup PID и exit/signal; fail closed | Открыта для старого boot |
| Очередь/USB/backpressure | Первый кадр неполон, N32 добавляет трафик | invalid0, lost0; неполнота не доказывает crash | PTY/partial writes, G33+N32, 60s real worker interaction проходят | Нет воспроизведения reset |
| Ring/shared memory | В NI-03.5 появился ring192 | Один producer/consumer, атомарные индексы, publish после memcpy | Длительный тест и санитайзеры: потерь/выхода за пределы нет | Гипотеза не подтверждена |
| OOM/stack corruption | Добавлены workers и ring80 | Последний RAM ~6.8GiB, нет доставленного OOM | ASan/UBSan, bounded queues; shared memory измерена | Не подтверждена, позднее событие не исключено |
| Boot reason watchdog | Android сообщает watchdog | Та же причина встречалась после штатных возвратов | Сравнены контрольные журналы | Самостоятельно ничего не доказывает |

Ни один офлайн-тест не воспроизвёл физический GS101 reset. Новый компактный
канал даёт последнюю подтверждённую операцию, но аппаратное отключение без
доставки последнего пакета по-прежнему может оставить UNKNOWN. Диагностика
хранится только в RAM; pstore/UFS не добавлялись.
