# Контракт переходов

min/max — исходные ограничения; current/cached_current — подтверждённое значение,
previous_confirmed_max — состояние перед последним запросом. requested_max и
pending_max не заменяют подтверждение. observed_max — текущий sample,
validation_actual/last_validation_us — последняя проверка. effective_max —
подтверждённый применяемый потолок, external_max — сохранённое внешнее ограничение.
Последний запрос имеет отдельные last_request_us/result. Его история не выдаётся
за результат нового чтения. X352 связывается с C351 строго по policy+mono_us.

## Правила

- Запись scaling_max_freq одна на запрос. Никаких повторов записи в ожидании.
- Повышение: старый подтверждённый потолок означает PENDING. Только точный
  запрошенный OPP до deadline подтверждает собственное повышение.
- Снижение: старый потолок остаётся PENDING; он не считается применённым снижением.
- Наблюдение проводится на следующих thermal iterations, без sleep в frequency
  transition. Deadline1s, sample~250ms. Задержки до500ms проверены. Sparse poll после deadline отвергается даже при
  уже совпавшем target: он не доказывает своевременное завершение. Точное
  совпадение на включённой границе1s допускается.
- При новом более строгом состоянии pending повышение немедленно заменяется
  более низким запросом. Незавершённое снижение не отменяется ради повышения.
- Неожиданный промежуточный/больший потолок не получает кредит собственного запроса.
- Уже видимое более строгое внешнее ограничение сохраняется и ограничивает target.
  Изменение во время pending неоднозначно: защитная отмена, fail closed.
- При timeout/ошибке outstanding запрос best-effort заменяется критическим
  безопасным потолком. cancel_max/errno явно записаны; успешная отмена записи
  не выдаётся за подтверждённый readback. Workload не продолжается.
- После закрытия pending любой поздний неподтверждённый рост снова является отказом.

CONFIRMED/PENDING/EXTERNAL_LIMIT/FAILED разделены. Причины:
MIN_CHANGED, MAX_ABOVE_CONFIRMED, MAX_ABOVE_REQUEST, MAX_BELOW_MINIMUM,
EXTERNAL_LIMIT, PENDING_TRANSITION, READBACK_TIMEOUT, GOVERNOR_CHANGED,
INVALID_VALUE, POLICY_UNAVAILABLE, WRITE_ERROR.

Пока любой кластер pending, metrics admission0. Supervisor допускает только
живой ограниченный pending с прежней свежестью1.5s; error и stale samples
не обходят защиту. Начальный3s guard сохранён. Критическая защита power worker
независима и не ждёт CPUFreq/USB.

Реальные доступные OPP выбираются не выше следующих бюджетов(kHz):

|State|A55|A76|X1|
|---|---:|---:|---:|
|NORMAL|1803000|1999000|1745000|
|WARM|1328000|1491000|1277000|
|THROTTLE|1098000|1197000|851000|
|CRITICAL|738000|799000|500000|

transition35: пороги, скорость роста и8s гистерезис не изменены.
Concurrent writers одного sysfs attribute не имеют атомарного CAS; неоднозначность
закрывает допуск. Независимые kernel thermal QoS не отключаются.
