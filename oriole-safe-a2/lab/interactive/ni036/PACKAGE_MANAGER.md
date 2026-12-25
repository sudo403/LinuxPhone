# Пакетный менеджер NI-03.6

## Проверенная основа

Root351: Nura edge, ID=nura, ID_LIKE=alpine; musl aarch64, interpreter /lib/ld-musl-aarch64.so.1, apk-tools3.0.14-r0. Используется существующий apk, не apt/dnf и не glibc root. Systemd/Mesa/Phoc/Phosh сохраняются.

Настроенные репозитории: https://mirror.nura.eco/postmarketos/main ; https://mirror.nura.eco/postmarketos/extra-repos/systemd/main ; https://dl-cdn.alpinelinux.org/alpine/edge/main ; https://dl-cdn.alpinelinux.org/alpine/edge/community . Никаких новых repository/key.

Штатные публичные anchors: alpine-devel@lists.alpinelinux.org-58199dcc.rsa.pub, alpine-devel@lists.alpinelinux.org-616ae350.rsa.pub, build.postmarketos.org.rsa.pub. Подписи не отключаются.

## Работа в RAM

`install-packages-overlay.sh ROOT-CLONE` устанавливает только usr/local/sbin/nura-packages. Reference351 не меняется. В административном терминале:

```
nura-packages status
nura-packages search tree
nura-packages install tree
tree --version
nura-packages remove tree
```

Помощник не настраивает sudo/polkit/пароли и не повышает права скрыто. Графического магазина пока нет. Для непривилегированного пользователя нужен существующий административный механизм системы.

Проверки: Nura aarch64, корень OverlayFS с `upperdir=/upper/data`, штатные ключи и один `flock`. После `chroot` путь `/upper` скрыт. Для Desktop приёмник монтирует пустой каталог с того же tmpfs в `/run/nura/upper-stats` с флагами `ro,nodev,nosuid,noexec`. Помощник проверяет тип и флаги, запрашивает `statvfs` и отказывает при отсутствии этого монтирования. Каталоги `data` и `work` напрямую недоступны. В Power/GPU Probe и в прототипе с ext4 это монтирование не создаётся.

До установки требуется ≥512 МиБ доступной RAM и ≥256 МиБ свободного места в верхнем слое. Apk3 получает точные версии всех установленных пакетов и новых зависимостей. Лимит новых файлов — 64 МиБ после распаковки. При неизвестном размере или отсутствии запрошенного имени в плане установка прекращается. Версии существующих пакетов сохраняются в `world` на время сеанса. Помощник не принимает опции apk вместо имени пакета, сторонние URL и команды обновления системы.

Search ограничен60s, install/remove120s; apk address-space cap384MiB, parent каждые0.5s останавливает группу при MemAvailable<256MiB. Это stop/admission policy, не абсолютная гарантия от package-script OOM. После сбоя inspect apk info; не повторять слепой upgrade. --no-cache, общий tmpfs cap сохраняется. Удалять можно лишь установленное помощником. После reboot весь RAM state исчезает.

## Проверки и нагрузка

Девять модульных тестов прошли: фиксация версий, ограничения размера и памяти, защита системных пакетов, удаление только своих пакетов, тип корня и флаги tmpfs, отказ для опций и некорректных планов. JSON-запрос apk3 ранее проверялся на базе NI-03.5.1.

Минимальный ARM64 QEMU target реально установил подписанные musl+tree, разрешил dependency, запустил tree, сохранил приложение/file/settings/wallpaperURI после reboot+kill и удалил tree. APK450797B+index541kB, guest512MiB/1CPU, boots2.602/2.204/2.602s, после теста процессов не осталось. Это не полный DesktophelperE2E и не физический допуск.

Финальная RAM VM NI-03.6 запустила `nura-packages status` из тестовой
одноразовой службы systemd после `chroot`. Получены 2 664 017 920 байт
доступной памяти и 1 610 575 872 байта свободного пространства верхнего
слоя. Отдельно ARM64 apk3 в изоляции без сети прочитал установленную musl
1.2.6-r7 с числовым `installed-size` 723480. Это подтверждает формат запроса
и работу проверок окружения. Полный цикл поиска, установки, запуска и удаления
через помощник по USB ещё не испытан.

## Дальше

htop/nano/curl/wget/btop — кандидаты, не массовая установка. Будущий touchUI должен показывать solverplan/размер/RAM и обращаться к штатному apk backend без root-shell из пользовательского ввода. Для permanentimmutable root нужен отдельный app-layer/imagepolicy: нынешний helper ему специально отказывает.

Подробности и VM aggregate: research/permanent-installation/VIRTUAL_PROTOTYPE.md, virtual-result.json.
