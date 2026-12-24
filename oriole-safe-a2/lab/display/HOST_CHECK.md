# Сохранённые наблюдения и разбор USB

Данные ND45-A2 принадлежат владельцу. В них могут оказаться серийный номер, фактическая командная строка, адреса ядра и идентификатор каждой загрузки. Никакой автоматической отправки этих данных нет. Держать каталог с umask 077. Не исполнять текст из журналов как команды.

В FIRST_TRIAL.md сборщик запускается отдельным пользователем через host-log.sh. Только journalctl получает права root. Вывод в events.jsonl состоит из полученных порций данных. Запись phone не обязана соответствовать одной строке. Сопоставлять сообщения по boot_id и последовательности beat внутри одной сессии. Для первичного анализа после остановки монитора выполнить в том же терминале с переменными C и R

```bash
python3 "$C/timing.py" "$R"
python3 "$C/usb_summary.py" "$R"
```

Если монитор разделил сессии, выбрать один events.jsonl. Для самого важного случая с реконнектом и несколькими boot_id команда ниже не объединяет и не меняет оригиналы. Все пути вводить как локальные доверенные пути.

```bash
read -r -p 'Один каталог с events.jsonl> ' session
test -f "$session/events.jsonl"
one=$(mktemp -d "$R/analysis.XXXXXXXX")
mkdir "$one/single"
cp "$session/events.jsonl" "$one/single/"
python3 "$C/usb_summary.py" "$one"
```

Нужны три разных возрастающих beat с одним boot_id и растущим uptime. Нулевой код usb_summary относится только к сообщениям PID 1. Полноту журнала проверять отдельно по available, observed_extent, capture_errno, bad_frames и пропускам в phone-kmsg.txt. Полный приём выбранного диапазона ещё не означает наличие всех сообщений с включения питания. CLOCK_MONOTONIC ноутбука и телефона не синхронизированы.

Читать последние STATUS и снимки атрибутов можно так. JSON-экранирование оставлено для безопасного просмотра управляющих символов.

```bash
python3 - "$R" <<'PY'
import json, sys
from pathlib import Path
for file in sorted(Path(sys.argv[1]).glob('*/events.jsonl')):
    buf=''
    print(file.name)
    for raw in file.open('rb'):
        if not raw.endswith(b'\n'):
            continue
        r=json.loads(raw)
        if r['source']!='phone':
            if r['source']=='event' and r['text'].startswith(('connected ','disconnected ')):
                buf=''
            continue
        lines=(buf+r['text']).split('\n')
        buf=lines.pop()[-8192:]
        for line in lines:
            if line.startswith(('ORIOLE STATUS ', 'ORIOLE RENDER ', 'ORIOLE RAM ONLY ', 'BUS ', 'CLASS ', 'ATTR ')):
                print(json.dumps(line,ensure_ascii=True))
PY
```

Номер ttyACM может смениться. Новый номер сам по себе не доказывает reset. Сравнивать привязку к порту, идентификатор загрузки, события udev и отметки видео. Если телефон вернулся в Android без появления ACM, не считать отсутствие файлов kmsg подтверждением сбоя ядра.
