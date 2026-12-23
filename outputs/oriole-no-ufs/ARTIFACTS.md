# Первая проба oriole A2 · комплект без UFS

Локальная ветка oriole-safe-a2, коммит `7a46d16740135e88c74f12a062f1c6b4fc76996c`.

**Только после отдельного согласования.** [Инструкция и возврат](FIRST_BOOT.md) · [Проверка ABL](ABL_A2.md) · [Сборка и ограничения](README.md)

## Файлы для передачи только в RAM в указанном порядке

| Файл | Байт | SHA-256 |
|---|---:|---|
| [ram-overlays.img](ram-overlays.img) | 3440 | `e13eb549ecc7fabb45853dbcfeeeee121837cd1919a1cd06110032c031439c46` |
| [vendor_boot.img](vendor_boot.img) | 131072 | `6beee79a743db8b111983265b0a2163ed34f4bdc4d6073c46a60009801be837f` |
| [boot.img](boot.img) | 14839808 | `6f66c6c8ff4b95a347acd8967afe0791d66816014813e765853531f83e52330b` |

## Состав и инструменты на ноутбуке

| Файл | Байт | SHA-256 |
|---|---:|---|
| [Image.lz4](Image.lz4) | 13861099 | `005dcf4290c10db45c5cfd26c48eb48b95f9bc5fbb8494fddf389dac8bfb25bc` |
| [gs101-oriole.dtb](gs101-oriole.dtb) | 119533 | `52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8` |
| [generic.cpio.lz4](generic.cpio.lz4) | 969706 | `30bd2204540ef9b142a04baf3220664fad4ab22dc90f90085d4f97fbc45c0e94` |
| [vendor.cpio.lz4](vendor.cpio.lz4) | 292 | `44b405ce89f049d9db66f67e6178d48dbbb2b48980d129ca87e5de409c5977ec` |
| [bootconfig](bootconfig) | 73 | `23e2e79b9481a319b027195a2759037cb5c767296785b0955a6b2cac05537c95` |
| [kernel.config](kernel.config) | 221254 | `a1a6beac2eee979ba6ded6e3a63e2a70747ff45bfda1a57f738d5632788465f9` |
| [modules.x509](modules.x509) | 1324 | `fd6c1b54ecd30fb194ff27b5481a43985199b96137a3782b6c405fa28bc3d856` |
| [monitor.py](monitor.py) | 11240 | `c9b72067cc7bbb80dda0e4391e7f687f81d4d7949a365d8dd879c854ab675190` |
| [oriole-safe-a2.bundle](oriole-safe-a2.bundle) | 10515017 | `5d31a870dfd9e534db4241a8637b61da46d83230f68baec41fdb5d7fc6ac6ec1` |

## Материалы проверок

* [Сборка](checks/build.log), [проверка UFS и модулей](checks/kernel.log), [тесты](checks/tests.log).
* [Пакет](checks/package.log), [boot](checks/boot.log), [vendor_boot](checks/vendor_boot.log), [проверка DTBO](checks/dt.log).
* [Идентификация заводского ABL](checks/abl.log), [протокол Fastboot](checks/client.log).
* [QEMU](checks/qemu.log), [виртуальная плата](checks/fixture.log), [без vendor](checks/single.log), [чужая плата](checks/foreign.log), [отсутствует оверлей](checks/no-overlay.log).
* [Проверка прежнего Live](checks/live-integrity.log), [первоначальная сборка](checks/previous-integrity.log).

Файл [SHA256SUMS](SHA256SUMS) покрывает все файлы данного каталога, кроме самого списка. Ветка и локальные суммы не придают образам подписи Google.
