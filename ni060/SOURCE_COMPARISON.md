# Сравнение исходников и принадлежность компонентов

Базы сравнения — NI-05.2 2e1dee5d, pmaports-oriole 5503e040 и linux-gs101 aa3faa18. Пути drivers приведены относительно дерева r339. Метка DONOR означает использование реализации из порта, включая изменения поверх Linux. Это обозначение не приписывает авторство всех исходных строк сопровождающему порта. Применённые к Nura решения находятся в ni060. Срезы конфигурации доступны в [config-delta.json](config-delta.json), отличия пакетов в [package-delta.json](package-delta.json). У первого JSON в столбце 05.2 взят desktop. Отдельный профиль подключения имеет имя 05.2-WLAN.

## Почему меняется конфигурация

|CONFIG_|05.2|r339|06.0|Решение|
|---|---|---|---|---|
|SCSI_UFS_EXYNOS, SCSI_UFS_CRYPTO|n|y|y|Дать драйверу доступ к UFS. Ранний probe требует отдельной квалификации|
|PCIE_GS101|n|m|m|Восстановить шину для WLAN и зависимостей CPIF|
|SUSPEND|n|y|y|Вернуть код перехода питания и проверить источники пробуждения до разрешения автоматического сна|
|GS101_ACPM_TMU|y|m|y|Сохранить раннее подключение к штатным термозонам. Проверить зависимость от загрузки mailbox|
|MODULE_SIG_FORCE|y|n|y|Загружать только модули этого доверенного набора|
|SQUASHFS, OVERLAY_FS|y|m|y|Избежать зависимости раннего монтирования от ещё недоступной ФС модулей|
|DEBUG_INFO_BTF|n|y|n|Сократить инструментальную нагрузку. Функции, требующие BTF, в этом профиле недоступны|

Полный DTB совпал с эталоном. В частности, сохранены контроллер UFS и PHY в arch/arm64/boot/dts/exynos/google/gs101.dtsi и их питание в gs101-pixel-common.dtsi. Это проверка входного DTB. Итоговое дерево после ABL и оверлея на A2 не считано.

## Карта решений

|Категория|Узел и место проверки|Кто управляет и зачем|
|---|---|---|
|UPSTREAM|Linux block, SCSI, dm-crypt, OverlayFS, systemd, greetd, BlueZ и PipeWire|Используются существующие подсистемы. Правила Nura определяют профиль и запуск служб|
|DONOR|drivers/ufs/host/ufs-exynos.c, gs101_ufs_pre_link и drivers/phy/samsung/phy-gs101-ufs.c|Оставлены аппаратные тайминги PHY, reset и переходы питания. Проверку GPT выполняет отдельная утилита Nura|
|DONOR|drivers/pci/controller/dwc/pcie-gs101-drv.c, gs101_pcie_host_init и gs101_pcie_modem_post_init|Контроллер общего назначения сохранён, при этом сервисы CPIF и загрузка прошивки модема ограничены. Проверять ошибки линка и состояние после сна|
|DONOR|drivers/iommu/exynos-iommu.c, exynos_sysmmu_probe и exynos_iommu_attach_device|Сохранены SysMMU и строгий режим DMA. Не переведены в обход ради ускорения. Проверять ошибки отображения при передаче по PCIe, видеодекодировании и сканировании DRM|
|DONOR|drivers/gpu/drm/gs101/gs101_drm_drv.c, gs101_drm_bind и drivers/gpu/drm/panfrost/panfrost_devfreq.c, panfrost_devfreq_init|Вывод через DRM/KMS и рендеринг разделены. Nura задаёт Phoc, путь GBM и частоту. Проверять реальный режим DSI и задания GPU отдельно|
|DONOR|drivers/thermal/samsung/gs101-acpm-tmu.c, gs101_tmu_probe и gs101_tmu_get_temp. CPUFREQ_DT, CPU_FREQ_THERMAL, EXYNOS_ACPM_CLK и S2MPG11_THERMAL|Политика охлаждения остаётся в ядре. Проверять получение температур, привязку cooling devices, изменение лимитов CPU/GPU при нагрузке и согласование с tuned. Нет измерений расхода в простое|
|DONOR|drivers/soc/samsung/gs101-sleep.c, gs101_slp_suspend и gs101_slp_resume|До проверки IRQ пробуждения, PMIC, возврата дисплея, UFS и радиоканалов автоматический сон отключён|
|MERGED|drivers/soc/google/aoc/aoc_firmware.c, _aoc_fw_is_valid, gsa-aoc, aoc-alsa и userspace/integrate.py|Файлы A2 и службы порта дополнены проверкой готовности обоих каналов. Отказ не должен открывать некалиброванные динамики|
|MERGED|kernel.sh, modules.py, early.py и init|Nura задаёт профиль, запирает загрузку модулей без действительной подписи, упаковывает ранние зависимости. USB configfs, ACM и NCM отделены от службы SSH|
|MERGED|userspace/integrate.py, nura-greeter, nura-shell и session|systemd запускает локальную настройку, greetd проверяет PAM. У Nura сохранены жесты и графические настройки, заменён клиент входа после двух отказов Phrog|
|NURA|rescue/init.c, menu.h, storage/inventory.c, storage/nura_storage.py и nura-run|Автономная диагностика, проверка обеих GPT, управление комплектами и проверка на файловом диске|
|REMOVED|ni050/storage/probe.fragment, storage.patch, ni052.patch, nura-watch, nura-pin, oriole-mark-boot-successful|Исключены из активного пути или замаскированы. Ограничения RAM и два владельца подтверждения слотов несовместимы с длительным рабочим сеансом. История сохранена|
|BLOCKED|TRUSTY, TRUSTY_VIRTIO_IPC, GSA_AOC, oriole-fde, загрузчик A2, скрипты разметки и обновления порта|Наличие модулей не подтверждает работу защищённых служб или записи ключей. Требуются испытания открытия и восстановления собственного тома, допуска образов и возврата после повреждения. Прямой записи модема, калибровок и идентификаторов нет|
