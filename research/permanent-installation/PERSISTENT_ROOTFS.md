# Постоянный rootfs и apk

Факты из текущего root reference351: `/etc/os-release` сообщает Nura edge, ID=nura, ID_LIKE=alpine. Interpreter `/lib/ld-musl-aarch64.so.1`; native `/sbin/apk` сообщает apk-tools3.0.14-r0/aarch64. Это не Debian/Ubuntu и не glibc root. Репозитории: Nura postmarketos main, systemd extra-repo и Alpine edge main/community. Смешение веток не расширяется: сохраняем текущую конфигурацию и штатные ключи, не добавляем произвольные репозитории.

В текущей RAM-системе upper `/upper/data` на tmpfs; приложения/настройки исчезнут после сеанса. Новый `nura-packages` допускает только этот режим и простые имена, проверяет RAM/overlay, использует apk3 solver, фиксирует все уже установленные версии и exact versions новых зависимостей. Новые файлы до64MiB; нет upgrade, unsigned flags или произвольных URL. Это admin-terminal helper, а не законченный графический магазин.

Постоянная версия должна хранить apk database/world вместе с соответствующим приложенческим root, а не отдельно от файлов. Несовместимое обновление musl/systemd/Mesa/Phoc/Phosh не решается пользовательским `apk upgrade`: оно входит в проверенный системный image. На immutable `/usr` обычная установка требует отдельного слоя/образа или выделенного app root; это ещё не реализованный полноценный transactional package system.

В минимальной VM проверены установка подписанных musl и tree, запуск, сохранение после перезапуска и принудительной остановки, удаление. В отдельном полном сеансе Phosh проверены штатный `apk --no-network`, запуск `tree` после перезагрузки и повторное чтение файла и GSettings с виртуального ext4. Для этого использован локальный подписанный APK. Помощник `nura-packages` рассчитан исключительно на RAM и не разрешает изменения ext4. Его проверки и границы описаны в `PACKAGE_MANAGER.md` комплекта NI-03.6.

[Официальное руководство Alpine](https://docs.alpinelinux.org/user-handbook/latest/Installing/manual.html) описывает repositories/keys; в этой работе ключи не заменялись.

Статус NI-03.6: исследование и FILE-only виртуальный опыт. Физический Pixel 6 не использовался; постоянная установка и запись UFS не разрешены. RAM-сборка остаётся UFS-off. Данные Android, ключи и сырые личные журналы не публикуются.
