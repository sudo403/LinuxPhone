# NI-03.6 — интернет по USB

## Фактический результат

В 27 тестах с имитацией сети и запуска проверены временная сеть NM, закрытие её D-Bus lease, возврат DNS после пропадания uplink, защита default route, pinning SSH, ошибки и исчезновение кабеля. Отдельный новый user/network namespace проверил veth, IPv4-адреса, MTU, TCP и удаление маршрутов. **Интернет на Pixel 6 не проверен.** На устройстве NI-03.6 ещё не запускалась; физические устройства, ADB и Fastboot в этой работе не использовались.

Полный путь NM shared → Wi-Fi ноутбука → публичные DNS/HTTPS, настоящий cable unplug, SIGKILL процесса с настоящим NM и работа firewall требуют отдельного испытания владельцем. Mock-тесты не доказывают их физическую работу. Первый физический запуск версии остаётся Power Probe, сетевой desktop запускается отдельно после допуска.

## Аудит исходной архитектуры

`usb.c` уже создаёт один составной configfs gadget: ACM00 для телеметрии, ACM01 для доставки live rootfs, `ncm.usb0` для Ethernet. Сеть не замещает ACM и не участвует в решении о возврате Android. Эти configfs/handoff-механизмы не изменялись.

| Параметр | Значение |
|---|---|
| Подсеть | `10.77.0.0/29` |
| Ноутбук | `10.77.0.1` |
| Телефон | `10.77.0.2`, статический адрес |
| DHCP NM | `10.77.0.3–10.77.0.6`; телефону DHCP не требуется |
| DNS телефона | `10.77.0.1`, resolver NM shared |
| IPv4 | NM `shared` только на NCM ноутбука; manual на телефоне |
| IPv6 USB | явно disabled; IPv6 остальных интерфейсов не меняется |
| MTU | явно 1500 на обеих сторонах |
| SSH | только IPv4 `10.77.0.2`, пользователь lab, источник `10.77.0.1` |

Хост проверяет не просто MAC: точный preflight USB-порт, ancestry sysfs, gadget strings, `cdc_ncm`, MAC и ifindex. Перед активацией отвергается пересекающийся маршрут даже из немain-таблиц. Никакой fallback на похожий USB/Ethernet адаптер не добавлен.

## Изменения NI-03.6

- Shared-профиль: точный интерфейс, `autoconnect=false`, `never-default` для обеих IP-семей, `persist=volatile`, `bind-activation=dbus-client`. Закрытие приватного D-Bus соединения деактивирует профиль, NM удаляет volatile-профиль. Отдельного вызова `nmcli` хоста нет.
- `Session.close()` сперва закрывает lease, затем ожидает worker. Ограниченный незавершённый worker не читает уже удалённые ключи: runtime-каталог очищается после его выхода. Повторное закрытие безопасно; старый worker не закрывает новый lease.
- Проверка USB default route перед активацией и раз в 15 с, IPv4 и IPv6, включая multipath. При ошибке закрывается **только собственный lease**. Старые маршруты ноутбука не восстанавливаются из снимка, чтобы не испортить законную смену uplink.
- Начальный маршрут ждём не более 30 с, ключ/SSH — 120 с. Потеря uplink не пересоздаёт desktop, gadget, Wi-Fi, SSH или ACM. DNS/HTTPS перепроверяются через 60 с, в журнал попадают только смены состояния. DNS-ответы и stderr SSH/curl не записываются.
- Телефонный `nura-usb` создаёт отдельный UUID (`save no`, `autoconnect=no`), ставит trap и удаляет **этот UUID**, а не все профили с похожим именем. SSH-процесс останавливается при cleanup. При SIGKILL телефона trap не выполняется, но весь профиль находится в RAM и исчезает с завершением RAM-сеанса; хостовый lease от него независим.
- Никакого скачивания пакетов или изменения часов при запуске сети. `curl` проверяет CA и hostname штатным способом. Не добавлены `-k`, HTTP fallback, ssh-keyscan или обход host-key verification.

## Firewall и безопасность хоста

Гостевой firewall требует отдельного решения. В RAM QEMU команда nft сообщила
`Not supported`. В конфигурациях виртуального и диагностического ядер
`CONFIG_NF_TABLES=m`; дополнительные модули заблокированы. В этом испытании
виртуальная сеть отключена (`-nic none`), сетевые профили хоста не создавались.
До проверки фильтрации первый Desktop должен оставаться офлайн.

Нельзя обещать «firewall вообще не меняется»: NM shared по назначению временно создаёт собственные правила NAT/forwarding и DNS/DHCP для USB-подсети. Это штатные scoped-правила NetworkManager. Скрипт не отключает firewall глобально, не очищает таблицы, не открывает внешние порты и не правит sysctl вручную. Очисткой этих правил владеет NM. В разработке настоящий NM/firewall ноутбука не менялся; полную до/после проверку реального NM ещё необходимо выполнить владельцу.

