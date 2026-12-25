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

Проверки: Nura+aarch64, root OverlayFS upperdir=/upper/data, /upper tmpfs, штатные keys и один flock. Перед install >=512MiB MemAvailable и >=256MiB upper free. Apk3 solver получает exact pins всех установленных версий; новые зависимости <=64MiB распакованных файлов, их версии также фиксируются. Ядро/musl/systemd/Mesa/Phoc/Phosh не обновляются. Existing packages намеренно становятся явными world constraints в этом одноразовом RAM-сеансе. Нет fullupgrade, arbitraryURLs и unsignedflags.

Search ограничен60s, install/remove120s; apk address-space cap384MiB, parent каждые0.5s останавливает группу при MemAvailable<256MiB. Это stop/admission policy, не абсолютная гарантия от package-script OOM. После сбоя inspect apk info; не повторять слепой upgrade. --no-cache, общий tmpfs cap сохраняется. Удалять можно лишь установленное помощником. После reboot весь RAM state исчезает.

## Проверки и нагрузка

Шесть synthetic unit cases PASS: exact pins; oversizeddependency, critical, untrackedremove, nonRAM, lowRAM refusal. Python/installer syntax PASS. Реальный apk3 JSONquery проверен на current351.

Минимальный ARM64 QEMU target реально установил подписанные musl+tree, разрешил dependency, запустил tree, сохранил приложение/file/settings/wallpaperURI после reboot+kill и удалил tree. APK450797B+index541kB, guest512MiB/1CPU, boots2.602/2.204/2.602s, после теста процессов не осталось. Это не полный DesktophelperE2E и не физический допуск.

Runtime apk indexrefresh/search через USB-интернет и полныйhelper в RAMdesktop пока этим автором НЕ проверены. После интеграции сети нужны update/search/install/run/remove и RAM/upper before/after. Сравнение нагрузки реального пользовательского сеанса незавершено.

## Дальше

htop/nano/curl/wget/btop — кандидаты, не массовая установка. Будущий touchUI должен показывать solverplan/размер/RAM и обращаться к штатному apk backend без root-shell из пользовательского ввода. Для permanentimmutable root нужен отдельный app-layer/imagepolicy: нынешний helper ему специально отказывает.

Подробности и VM aggregate: research/permanent-installation/VIRTUAL_PROTOTYPE.md, virtual-result.json.
