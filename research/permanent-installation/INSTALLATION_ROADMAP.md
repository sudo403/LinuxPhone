# Дорожная карта

|Этап|Уже есть / сделать|PASS|STOP / проверка / возврат|
|---|---|---|---|
|1. RAM stability|Предыдущие физические данные; исправление telemetry NI03.6 проверяется отдельно|Новый ограниченный сеанс без gate violations|Нельзя переносить допуск старого лога на новый kernel; штатный возврат Android|
|2. Сеть/окружение|USB network и native apk проектируются NI03.6|DNS/HTTPS/CA/cleanup, реальное small install/run/remove в RAM|Не менять host default route; offline остаётся доступен|
|3. Storage source|GS101 UFS/PHY/DT найдены|Полная source/config/dependency карта, owner read-only scope|Не включать UFS в RAM release; отсутствие карты/consent = STOP|
|4. Virtual persistent|Три file-only boots, file/settings/apk/crash checkpoint PASS|Полный root/Desktop/GSettings/image update/recovery proof|Нынешний marker/minimal target недостаточен; вернуть предыдущий FILE image|
|5. Исследование железа|Не выполнялось|Только отдельное owner разрешение, bounded read-only probe и recovery|Неизвестные записи/температура/link errors/неподтверждённая карта = STOP|
|6. Autonomous boot|Концепция boot chain|Cold boot без хоста, fail-closed image selection|Не считать Android B безопасным; вернуться согласованным recovery|
|7. Recovery|Проект и VM checkpoint|Независимая система, backup restore, совместимость firmware|Нет доказанного восстановления — запрет permanent install|
|8. Решение владельца|Готовность рассмотреть replacement|Отдельное информированное решение после отчёта/backup|Никакого автоматического форматирования или записи|

Каждый этап имеет собственные source/binary/image идентификаторы и журнал. Случайный успех QEMU не даёт аппаратного допуска. Проверки charge/thermal/suspend должны завершиться до автономного повседневного использования. Новая PCB клавиатуры/аккумулятора не должна блокировать софт-исследование, но питание требует отдельной аппаратной безопасности.

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.
