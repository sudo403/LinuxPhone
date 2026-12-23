# oriole A2 · состав локальной сборки e0af6b1a

**Для личного стенда.** На телефоне не запускалось. Сначала прочитайте [план испытаний](FIRST_BOOT.md) и [результаты](BUILD_RESULT.md). Установочного скрипта нет. Стандартная проверка Android может отклонить обе пары. Не прошивать тестовый DTBO.

Общий boot используется только с одним вариантом vendor_boot. RAM передаёт статус по USB. External ожидает отдельный USB-носитель с распакованным образом. Rootfs содержит файлы Google и хеш локального PIN. Не публиковать.

Проверка всех выданных файлов, включая этот список, выполняется в каталоге комплекта командой `sha256sum -c SHA256SUMS`. Файл контрольных сумм не подписан.

После распаковки USB-образ занимает **2 705 494 016 байт**, SHA-256 `63c2f2a456140f09e22f5013e6ffb7988d1e312cbfed6adc12d1430bcee771eb`. В checks/raw.sha256 указаны также два составных диапазона. Их нет в виде отдельных файлов. Хеши модулей в checks/modules.sha256 относятся к каталогу modules/7.3.10-gs101-a2-development внутри архива.

## Загрузочные файлы и USB-образ

|Файл|Байты|SHA-256|
|---|---:|---|
|[boot.img](boot.img)|13 844 480|`475c04860067bd16d459617a11b58ff6e5c497099693d134f8358bc756a0e56c`|
|[ram/vendor_boot.img](ram/vendor_boot.img)|845 824|`7707ca0f8f7b282529094272f29ee5d896e96f3cc3c32e6b1c35eb14d61eec78`|
|[external/vendor_boot.img](external/vendor_boot.img)|1 181 696|`5de2b56c010f14194c54077712cbd4ce20d00108327b74e3051c616b97afa6ab`|
|[nura-phosh-usb.img.zst](nura-phosh-usb.img.zst)|537 040 958|`7c24685933dc0d05da5e883dbb5b6d58b90783a4d40a7d1e0ec75dd41aae8f51`|

## Ядро, компоненты загрузки и отладочные файлы

|Файл|Байты|SHA-256|
|---|---:|---|
|[Image](Image)|28 160 512|`5fc68ff2f0829e763fe6314cf8ee4fd3c67fe82320598818e98d0b4a11bcd502`|
|[Image.lz4](Image.lz4)|13 836 680|`46d53c01cf1ed9388d565590d2cab15bcabfcea583fa8e42a294d932df8ec008`|
|[gs101-oriole.dtb](gs101-oriole.dtb)|119 533|`52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8`|
|[kernel.config](kernel.config)|222 086|`de8c609acb1ded4ef5e0fde8e6e11d624b9a4aabaad92396f1946b6a82d9cf6f`|
|[modules.tar.zst](modules.tar.zst)|16 192 457|`7f79ec14cb028cda5b2753a1026b41f0dc3d7d886616d9971e1aa3a950158dfc`|
|[modules.x509](modules.x509)|1 324|`634cf1c7a45da4a50cec2dec220908fca1071708fb79c853bbb6827db70241e8`|
|[ram/initramfs.cpio.gz](ram/initramfs.cpio.gz)|715 877|`1c553b3d4e18bfee057c764a57acae94f70680a8c9fb3fc0f306dc60968a6576`|
|[ram/bootconfig](ram/bootconfig)|67|`6c587def24c131bef6c708063363db31c3e7fd215dbdc8fd651e76b3363bda23`|
|[external/initramfs.cpio.gz](external/initramfs.cpio.gz)|1 050 811|`137615e3cd92cb28aa1daaa9af7333ee6c5a253a2550ba45e7bea20b55ff2526`|
|[external/bootconfig](external/bootconfig)|72|`bdbfb093fed244c4e1abfa9324e33409ccf788a5af3fd2f7a33f08efdf31b437`|
|[vmlinux.zst](vmlinux.zst)|13 797 350|`fd2792d240a6bb12ebe348cfa2f6b9beedd443c92bff3d86fe92844b5d83cdeb`|
|[System.map.zst](System.map.zst)|1 143 771|`6b9cb783091a70257fdf1c38955cc35b1292598c8ad8ad08282aa00e2d95b4ff`|

## Только для теста разбора на ПК

|Файл|Байты|SHA-256|
|---|---:|---|
|[offline-only/lab-dtbo.img](offline-only/lab-dtbo.img)|3 794|`5eefbbb31443569bf4d4d73b96cc1a16979a7fe81374b2f7696025380878bba3`|

## Ветка, план и результаты

|Файл|Байты|SHA-256|
|---|---:|---|
|[oriole-safe-a2.bundle](oriole-safe-a2.bundle)|10 454 865|`651db87dfe93a1b506e084144d07c8854b1873869bd4b0504ef29e070d913b34`|
|[FIRST_BOOT.md](FIRST_BOOT.md)|12 576|`d460cc882292f92a035912597b9f167f88fb111d3ddc94bb4821793d8370e1b9`|
|[BUILD_RESULT.md](BUILD_RESULT.md)|14 309|`e653055a77537ea25acea5e9a89f313967eea23911bc237ffd9192c31aff13a8`|
|[LAB_BUILD.md](LAB_BUILD.md)|6 981|`fe7b28b3dca17715d498a7cd82f6b31414098813311e264a872f13d19112e181`|

