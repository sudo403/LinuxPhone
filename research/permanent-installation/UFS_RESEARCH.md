# UFS GS101

Локальное дерево `work/ni03/linux` содержит `drivers/ufs/host/ufs-exynos.c` с `google,gs101-ufs`, а также `drivers/phy/samsung/phy-gs101-ufs.c`. В `arch/arm64/boot/dts/exynos/google/gs101.dtsi` контроллер `ufs@14700000` имеет четыре register regions `hci/vs_hci/unipro/ufsp`, SPI532, шесть clock inputs, pinctrl reset/refclk, `samsung,sysreg`, ссылку на `ufs_0_phy`. PHY описан по `14704000`, с PMU syscon и ref clock. Оба узла в общем dtsi disabled; конкретная board DT и kernel config должны оцениваться вместе.

Наличие compatible и кода — **SOURCE_PRESENT**, не LINK_UP и не READ_SAFE. Текущий RAM kernel специально исключает UFS; его нельзя «немного расширить» в общем релизе и считать безопасным. Нужен отдельный исследовательский boot с идентичностью драйверов/DT/firmware и отдельным решением владельца.

Исследовательская последовательность без команд записи: сначала source/DT/Kconfig audit, затем отдельный контролируемый probe/link/read-only inventory; после этого испытание только выделенного владельцем Linux пространства. Даже read-only mount ext4 может replay journal и записывать: для защиты Android не достаточно одной mount опции ro. Безопаснее не монтировать Android вообще.

Риски: clock/reset sequencing, PHY init, runtime PM, suspend/resume link state, timeout/retry loops, thermal/питание, cache flush semantics, Android encryption и FMP зависимости. Конкретный производитель/ёмкость UFS этого телефона не установлены. Мы не извлекаем Android ключи и не анализируем криптографические защиты.

PASS отдельного этапа: ограниченные операции без неожиданных записей, стабильный link под PM, понятный recovery и возврат Android. STOP: ошибка идентичности, неконтролируемые записи/повторы, timeout storm, аппаратные ошибки, нагрев или потеря восстановления.

[Документация Linux UFS](https://docs.kernel.org/scsi/ufs.html), [ext4 read-only replay warning](https://www.kernel.org/doc/html/latest/admin-guide/ext4.html). Точные GS101 выводы выше сделаны из локального дерева, без заявлений о другой версии upstream.

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.

## Точные Kconfig/Makefile зависимости локального дерева

- `CONFIG_SCSI_UFSHCD`: depends SCSI && SCSI_DMA; выбирает PM_DEVFREQ/DEVFREQ_GOV_SIMPLE_ONDEMAND/NLS.
- `CONFIG_SCSI_UFSHCD_PLATFORM`: platform transport.
- `CONFIG_SCSI_UFS_EXYNOS`: depends SCSI_UFSHCD_PLATFORM && (ARCH_EXYNOS || COMPILE_TEST), включает GS101 compatible в ufs-exynos.c.
- `CONFIG_PHY_SAMSUNG_UFS`: depends OF && (ARCH_EXYNOS || COMPILE_TEST), selects GENERIC_PHY/MFD_SYSCON.
- Samsung PHY Makefile включает `phy-gs101-ufs.o` внутрь `phy-exynos-ufs` именно через CONFIG_PHY_SAMSUNG_UFS; отдельного CONFIG_PHY_GS101_UFS здесь нет.

Предложен изолированный `scripts/ufs-research.fragment` только как source для БУДУЩЕГО отдельно разрешённого исследовательского ядра. В NI03.6 он не применяется/не компилируется. Включение блока не делает доступ read-only; нужны независимые write-policy/DT/recovery gates. Fragment не содержит поддержки чтения зашифрованного Android и не объявляет драйвер готовым. Main kernel03.sh по-прежнему запрещает CONFIG_*UFS*=[my].
