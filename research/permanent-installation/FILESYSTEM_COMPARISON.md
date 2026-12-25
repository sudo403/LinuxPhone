# Выбор файловой системы

|Вариант|Плюсы|Ограничения для GS101/8GiB|Решение|
|---|---|---|---|
|ext4|Простой tooling, journal, зрелая recovery|fsync/flush и fsck всё равно нужны, journal не гарантирует произвольные пользовательские данные|Первый кандидат для Linux data и VM|
|F2FS|Flash-oriented дизайн, полезные mobile features|Нужны kernel/tool versions, power-loss/GC/latency испытания именно UFS|Исследовать после базового ext4|
|Btrfs|Snapshots/checksums, send/receive, удобный rollback дерева|Больше сложность low-space recovery, metadata RAM и write amplification требуют измерений|Не первый physical milestone|
|SquashFS + persistent OverlayFS|Компактная immutable base, изменяемый upper|Upper связан с base; copy-up/whiteouts и upgrade schema усложняют rollback|Хорошо для прототипа, не общий upper на все поколения|
|Immutable image + data|Разделение ОС/данных, атомарные версии|Нужны собственный updater и совместимость app state|Конечная рекомендация|
|dm-verity|Проверка неизменяемых blocks|Не шифрует данные; доверенный root hash и bootchain обязательны|Дополнение к immutable root, не файловая система|
|LUKS2/dm-crypt|Штатное шифрование собственных Linux данных|Unlock UX, recovery header backup, RAM/time budget на этом устройстве|Отдельный утверждённый этап, без Android key reuse|

`fsync(file)` и устойчивое обновление каталога нужны для config/manifest; `sync()` перед опытным crash не доказывает корректность любого момента потери питания. ext4 `data=ordered` журналирует metadata, а не все пользовательские данные. OverlayFS имеет собственные нюансы copy-up/fsync. Read-only ext4 может replay журнал; «ro» не равно отсутствие записи.

Предлагается сначала ext4 для data и отдельная read-only база; затем сравнить F2FS/Btrfs на синтетических file images с одинаковыми file/fsync workload, ограничениями памяти, crash points и восстановлением. В NI-03.6 такой сравнительный benchmark не выполнялся.

Источники: [ext4 journal](https://docs.kernel.org/filesystems/ext4/journal.html), [OverlayFS](https://docs.kernel.org/filesystems/overlayfs.html), [F2FS](https://docs.kernel.org/filesystems/f2fs.html), [Btrfs](https://btrfs.readthedocs.io/en/latest/), [dm-verity](https://docs.kernel.org/admin-guide/device-mapper/verity.html).

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.
