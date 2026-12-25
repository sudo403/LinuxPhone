# NI-03.6 — NetworkManager и сенсорное управление

## Реализовано

В Nura Monitor добавлена вкладка **Сеть**, с существующим мобильным масштабированием и прокруткой. Она показывает активный интерфейс, тип, локальные IPv4/IPv6, gateway, DNS, состояние Internet Connectivity NM, MTU, суммарные байты и скорости RX/TX, USB NCM carrier. При Wi-Fi показывается только процент сигнала из уже кешированного NM-скана. SSID/BSSID, имена профилей, пароли, ключи и токены не запрашиваются и не журналируются.

Один background worker читает только whitelisted поля `nmcli device show`, default routes и sysfs. GTK main loop не блокируется. Период — 5 с, только пока открыта вкладка; если предыдущая операция ещё выполняется, новый процесс не запускается. Таймаут команды 3 с, максимум один worker. Reset счётчиков, новая ifindex или пауза больше 30 с сбрасывают скорость, а не дают отрицательный/ложный показатель. Сам helper не печатает сетевые данные в stdout или журналы.

**Проверить DNS и HTTPS** — явная кнопка. Она запускает ограниченный `getent` и HEAD HTTPS к APKINDEX через стандартную CA-проверку curl; stdout/stderr подавлены. Скачивание индексов/пакетов не производится. Отдельная грубая проверка года — только подсказка, не NTP и не доказательство точности часов. Ошибка HTTPS требует проверить дату и CA, а не отключать TLS. NM `full` и результат этой кнопки обозначены отдельно: первое не заменяет фактический DNS/TLS тест.

**Настройки GNOME** открывает штатную сетевую панель. Monitor не хранит Wi-Fi secrets и не предоставляет root-команд. Squeekboard/штатный secret-agent отвечают за ввод пароля. Если нужной панели нет, отображается явная ошибка, а не скрытая установка пакетов. Поддержка встроенного радио зависит от отдельного Wi-Fi исследования; наличие вкладки не означает рабочего Wi-Fi на Pixel.

## Аудит staging rootfs (только чтение)

На момент аудита `work/ni036/root` содержал:

- nmcli, curl, getent, timeout, gnome-control-center;
- `/etc/ssl/certs/ca-certificates.crt`;
- lab в `netdev` и `plugdev`;
- upstream NM polkit policy и правило `01-org.freedesktop.NetworkManager.settings.modify.system.rules`: активный пользователь plugdev может менять профили;
- штатную polkit policy `network-control`, `settings.modify.own`;
- systemd-timesyncd в исходном списке пакетов.

Новых broad polkit-разрешений, отключения авторизации, автоподключения к чужим сетям, сканирования радио или сохранения пароля вне RAM не добавлялось. Политика зависит от фактической logind active-сессии. Успешная авторизация lab через Phosh на **реальном телефоне ещё не подтверждена**. Наличие файла policy — не доказательство активной сессии. При отказе интерфейс должен сообщить об ошибке, не заменять авторизацию root helper.

Профили GNOME/NM записываются в RAM OverlayFS этой системы; постоянная установка и постоянное хранение Wi-Fi паролей этим выпуском не вводятся. USB-профиль телефона дополнительно создаётся `save no`, отдельным UUID и удаляется service trap. Управление телефонным статическим USB-адресом не требует пароля lab: это существующий system service.

## Установка

`mobile/install-network36.sh /absolute/staging-root` копирует:

- `mobile/network36/network36.py` → `/usr/local/lib/nura/network36.py`;
- `mobile/bin/nura-monitor` → `/usr/local/bin/nura-monitor`;
- `host03/overlay/usr/local/sbin/nura-usb` → `/usr/local/sbin/nura-usb`.

Monitor импортирует helper из `/usr/local/lib/nura`. Поэтому **оба файла устанавливаются вместе**. Изменение только executable без helper недопустимо. Installer отказывается от `/`, не запускает службы и не редактирует сеть рабочего компьютера. В этом направлении staging rootfs напрямую не изменялся.

## Проверено и что остаётся

Пройдены 27 тестов сети и запуска с имитацией, проверка синтаксиса shell и опыт с veth в изолированном сетевом пространстве имён. Проверены допустимые поля, отказ от secret/name полей, invalid IP/interface, IPv6, speed reset/ifindex, cached Wi-Fi signal `--rescan no`, bounded TLS check без `-k`, ошибки отсутствующих программ и timeout. Опыт с veth проверяет только локальный IPv4 и удаление временных интерфейсов.

В Phosh на ARM64 QEMU при разрешении 720×1600 открыта пятая вкладка «Сеть».
Подтверждён вывод об отсутствии подключения и интерфейса USB NCM в изолированной VM.
Работа с реальным интерфейсом, secret-agent, ввод пароля и нагрузка на физический
Pixel остаются непроверенными. Ограничение гостевого firewall описано в USB_NETWORKING.md.

Управление пакетами остаётся отдельным RAM-only механизмом `nura-packages`; Monitor не вызывает привилегированную установку скрыто.

Источники: [NM D-Bus](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/gdbus-org.freedesktop.NetworkManager.html), [IPv4 settings](https://www.networkmanager.dev/docs/api/latest/settings-ipv4.html), [nmcli](https://networkmanager.dev/docs/api/latest/nmcli.html). API необходимо сверять с фактически установленной версией; неподдерживаемые свойства не игнорируются для мнимого PASS.
