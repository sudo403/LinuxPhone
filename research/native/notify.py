#!/usr/bin/python3
"""Session feedback only. Critical policy and logging live outside the session."""
from pathlib import Path
from gi.repository import Gio, GLib

path = Path('/run/nura/thermal35')
messages = ('', 'Снижение нагрузки', 'Ограничение производительности',
            'Критическая температура или датчики')
last = None


def changed(*_):
    global last
    try:
        level = int(path.read_text().split()[1])
    except (OSError, ValueError, IndexError):
        return
    if level == last or not 0 <= level < len(messages):
        return
    last = level
    if level:
        Gio.Subprocess.new(['notify-send', '-u', 'critical' if level == 3 else 'normal',
                            'Nura · температура', messages[level]], Gio.SubprocessFlags.NONE)


watch = Gio.File.new_for_path(str(path)).monitor_file(Gio.FileMonitorFlags.NONE, None)
watch.connect('changed', changed)
changed()
GLib.MainLoop().run()
