# Постоянный rootfs и apk

Факты из текущего root reference351: `/etc/os-release` сообщает Nura edge, ID=nura, ID_LIKE=alpine. Interpreter `/lib/ld-musl-aarch64.so.1`; native `/sbin/apk` сообщает apk-tools3.0.14-r0/aarch64. Это не Debian/Ubuntu и не glibc root. Репозитории: Nura postmarketos main, systemd extra-repo и Alpine edge main/community. Смешение веток не расширяется: сохраняем текущую конфигурацию и штатные ключи, не добавляем произвольные репозитории.

В текущей RAM-системе upper `/upper/data` на tmpfs; приложения/настройки исчезнут после сеанса. Новый `nura-packages` допускает только этот режим и простые имена, проверяет RAM/overlay, использует apk3 solver, фиксирует все уже установленные версии и exact versions новых зависимостей. Новые файлы до64MiB; нет upgrade, unsigned flags или произвольных URL. Это admin-terminal helper, а не законченный графический магазин.

Постоянная версия должна хранить apk database/world вместе с соответствующим приложенческим root, а не отдельно от файлов. Несовместимое обновление musl/systemd/Mesa/Phoc/Phosh не решается пользовательским `apk upgrade`: оно входит в проверенный системный image. На immutable `/usr` обычная установка требует отдельного слоя/образа или выделенного app root; это ещё не реализованный полноценный transactional package system.

VM проверил реальный apk install musl+tree с подписью/зависимостью, выполнение tree, сохранение после перезапуска/kill и удаление. VM использовал маленький отдельный target, **не весь351Desktop**. UI-helper admission проверен6 synthetic cases; network update/search и физическая установка в текущий RAM-сеанс остаются отдельной runtime проверкой после интеграции сети.

[Официальное руководство Alpine](https://docs.alpinelinux.org/user-handbook/latest/Installing/manual.html) описывает repositories/keys; в этой работе ключи не заменялись.

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.
