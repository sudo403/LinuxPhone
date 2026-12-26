#!/usr/bin/python3
"""Manual snapshot. No device opening, timer, privileged actions or second sampler."""
from pathlib import Path
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

root = Path('/run/nura')
window = Gtk.Window(title='Nura Diagnostics')
window.connect('destroy', Gtk.main_quit)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=16)
window.add(box)
label = Gtk.Label(xalign=0, yalign=0, selectable=True, wrap=True, max_width_chars=31)
box.pack_start(label, True, True, 0)


def read(name):
    try:
        return (root / name).read_text()[:100].strip()
    except OSError:
        return 'нет данных'


def snapshot(*_):
    lines = ['GS101  ·  Снимок сеанса', 'Режим   ' + read('mode'),
             'Код проверки GPU   ' + read('ux/status')]
    data = read('thermal35').split()
    if len(data) == 5:
        lines.extend(f'{key}   {value}' for key, value in zip(
            ('Время, мкс', 'Уровень защиты', 'Маска причин', 'Ошибки CPUFreq', 'Темп'), data))
    else:
        lines.append('Нет сводки защиты')
    for node in sorted(Path('/sys/class/drm').glob('card[0-9]')):
        driver = node / 'device/driver'
        if driver.is_symlink():
            lines.append(f'{node.name}   {driver.resolve().name}')
    label.set_text('\n\n'.join(lines))


button = Gtk.Button(label='Обновить снимок')
button.connect('clicked', snapshot)
box.pack_end(button, False, False, 0)
snapshot()
window.show_all()
Gtk.main()
