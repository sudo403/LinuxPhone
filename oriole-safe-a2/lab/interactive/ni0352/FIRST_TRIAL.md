# Первое испытание владельцем

Телефон самостоятельно не использовался. Подготовка:

```sh
cd ~/Apps/LinuxPhone/outputs/oriole-interactive-03.5.2
sha256sum --strict -c SHA256SUMS
./nura-run check
./nura-run prepare
./nura-run boot --power-probe
```

Одна временная загрузка, штатные подтверждения identity/AVB/baseline/PIN,
автоматический ADB→Fastboot и проверка Android после возврата сохранены.
Не записывать PIN и идентификаторы. При отказе не повторять загрузки сериями.

После18s наблюдения должен быть штатный возврат и проверенный Android:

```sh
./nura-run diagnose
./nura-run eligibility
```

Требуются три валидные policy, schedutil, подтверждённые final caps без pending,
свежие датчики, >=15s доставленных данных, отсутствие errors/thermal emergency,
status0, normal return, совпадение build/revision/device. Один только Android
verified не означает PASS. До этого GPU modes закрыты.

После принятого Power Probe владелец отдельно запускает --gpu-probe; только
после анализа/допуска отдельно --gpu-display-probe, затем --desktop-gpu-offline.
Не объединять команды в цепочку физических загрузок.
