# Будущая структура хранения

Рекомендованная схема E: проверяемая read-only база, собственные root-A/root-B файлы/области Nura и отдельные Linux данные. Они не являются Android slot A/B. Загрузочный init выбирает генерацию из надёжно сохранённого manifest, проверяет образ и при ошибке оставляет прежнюю систему доступной.

|Путь|Предлагаемое размещение|Ограничение|
|---|---|---|
|/usr, base /etc|Read-only SquashFS или ext4+verity|Входит в атомарный образ|
|/home|Собственный ext4 data, позднее LUKS2|Не Android /data; резервирование обязательно|
|/var/lib|Persistent app state|Явные миграции/совместимость при откате|
|/etc overrides|Versioned data или выборочные bind mounts|Не переносить слепо старый upper в новую базу|
|/tmp, /run|tmpfs|Ограничение размера, без бесконечных логов|
|/var/log|Bounded persistent journal либо RAM|Ротация/лимит, без личных данных в Git|
|Приложения|Управляемый apk image/layer или отдельный app root|Нативные ARM64/musl, не смесь glibc репозиториев|
|Кеш apk|Ограниченный каталог data|Удаляемый, не основной источник истины|
|Updates|Незавершённый image.part, затем verified candidate|Зарезервированное свободное место|
|Recovery|Независимый минимальный путь|Не требует успешной загрузки текущего root|

## Бюджет ёмкости

Это расчёт проекта, **не измеренная свободная ёмкость телефона**. Минимум16GiB: два root по3GiB=6, данные/приложения6, update scratch2, reserve2. Комфорт32GiB: два root по4=8, data/apps16, scratch4, reserve4. Recovery/boot metadata требуют дополнительного подтверждённого пространства; swapfile не планируется по умолчанию. Маленький64MiB VM диск проверяет семантику, а не вместимость Desktop.

Из8GiB RAM нельзя отдавать все данные в tmpfs. На постоянной системе RAM остаётся приложениям и cache; кеши/журналы bounded. Замеры UFS I/O, износа, батареи, latency пока отсутствуют.

[LUKS2 upstream FAQ](https://gitlab.com/cryptsetup/cryptsetup/-/blob/main/FAQ.md), [dm-verity](https://docs.kernel.org/admin-guide/device-mapper/verity.html).

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.
