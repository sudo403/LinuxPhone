# Codex CLI на Nura edge

[OpenAI публикует Linux ARM64 musl](https://github.com/openai/codex#installing-and-running-codex-cli) в архиве codex-aarch64-unknown-linux-musl.tar.gz. Нативный вариант не требует Node.js. В Nura уже есть musl 1.2.6, терминал и bwrap. Для обновлений с npm понадобятся отдельные пакеты nodejs и npm. Документация [Codex CLI](https://developers.openai.com/codex/cli/) и [Linux sandbox](https://developers.openai.com/codex/concepts/sandboxing/).

Устанавливать после отдельной проверки доступа через USB. В сеансе lab проверить uname -m, apk policy bubblewrap и bwrap --version. На странице [релизов](https://github.com/openai/codex/releases) выбрать официальную стабильную версию Linux aarch64 musl, проверить опубликованный дайджест, сохранить архив в домашний каталог. При отсутствии проверяемого дайджеста не исполнять файл.

~~~sh
mkdir -p "$HOME/.local/bin"
tar -xzf codex-aarch64-unknown-linux-musl.tar.gz codex-aarch64-unknown-linux-musl
install -m755 codex-aarch64-unknown-linux-musl "$HOME/.local/bin/codex"
export PATH="$HOME/.local/bin:$PATH"
codex --version
~~~

Альтернативная установка в пользовательский каталог после проверки доступности пакетов.

~~~sh
sudo apk add nodejs npm
npm install -g --prefix "$HOME/.local" @openai/codex
~~~

Запуск только пользователем lab. USER_NS, NET_NS, SECCOMP_FILTER и Landlock присутствуют в ядре. Проверить в пустом проекте запуск песочницы и ограничения записи. При ошибке остановиться, не отключать изоляцию. При желании владелец выбирает вход с собственным аккаунтом ChatGPT, если доступен для его плана. Не переносить ~/.codex, ключи или токены. Данные сеанса в RAM исчезнут при перезагрузке. В выпуск не включены Codex, Node.js и npm. Проверен только вывод версии CLI без входа в аккаунт.

## Проверенный необязательный пакет

В work/ni03/codex-0.180.0-linux-arm64.tgz сохранён официальный npm-архив @openai/codex с суффиксом linux-arm64. [Метаданные и контрольная сумма](https://registry.npmjs.org/@openai%2fcodex/0.180.0-linux-arm64). Скрипт codex03.sh проверяет SHA-512 архива и вызывает только --version с пустым HOME в изолированном окружении QEMU user. Получено codex-cli 0.180.0. ELF статический AArch64. SHA-256 исполняемого файла d18547f82cd1c96d6610efd397cf313a64da3803bc2ee037fe20002ff65d624e.

После отдельной успешной сетевой пробы владелец может передать архив без Node.js. На ноутбуке из каталога выпуска.

~~~bash
./nura-run push "$HOME/Apps/LinuxPhone/work/ni03/codex-0.180.0-linux-arm64.tgz"
~~~

Из домашнего каталога lab в Nura работать с переданным файлом в домашнем каталоге. Сначала сверить архив по SHA-512 из codex03.sh. Распаковка занимает около 416 МиБ сверх размера архива. Сначала проверить df -h и free -m.

~~~bash
mkdir -p "$HOME/opt"
tar -xzf codex-0.180.0-linux-arm64.tgz -C "$HOME/opt"
export PATH="$HOME/opt/package/vendor/aarch64-unknown-linux-musl/bin:$PATH"
codex --version
~~~

После выхода из Live установка исчезнет. Работа интерактивной сессии, вспомогательных ресурсов и ограничений внутри Codex в полном окружении Nura пока не проверялась.