## Журналы и инвентари

|Файл|Байты|SHA-256|
|---|---:|---|
|[checks/apply.log](checks/apply.log)|3 500|`bfd12384b4afcf750d471d39e7494a5b5a5289cc4d85b491cb722925f35f1f15`|
|[checks/assets.log](checks/assets.log)|776|`955edd88841b56d99b3d9663df3bfe23d5884053f290c876d3d9706a3166dec0`|
|[checks/bad-tree.log](checks/bad-tree.log)|72|`f9b8f30bafe1194b17b708209d6390c9f8fdbf7a37c70a1c8d3c3a2571d273fa`|
|[checks/board-final.log](checks/board-final.log)|1 481|`4e93340966c28cb101455e31c882beaed36cf333f7a4a597cfd45deba861e028`|
|[checks/boot.log](checks/boot.log)|173|`5335062dda62b29577d1014a0c41418dd97530b4d5a896e463ab66c9f839a859`|
|[checks/external.cpio](checks/external.cpio)|1 299|`f198d63dccab4d8233080f78e054facadc4b47c6a6c727f4e2094c0124dcd0c4`|
|[checks/external.log](checks/external.log)|901|`647ec0a29f92306955b15e9585a66f1a7e75f36c05ae1d938bcfae299580d74a`|
|[checks/external.xbc](checks/external.xbc)|72|`bdbfb093fed244c4e1abfa9324e33409ccf788a5af3fd2f7a33f08efdf31b437`|
|[checks/fp-final.log](checks/fp-final.log)|152|`447573686faa3c1608fc9a164b1db1c7317750ad63aca8323cfacc4b77d011c3`|
|[checks/fsck.log](checks/fsck.log)|298|`aa8d5b0a0a40b0936f2872a17c18fab265bbbad44896e916dd5837302e97d41f`|
|[checks/fsinfo.log](checks/fsinfo.log)|2 265|`7d43dbb42ebd75ae5b3da0b1c5dd12b509c7acde964d72184ce21f1c5e18c80b`|
|[checks/gsprobe.log](checks/gsprobe.log)|26 618|`05c07b90ca96cd804a4e876f57c321241603cce04791d095130c88f4a20815d6`|
|[checks/inputs.log](checks/inputs.log)|2 602|`14308deea803e9c6b9044cdd99a67fdb7845bfbb5d88b086a831db02cf4dd655`|
|[checks/installed.txt](checks/installed.txt)|21 156|`cd4b0e69d4678cadec81c7eb2c4ff29f813ce7de7f5a97f23a87ca282a04e9b5`|
|[checks/k3.log](checks/k3.log)|6 338|`86c312cd8d9db600272055bac333a68d7c0403739a6aa689fc17fa114345ddfe`|
|[checks/lab-dtbo.log](checks/lab-dtbo.log)|133|`b61a0450adae403786580ab75fd2caf0c24ecff389f243f0f0d7867a8886cd88`|
|[checks/lab-dump.log](checks/lab-dump.log)|5 027|`56a9be8745e342b24f2f3d0137c617abd430e03575be582b8630f1958e06455b`|
|[checks/modules.sha256](checks/modules.sha256)|85 787|`edd282a971c1b19b747d0374b6590719bef3f17fb6338c9670970e2400952bb6`|
|[checks/ram.cpio](checks/ram.cpio)|1 025|`3e30aa8a16521525252eae8a5bc6cf54791af4c3c092c10a486147bec26691a5`|
|[checks/ram.log](checks/ram.log)|899|`31a585d2a0d770ed7c72a9a2c62be8dd1a7eebc640fa668a689ef1d458420b99`|
|[checks/ram.xbc](checks/ram.xbc)|67|`6c587def24c131bef6c708063363db31c3e7fd215dbdc8fd651e76b3363bda23`|
|[checks/raw.bytes](checks/raw.bytes)|11|`72cb5830d355898059531ab184504e6b29ad3a116f888a21d7e5281385f796bb`|
|[checks/raw.sha256](checks/raw.sha256)|232|`cec328710237764c54ffd073a7028f1cefe9b12f6edde16e98121a5b37d6c5c8`|
|[checks/revision.txt](checks/revision.txt)|41|`30c181b563c34b047521e911037c716045656dc95d3329e25da36e32401d14e0`|
|[checks/rootfs.lock](checks/rootfs.lock)|360 645|`a50dd98696cac4acdfed308fa177f37af124b079c0c1cad92be3e71da655dd8a`|
|[checks/roundtrip.log](checks/roundtrip.log)|181|`6a677a6b5dc610116a5d3044f363621c7b681708d55e6da8aa83de611f3a4c92`|
|[checks/sealed-vm.log](checks/sealed-vm.log)|27 704|`23e628c7098e89f941e7ef8b32a841aedb087342f372797940bac5b40ca8ab6d`|
|[checks/stock.log](checks/stock.log)|1 371|`d902b94f90522b887e6a9eedd62030936b2b2077dc4de6df639430213d91b7ef`|
|[checks/test-final.log](checks/test-final.log)|3 344|`48c718066418fc8e84140423912da295e1220903751deb9f82a6caffd601a036`|
|[checks/verity.log](checks/verity.log)|411|`bbb3f5b3d485b99a8c77787f95808df325d39ec005f0bb59c15d519ade81b48e`|

