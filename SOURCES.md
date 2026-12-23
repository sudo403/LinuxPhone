# Источники и зафиксированные версии

Проверено 23.12.2026 UTC. Локальный корень ~/Projects/pixel6-linux/. Время Git в таблице содержит исходный часовой пояс. Номера строк в остальных документах относятся к этим срезам. Ветки и содержимое сайтов могут меняться.

## Google и Android

- [Каталог заводских образов и предупреждения об ARB](https://developers.google.com/android/images#oriole) и [Full OTA](https://developers.google.com/android/ota#oriole). Две строки каталога зафиксированы в evidence/google-rows.txt. Согласие владельца на загрузку получено. Заводские файлы не распространять.
- [A2 от Google](https://dl.google.com/dl/android/aosp/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip) CP3A.261005.002.A2, 16701390. SHA-256 `3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8`. Совпал дважды. Внутренний ZIP `3b8049c1a0376f3b93ee8cd7293e994adadd579d01bfeeb6165a9f084fea297c`.
- [A1 от Google](https://dl.google.com/dl/android/aosp/oriole-cp3a.261005.002.a1-factory-1257b58e.zip) CP3A.261005.002.A1, 16269273. SHA-256 `1257b58e11a666ecb8fe02330bf196a78d57f2bc85c1427b2aa98d68be50c258` совпал при потоковом чтении. Внутренний ZIP `a2cf89f51d0bc7e0973dbd36cecdfb9b9d9f0a9c039f7024c2be1c5cff9c6617` совпал с manifest/factory.json.
- У обоих архивов SHA-256 пакета bootloader `d2394ebac2dc4bb53f949403087a4c29aa2065973e9de44336864d665b769895`, radio `cc00eeac18982444cc2974e621ab46cd11abe4ebd3496f44c610b9c2104ab4fb`. Это локальные вычисления, Google публикует эталон для внешнего ZIP. Для чтения заголовков A1 дополнительно загружены только соответствующие диапазоны, проверены длина и CRC относительно центрального каталога проверенного ZIP.
- [Блокировка и сброс](https://source.android.com/docs/core/architecture/bootloader/locking_unlocking), [A/B](https://source.android.com/docs/core/ota/ab), [Virtual A/B и COW](https://source.android.com/docs/core/ota/virtual_ab), [динамические разделы](https://source.android.com/docs/core/ota/dynamic_partitions/implement), [fastbootd](https://source.android.com/docs/core/architecture/bootloader/fastbootd).
- [AVB](https://source.android.com/docs/security/features/verifiedboot/avb), [avb_vbmeta_image.h](https://android.googlesource.com/platform/external/avb/+/refs/heads/main/libavb/avb_vbmeta_image.h) строки 53–61, 174–177 и [fastboot.cpp](https://android.googlesource.com/platform/system/core/+/refs/heads/main/fastboot/fastboot.cpp) строки 1557–1567, 1598–1604, 1775–1836 и 2634–2652. Проанализирован AOSP main, точное равенство исходника исполняемому Arch fastboot 37.0.0 не доказано.

## Первичные материалы порта

- [Установка](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/install.md), [сборка](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/building.md), [журнал](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/logbuch.md), [нерешённые проверки](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/offene-tests.md) и [инцидент с devinfo](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/ff523c1437d8649a3a1feb090233b46a1d229d9b/docs/2026-12-21-slot-merker-rettung.md). Это данные автора, часть сырых журналов удалена самим проектом.
- [Releases](https://api.github.com/repos/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/releases), [открытые вопросы](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/issues), [Hotspot 42](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/issues/42), [USB 5](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/issues/5), [зарядка 4](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/issues/4), [экстренные вызовы 11](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/issues/11).
- [Дерево пакетов](https://api.github.com/repos/Rocho-EL-Locho/oriole-packages/git/trees/6bb8b1e233a9be792d033b6f8022faef748da368) и [публичный индекс](https://rocho-el-locho.github.io/oriole-packages/aarch64/APKINDEX.tar.gz). SHA-256 APKINDEX.tar.gz `43bfde67359015f8f63f1cf0c61bb54d48cae1ae55b9ba5d631b885502ac6801`. SHA-256 файла [открытого ключа](https://rocho-el-locho.github.io/oriole-packages/oriole-packages-8055f15a.rsa.pub) `96f7427de11a42afb0178761b4493ca911e256f52464e5f1fb4611175d02dd50`. Проверена подпись .SIGN.RSA через OpenSSL SHA-1 над оставшимся сжатым потоком индекса. Ключ не установлен.
- [Вспомогательные ELF v1.0.0](https://github.com/Rocho-EL-Locho/oriole-android-parts/releases/download/v1.0.0/oriole-android-parts-prebuilt-1.0.0.tar.gz), сохранены под distfiles/prebuilt.tar.gz. SHA-256 `64fa1d23e32de6428937239640e2e6191e05c211d9a04be61aa3c22a23acc404`. Номер архива утилит 1.0.0 намеренно отличается от версии сборщика 1.3.0. Контроль отдельных файлов по oriole-android-parts/manifest/prebuilt.json.
- [Альтернативный проект TheNoswad](https://github.com/TheNoswad/pixel6-mainline-nura), GitHub pushed_at 16.10.2026. Не тестировался. Для сравнения доступен базовый рецепт в локальном pmaports/device/testing/device-google-oriole.

## Срезы Git

|Каталог и ссылка на commit|Тег или сокращённый идентификатор|Commit|Дата|Пути|
|---|---|---|---|---:|
|[bcmdhd-gs101](https://github.com/Rocho-EL-Locho/bcmdhd-gs101/commit/fecace473f446620fde4786d2c2341e4d42e68f0)|v1.2|`fecace473f446620fde4786d2c2341e4d42e68f0`|2026-12-22T02:59:43+01:00|263|
|[cpif-gs101](https://github.com/Rocho-EL-Locho/cpif-gs101/commit/77ad5bc2e668fedf652e307efbb2243c5fc136e3)|v1.1|`77ad5bc2e668fedf652e307efbb2243c5fc136e3`|2026-12-20T18:03:42+01:00|63|
|[libcamera-gs101](https://github.com/Rocho-EL-Locho/libcamera-gs101/commit/ab711b0e391b2da9ef38ec9b1c6540f6baa51c79)|v0.8.0-r54|`ab711b0e391b2da9ef38ec9b1c6540f6baa51c79`|2026-12-19T11:58:27+01:00|1544|
|[linux-gs101](https://github.com/Rocho-EL-Locho/linux-gs101/commit/0c13bcfaec931291f93dabf37da330ce8deed539)|0c13bcfae|`0c13bcfaec931291f93dabf37da330ce8deed539`|2026-12-22T14:28:37+01:00|96326|
|[oriole-android-parts](https://github.com/Rocho-EL-Locho/oriole-android-parts/commit/7c49729c17dac70f00fdfa52b0e3499d0a30d4c8)|v1.3.0|`7c49729c17dac70f00fdfa52b0e3499d0a30d4c8`|2026-12-22T02:18:50+01:00|47|
|[oriole-audio](https://github.com/Rocho-EL-Locho/oriole-audio/commit/8c9440e7e467e3f02f030ffda1604b4ce81b02f1)|v1.0.1|`8c9440e7e467e3f02f030ffda1604b4ce81b02f1`|2026-12-22T11:56:02+01:00|18|
|[oriole-camera](https://github.com/Rocho-EL-Locho/oriole-camera/commit/4487855626c8d8a0f8742c0b3e6eae9e9922be99)|v1.1.0|`4487855626c8d8a0f8742c0b3e6eae9e9922be99`|2026-12-22T02:18:13+01:00|22|
|[oriole-fde](https://github.com/Rocho-EL-Locho/oriole-fde/commit/f54a20e3d06eb6f0f20cc94ac7853df12c4f0d4e)|v0.1.3|`f54a20e3d06eb6f0f20cc94ac7853df12c4f0d4e`|2026-12-19T22:25:14+01:00|17|
|[oriole-fingerprint](https://github.com/Rocho-EL-Locho/oriole-fingerprint/commit/a9f024ee5be8c195e6f7f49d712d5eb2ef585302)|v1.0.0|`a9f024ee5be8c195e6f7f49d712d5eb2ef585302`|2026-12-18T03:22:53+01:00|24|
|[oriole-gnss](https://github.com/Rocho-EL-Locho/oriole-gnss/commit/70900db756eabecc87140248dc88e4a3b0a5ce7a)|v1.0.0|`70900db756eabecc87140248dc88e4a3b0a5ce7a`|2026-12-18T02:45:42+01:00|22|
|[oriole-modem](https://github.com/Rocho-EL-Locho/oriole-modem/commit/0b71893c2b28856db697f350f0d46c9434c64a43)|v1.2.0|`0b71893c2b28856db697f350f0d46c9434c64a43`|2026-12-22T15:53:02+01:00|49|
|[oriole-phosh](https://github.com/Rocho-EL-Locho/oriole-phosh/commit/faccbb5002efeb43e0e77710493a80560178757d)|v1.0.0|`faccbb5002efeb43e0e77710493a80560178757d`|2026-12-18T02:57:40+01:00|6|
|[oriole-plasma](https://github.com/Rocho-EL-Locho/oriole-plasma/commit/d503f28f8247bd0488632de91a85c2951cb827d5)|v1.3.0|`d503f28f8247bd0488632de91a85c2951cb827d5`|2026-12-22T23:12:22+01:00|15|
|[oriole-sensors](https://github.com/Rocho-EL-Locho/oriole-sensors/commit/da974e3a5bd4647020b79ffde97c7725829f92d7)|da974e3|`da974e3a5bd4647020b79ffde97c7725829f92d7`|2026-12-18T00:06:02+01:00|16|
|[oriole-system](https://github.com/Rocho-EL-Locho/oriole-system/commit/fc4b3c73f53936a614325743343b4ebcb16c518b)|v1.9.0|`fc4b3c73f53936a614325743343b4ebcb16c518b`|2026-12-22T15:00:55+01:00|51|
|[plasma-mobile-back-gesture](https://github.com/Rocho-EL-Locho/plasma-mobile-back-gesture/commit/a2e2e7c9c050f0ffb09497ef1c5a68690e0a7d07)|v1.0.0|`a2e2e7c9c050f0ffb09497ef1c5a68690e0a7d07`|2026-12-18T03:04:33+01:00|17|
|[pmaports](https://gitlab.nura.eco/nura/pmaports/-/commit/f4fe4e6ddd764538766b83458b2c5ceffff698c1)|f4fe4e6|`f4fe4e6ddd764538766b83458b2c5ceffff698c1`|2026-12-23T01:23:00Z|8390|
|[pmaports-oriole](https://github.com/Rocho-EL-Locho/pmaports-oriole/commit/30b31c699acf55573a23a49271c9f06e0367d001)|v1.27.1|`30b31c699acf55573a23a49271c9f06e0367d001`|2026-12-22T23:13:45+01:00|95|
|[pmbootstrap](https://gitlab.nura.eco/nura/pmbootstrap/-/commit/c062aa7662b709139815d37ebbb5a0b35e23dc66)|c062aa7|`c062aa7662b709139815d37ebbb5a0b35e23dc66`|2026-12-14T18:27:33+01:00|259|
|[port](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/commit/ff523c1437d8649a3a1feb090233b46a1d229d9b)|ff523c14|`ff523c1437d8649a3a1feb090233b46a1d229d9b`|2026-12-23T10:20:30+01:00|960|

### Рецепты и теги, отличные от HEAD либо используемые отдельно

- [linux-gs101 v7.3.10-r335](https://github.com/Rocho-EL-Locho/linux-gs101/commit/1916756d14ca0433edbd45919662d26247eba5d9) `1916756d14ca0433edbd45919662d26247eba5d9`
- [oriole-sensors v1.0.1](https://github.com/Rocho-EL-Locho/oriole-sensors/commit/4e53050fa3102900038eed01f84a44ef9245af8b) `4e53050fa3102900038eed01f84a44ef9245af8b`
- [oriole-audio v1.0.0](https://github.com/Rocho-EL-Locho/oriole-audio/commit/dd181ae0da16f62d9b8587379cd0fc99f1d0b791) `dd181ae0da16f62d9b8587379cd0fc99f1d0b791`
- [oriole-modem v1.0.0](https://github.com/Rocho-EL-Locho/oriole-modem/commit/4cdb2284540139c04b93e7fe813f073e19d8fa78) `4cdb2284540139c04b93e7fe813f073e19d8fa78`
- [oriole-camera v1.0.0](https://github.com/Rocho-EL-Locho/oriole-camera/commit/16b6f72b5f8f594022945728840fd0f4e2fbad54) `16b6f72b5f8f594022945728840fd0f4e2fbad54`
- [oriole-fingerprint v1.0.0](https://github.com/Rocho-EL-Locho/oriole-fingerprint/commit/a9f024ee5be8c195e6f7f49d712d5eb2ef585302) `a9f024ee5be8c195e6f7f49d712d5eb2ef585302`
- [oriole-gnss v1.0.0](https://github.com/Rocho-EL-Locho/oriole-gnss/commit/70900db756eabecc87140248dc88e4a3b0a5ce7a) `70900db756eabecc87140248dc88e4a3b0a5ce7a`

Пакет ядра r336 использует тег исходника r335. В linux-gs101 и oriole-sensors HEAD отличается от закреплённого тега только CHANGELOG.md. Историческая база патчей ec98dddc8d525c874603a8e91ae6113d2b0c66d1 взята из docs/building.md, не является зафиксированным автором полным окружением сборки.

|Локальный рецепт|Версия APKBUILD|
|---|---|
|device-google-oriole|6-r74|
|linux-postmarketos-gs101|7.3.10-r336|
|oriole-audio|1.0.1-r0|
|oriole-camera|1.1.0-r0|
|oriole-fde|0.1.3-r0|
|oriole-fingerprint|1.0.0-r1|
|oriole-gnss|1.0.0-r0|
|oriole-modem|1.2.0-r0|
|oriole-phosh|1.0.0-r0|
|oriole-plasma|1.3.0-r0|
|oriole-sensors|1.0.1-r0|
|oriole-system|1.9.0-r0|
|plasma-mobile-back-gesture|1.0.0-r0|
|ffmpeg|9.1-r107|
|gst-plugins-base|1.28.9-r100|
|kdeconnect|26.08.3-r101|
|libcamera|99990.8.0-r54|
|mesa|26.3.2-r100|
|networkmanager|99991.58.0-r103|
|plasma-camera|26.08.3-r102|
|powerdevil|6.8.4-r100|
|qt6-qtsvg|6.12.1-r100|

## Внешние компоненты

- [Arch pmbootstrap](https://archlinux.org/packages/extra/any/pmbootstrap/), [Arch qemu-user](https://archlinux.org/packages/extra/x86_64/qemu-user/) и локальные pacman -Q, pacman -Si. Требования конкретного клона в pmbootstrap/pmb/config/__init__.py и pmbootstrap/pyproject.toml. Минимум из pmaports.cfg 3.11.0.
- [Panfrost, PanVK и Rusticl](https://docs.mesa3d.org/drivers/panfrost.html), [модули EdgeTPU Google](https://android.googlesource.com/kernel/google-modules/edgetpu/), [llama.cpp](https://github.com/ggml-org/llama.cpp), [сборка llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md), [проверки ядра Moby](https://github.com/moby/moby/blob/master/contrib/check-config.sh).
- [Релиз Codex rust-v0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0), [метаданные](https://api.github.com/repos/openai/codex/releases/tags/rust-v0.180.0). SHA-256 codex-aarch64-unknown-linux-musl.tar.gz по GitHub `4ed8e88d543f90fb5d695303f739f3ec50a515cf1d8cf04f6c24e3d5c9b7409c`. Получены только метаданные. Это не проверка запуска на устройстве.

## Локальные доказательства

В каталоге проекта находятся recovery/SHA256SUMS и distfiles/sources.tsv с SHA-512, именем и URL каждого из 30 архивов. В evidence/ сохранены device-readonly.txt, prebuilt.tsv, index-verification.txt, zip.log, compare.log и delta.log, инвентаризация inventory.tsv с SHA-256, режимом, типом и путём, scan.json, findings.tsv с номерами строк, archive.log, archive-hits.tsv, fetch.log и копии индекса и ключа. scan.py, archive-scan.py и verify.py — написанные для аудита локальные проверочные программы. Они используют пути этой машины и рабочий каталог work. Не являются установщиками. Записи о совпадении шаблона сами по себе не означают опасность. В списках перекрываются архивы и клоны. Суммы из APKBUILD подтверждают совпадение с рецептом автора, а не независимую проверку безопасности всей цепочки.
