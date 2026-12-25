# NI-03.6 — статус и допуск Wi-Fi

## Что доступно сейчас

Встроенный Wi-Fi: **BLOCKED / NOT PHYSICALLY TESTED**. Сетевой основной путь NI-03.6 — независимый USB NCM; его проверку ведёт отдельное направление. Наличие BCM4389 в исходном DT и установленного NetworkManager не означает существование `wlan0`.

| Слой | Статус |
|---|---|
| Идентификация BCM4389/PCIe1 | Подтверждена согласованными source/manifest, без нового physical chip read |
| PCIe GS101 в контрольном kernel.config | Выключен |
| ABI-совместимый bcmdhd в NI-03.6 | Не собран/не допущен |
| Firmware/NVRAM/CLM | Состав и hashes есть в private stock manifest; наличие в RAM и право публичного включения не доказаны |
| NM/Phosh client, WPA2/WPA3, DHCP/DNS/HTTPS по WLAN | Требует реального интерфейса и физического теста |
| Физические Wi-Fi power/reset/PM проверки | Не выполнялись |

Точная карта зависимостей и ссылки — [WIFI_RESEARCH.md](WIFI_RESEARCH.md). Отдельный экспериментальный kernel fragment намеренно не выдаётся за рабочий: включение одного CONFIG_PCIE_GS101 без DT/rail/firmware аудита не является безопасной реализацией.

## Отдельный экспериментальный вариант

Сохранять основную USB/GPU/UFS-disabled конфигурацию неизменной. В отдельном output закрепить parent kernel/source hashes и diff; допускается только Wi-Fi transport/driver delta. До радиовключения отдельно проверить rail/clock/reset ownership: WL_REG_ON gpp14-2, PCIe1 rails, PERST/CLKREQ, wake pins; firmware/NVRAM/CLM должны соответствовать именно oriole и SKU. Не использовать универсальную скопированную калибровку/случайный MAC.

После разрешения аппаратной сессии последовательность допуска:

1. Проверить отсутствие storage nodes/доступа UFS и сохранность USB recovery; сверить hash загруженного experimental kernel/DTB.
2. Подтвердить один драйвер, загрузку точной firmware, PCIe enumeration и runtime PM без reset loop. Только bounded logs с удалением MAC/SSID/уникальных идентификаторов.
3. Через NetworkManager показать rfkill и интерфейс в Phosh; проверить ввод пароля экранной клавиатурой. Профиль и secret storage — исключительно RAM, без debug-логов пароля.
4. На собственной точке доступа: scan, штатные WPA2 и WPA3 при фактической поддержке, DHCP lease, DNS, корректное время/CA, HTTPS. USB маршрут оставить аварийным; не менять маршрут ноутбука.
5. Disconnect/reconnect, rfkill off/on и coexistence BT проверять отдельно; не использовать общий power-cycle как безусловный recovery. Проверить утечку RAM, IRQ storm, CPU, температуру, idle power и bounded retry/backoff.
6. Зафиксировать source/config/DTB/driver/firmware hashes и фактическую длительность. Любой reset storm, abort, OOM или потеря USB — остановка experimental ветки, без ослабления main допуска.

Пороговых значений idle/радиопотребления по этому телефону в новой конфигурации ещё нет: до/после нужны сопоставимые PHY/link условия. Нельзя объявлять энергопотребление или стабильность доказанными по source-аудиту.

## Предоставленная безопасная подготовка

Исследованы driver/DT и существующие factory manifests; составлен точный список блокеров и испытаний. В main не добавлены автоматический module load, firmware installer, reset worker или фоновый scan. Это сознательная граница готовности: пользовательский приоритет USB-интернета сохраняется, непроверенный Wi-Fi не делает NI-03.6 непригодной к выпуску. Новая физическая работа требует отдельного разрешения владельца.