Основной Wi-Fi-профиль ноутбука не читается, не отключается и не пересохраняется. В USB-профиле нет upstream gateway/DNS, он не может назначаться default через настройки NM. Самостоятельно исправлять общий маршрут запрещено. `nura-sshd.conf` уже ограничивает источник/IP и отключает forwarding, tunnelling, root/password login; эти ограничения сохранены.

SIGKILL launcher закрывает соединение с системной D-Bus на уровне процесса; контракт NM обязан снять activation. Временные ключи в приватном `$XDG_RUNTIME_DIR/nura-ni03` при SIGKILL могут сохраниться до logout. Следующий запуск намеренно не удаляет неизвестный существующий каталог и откажет, вместо обхода блокировки. При обычном завершении/Ctrl+C каталог удаляется. Общий flock launcher сохраняется.

## Проверки

Из корня source worktree:

```sh
PYTHONPATH=oriole-safe-a2:oriole-safe-a2/lab/interactive \
  PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
  lab.interactive.test_network36 lab.interactive.test_launcher03 -v
python3 -B oriole-safe-a2/lab/interactive/network36_namespace.py
```

Вторая команда сама создаёт новый user+network namespace, убеждается, что в нём только loopback и inode отличается от исходного. Только затем создаёт veth. В нём нет выхода в интернет и нет NetworkManager. Это **один namespace с парой veth**, а не доказательство двух отдельных сетевых стеков, NAT или настоящего NCM. На данном компьютере netlink в namespace требует разрешения sandbox; без разрешения следует STOP, а не запуск этих операций в исходной сети.

Фактический fixture: PASS, 0.032 с; MTU1500, .1/.2, TCP, default route до/после отсутствует, cleanup удалил оба интерфейса/маршруты. Первые попытки fixture с выключенным loopback дали ping/TCP timeout; они не засчитаны. Исправлен только fixture (`lo up`). Никаких реальных сетевых интерфейсов затронуто не было.

Первый набор из 25 тестов прошёл за 1,044 с. Среди них исходные тесты доставки/offline/pinning и новые: IPv6/multipath USB default, close-before-join/idempotence, stale lease, cancelled/cable-changed probes, timeout/TLS/redaction, DNS failure→recovery, invalid route cleanup, UI field whitelist, IPv6 parsing, reenumeration/counter reset, cached Wi-Fi signal без scan. Финальный набор из 27 тестов (1,682 с) проверяет также отказ при отсутствии явного режима и блокировку Desktop до успешного Power Probe.

## Сборка и будущая проверка

Source overlay устанавливается **интегратором**, в отдельный staging root:

```sh
bash oriole-safe-a2/lab/interactive/mobile/install-network36.sh /absolute/staging-root
```

Installer не запускает chroot/NM/службы, не использует сеть, не модифицирует host firewall. Он копирует Monitor, helper и телефонный nura-usb. Самостоятельно rootfs в этом направлении не изменялся. Для интеграции нужна обычная пересборка SquashFS и манифестов всей версии.

После отдельного разрешения владельца и успешного Power Probe: online `--desktop-gpu` / alias `--desktop-gpu-online`, offline `--desktop-gpu-offline` по-прежнему независим. На телефоне открыть Nura Monitor → Сеть → Проверить DNS и HTTPS. Не публиковать raw logs, PIN или ключи. Для физического PASS нужны: route/MTU/CA/time, реальный HTTPS в Firefox, unplug/replug, потеря uplink и восстановление, normal/Ctrl+C/SIGKILL cleanup, неизменность основного маршрута и отсутствие оставшихся собственных NM-правил. При любой сетевой ошибке контроль возврата остаётся на ACM, а не на SSH.

Ресурсы: мониторинг ограничен одним worker; страница закрыта — чтений NM нет. Host probes — две ограниченные команды раз в минуту, route guard — раз в 15 с, без бесконечных немедленных retry. Физические CPU/RAM/I/O до/после ещё не измерены; утверждение «нагрузка не выросла» не делается.

Источники: [NM AddAndActivateConnection2](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/gdbus-org.freedesktop.NetworkManager.html), [IPv4 shared/never-default](https://www.networkmanager.dev/docs/api/latest/settings-ipv4.html). Версия установленного NM должна поддерживать используемые свойства; отказ API не обходится постоянным профилем.

Дополнительный локальный smoke: AST всех пяти Python-исходников и shell syntax — PASS; installer в отдельном `/tmp` staging root скопировал все три файла побайтно, `/` отвергнут. Ограниченное сравнение **чистой генерации настроек**, 1000 вызовов: до 8.158 мс CPU, после 5.855 мс; 10000 whitelist-разборов — 38.243 мс CPU. Это короткий программный smoke, не нагрузочное испытание телефона/NM и не доказательство оптимизации. Чтений rootfs/NM/реальной сети в нём нет.
