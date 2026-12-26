# Проверки NI-03.8

Все запуски выполнены без телефона. Журналы VM, ключи тестового TLS, временные образы и сырые события не публикуются.

|Проверка|Результат|Граница|
|---|---|---|
|Регрессии 03.6.1 и Native|PASS_REGRESSION361, 88 unittest в объединённой группе, отдельные прогоны Python и C, ASan/UBSan, статическая ARM64 компиляция и qemu-aarch64 test352|mock sysfs и USB PTY|
|Часы и QoS|25 сценариев, 1000 циклов, воспроизведены исторические 5 отказов PENDING и исправленная арифметика X036|нет вывода о реальном QoS в новом режиме|
|Совместные работники|20 с watch35/observe341/ACM, 20 из 20 flight, потеря 0. Проверены exit, SIGTERM и SIGKILL, границы, отсутствие датчиков, обрыв и timeout|процессный тест, без TMU|
|test_qualification.py|12 тестовых методов, включая все A–H, неправильные единицы, задержку, разрыв, повтор, одновременный нагрев, нехватку RAM, USB, PPD, конфликт владельцев, таймаут и старое поколение, отсутствие EM, cooling, GPU, IRQ|пакеты синтетические. Нехватка RAM моделируется полем, без реального OOM|
|GLES2|llvmpipe, 60 кадров и досрочная остановка, clang ASan/UBSan|leak detection для отдельного Mesa-теста выключен, не Mali|
|ARM64 QEMU system|исходная Native и два запуска Shadow завершились с orderly poweroff. SHADOW38_PASS, NET37_PASS, DIAG_KILL_OK, PHOSH_KILL_OK, KILL_OK для UPower и NetworkManager, MOCK_ALIVE37|реальный пользовательский стек, синтетический heartbeat. Не подтверждает работу физического supervisor|
|Финальный гость|непривилегированный сбор метаданных, 41 ожидаемое замечание, включая отсутствие Big и GPU, отказ Shadow SIGKILL, PPD restart|наличие сообщений о перезапуске и продолжающегося heartbeat не гарантирует восстановление всех служб|
|HTML и поток|проверены данные 18 опытов и 126 комбинаций зоны с опытом в Node, ранее записанные события прочитаны через bwrap|тест DOM с заглушками, не тест визуальной точности в браузере|

Воспроизведение из research/ni038 на этой станции

```sh
set -eu
p=$HOME/Apps/LinuxPhone
w=$p/work/ni038
python3 -B test_qualification.py
node check-html.js
sed 's/ni037n/ni038/g' ../native/checks.sh > "$w/checks.sh"
bash "$w/checks.sh"
clang -O1 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -DHOST_MESA_TEST gles38.c -lEGL -lGLESv2 -o "$w/gles"
ASAN_OPTIONS=detect_leaks=0 "$w/gles"
python3 -Bu ../native/run.py native --bundle --qualification baseline
python3 -Bu ../native/run.py native --bundle --qualification shadow
```

Для bwrap нужны локальные пространства имён. Первый старт базовой VM в ограниченной среде заблокировал создание сетевого namespace, LeakSanitizer отдельно столкнулся с ограничением ptrace. Полные повторы прошли вне внешнего sandbox с сохранением собственной изоляции QEMU. Не запускать команды с телефоном. Нужны имеющиеся в проекте каталоги hostdb, qmods, NDK, фикстуры и пакеты. Комплект не автономный дистрибутив для другой станции.
