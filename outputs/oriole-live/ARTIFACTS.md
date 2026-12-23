# oriole-safe-a2 · Live RAM

Коммит `a21f5f74f095c7c9ce60ba33318d5a13f80c8b17`. Каталог `~/Apps/LinuxPhone/outputs/oriole-live`. Проект физически размещён в `~/Apps/LinuxPhone`, прежние пути к проекту, work и outputs оставлены в виде ссылок. Ветка находится в `~/Apps/LinuxPhone/oriole-safe-a2`.

**Для физического испытания допуска пока нет.** Сначала прочитать [план и блокеры](FIRST_BOOT.md), затем [устройство Live, измерения и журналирование](LIVE.md). Сначала минимальная диагностика из соседнего комплекта. Оба vendor_boot взаимно исключают друг друга. Использовать только на личном стенде, не публиковать корень и логи.

| Файл | Байт | SHA-256 |
|---|---:|---|
| [boot.img](boot.img) | 13 844 480 | `475c04860067bd16d459617a11b58ff6e5c497099693d134f8358bc756a0e56c` |
| [vendor_boot.img](vendor_boot.img) | 1 153 024 | `275127c5122556c54b6f7952eed8eed2757ac5421b053d110a4dad1f6c41cbc5` |
| [nura.sqfs](nura.sqfs) | 446 554 112 | `ff80ea8bada002d5fb9f1babba432c1e67437f2a1e694533100ad8ae099ddd3c` |
| [live.cpio.gz](live.cpio.gz) | 1 023 563 | `1601b4c427fbaa7511fa356a5a09ab308da4399ba37bbdabd83da70905ebc82a` |
| [bootconfig](bootconfig) | 68 | `0e130fd6029045ff73e1a5b0bdebefcee377e4b21d250c0eb5ca6251c29af543` |
| [monitor.py](monitor.py) | 11 240 | `c9b72067cc7bbb80dda0e4391e7f687f81d4d7949a365d8dd879c854ab675190` |
| [oriole-safe-a2.bundle](oriole-safe-a2.bundle) | 10 486 751 | `a14a9be44483427de1a971fad49f45ee5485c577243d3bedaf78a2d585e72865` |
| [../oriole-a2-build/ram/vendor_boot.img](../oriole-a2-build/ram/vendor_boot.img) | 845 824 | `7707ca0f8f7b282529094272f29ee5d896e96f3cc3c32e6b1c35eb14d61eec78` |
| [../oriole-a2-build/ram/initramfs.cpio.gz](../oriole-a2-build/ram/initramfs.cpio.gz) | 715 877 | `1c553b3d4e18bfee057c764a57acae94f70680a8c9fb3fc0f306dc60968a6576` |

## Что проверено

Проверка `sha256sum -c SHA256SUMS` охватывает файлы этого каталога, кроме самого списка. Для старого комплекта есть собственный SHA256SUMS. Все 52 исходных файла совпали. Проверки целостности локальные, подписи Google на Linux нет.

* [Сборка исходного ядра](../oriole-a2-build/BUILD_RESULT.md) и [проверка старого комплекта](checks/original.log). Для второго этапа действует новый план без USB-диска.
* [boot v4](checks/boot.log), [vendor_boot v4](checks/header.log), [ramdisk](checks/cpio.log), [SquashFS](checks/unsquashfs.log), [AVB A2](checks/stock-avb.log), [проверка DTBO](checks/dtbo.log).
* [44 теста](checks/tests.log), [передача и аварийное завершение](checks/wire.log), [память QEMU](checks/vm.json), [виртуальный журнал](checks/vm.jsonl), [отказ при повреждении](checks/tamper.log).
* [Снимок со слов владельца](checks/observed.json), [проверка первого этапа](checks/ram-gate.json) и [проверка второго этапа](checks/live-gate.json). Список observations показывает недостающие подтверждения. Совпадение файлов не разрешает запуск.
* [Предыдущий анализ Full OTA](../oriole-slot-b/SLOT_B_PLAN.md). Повторный OTA ради B исключён. Временная загрузка ZIP для проверки находилась на tmpfs в /tmp/oriole-ota.WJuIZjY9, она не входит в комплект и может исчезнуть после перезапуска ноутбука. Заводской архив для восстановления находится в ~/Apps/LinuxPhone/recovery.
