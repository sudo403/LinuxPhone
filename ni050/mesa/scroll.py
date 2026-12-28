#!/usr/bin/python3
"""Одноразовая мишень для измерения жеста в GTK4. Чужие окна не наблюдаются."""
import json
import os
import signal
from pathlib import Path
import sys

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
from gi.repository import Gdk, Gio, GLib, Gtk

ux = Path('/run/nura/ux')
now = GLib.get_monotonic_time
marks = {}
paints = []


def mark(label):
    if marks:
        marks.setdefault(label, now())


def first_scroll(adjustment):
    if marks and 'scroll' not in marks:
        mark('scroll')
        # Phoc will match only a commit from this window's PID after this mark.
        with (ux/'tap').open('x') as f:
            print(marks['scroll'], file=f)


def painted(clock):
    if 'scroll' in marks:
        mark('paint')
        if len(paints) < 120:
            paints.append(now())


def touch(gesture, sequence, kind):
    device = gesture.get_device()
    if not device or device.get_source() != Gdk.InputSource.TOUCHSCREEN:
        return
    if kind == 'down' and not marks:
        marks['down'] = now()
        GLib.timeout_add(2500, report)
    else:
        mark(kind)


def report():
    result = {'delta_us': {name: t - marks['down'] for name, t in marks.items()}}
    try:
        _, raw, dispatch, send, callback, commit, submit, flip = map(int, (ux/'lat').read_text().split())
        if callback == marks.get('scroll') and 0 < send <= marks['down'] <= callback <= commit <= submit <= flip:
            result['delivery_us'] = marks['down'] - send
            if raw and raw <= dispatch <= send:
                result['libinput_us'] = dispatch - raw
                result['phoc_us'] = send - dispatch
            result['scroll_to_commit_us'] = commit - callback
            result['commit_to_kms_us'] = submit - commit
            result['kms_to_flip_callback_us'] = flip - submit
    except (OSError, ValueError):
        pass
    gaps = sorted(t - prev for prev, t in zip(paints, paints[1:]))
    if gaps:
        result.update(intervals=len(gaps), p50_us=gaps[(len(gaps)-1)//2],
                      p95_us=gaps[(len(gaps)*95-1)//100])
    print('NI050 gesture', json.dumps(result, sort_keys=True), flush=True)
    app.quit()
    return False


def activate(app):
    win = Gtk.ApplicationWindow(application=app, title='Прокрутка')
    win.set_default_size(340, 610)
    view = Gtk.ScrolledWindow()
    view.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    rows = Gtk.ListBox()
    win.set_child(view)
    view.set_child(rows)
    for i in range(80):
        row = Gtk.Label(label='Проведите вверх один раз' if i == 0 else f'Строка {i}', height_request=54)
        rows.append(row)
    rows.connect('row-activated', lambda *_: mark('click'))
    for widget in (rows, view):
        for gesture in widget.observe_controllers():
            if isinstance(gesture, Gtk.GestureClick):
                gesture.connect('cancel', lambda *_: mark('click_cancel'))
                gesture.connect('stopped', lambda *_: mark('click_stopped'))
            if isinstance(gesture, Gtk.GestureDrag):
                gesture.connect('sequence-state-changed', lambda g, seq, state:
                                mark('drag_claim') if state == Gtk.EventSequenceState.CLAIMED else None)
    # Observe recognition of the existing GTK drag without taking the sequence.
    for gesture in view.observe_controllers():
        if isinstance(gesture, Gtk.GestureDrag):
            for event, name in (('begin', 'down'), ('update', 'motion'),
                                ('cancel', 'drag_cancel'), ('end', 'up')):
                gesture.connect(event, touch, name)
            break
    else:
        print('NI050 missing GtkGestureDrag', flush=True)
    view.get_vadjustment().connect('value-changed', first_scroll)
    win.present()
    win.get_frame_clock().connect('after-paint', painted)
    print('NI050 scroll', win.get_renderer().__gtype__.name, win.get_display().__gtype__.name, flush=True)
    GLib.timeout_add_seconds(45, app.quit)


if __name__ == '__main__':
    if os.getuid() != 10000 or (ux/'tap').exists():
        raise SystemExit('Нужна свободная мишень сеанса lab')
    app = Gtk.Application(flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect('activate', activate)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, app.quit)
    with (ux/'test').open('x') as f:
        print(os.getpid(), file=f, flush=True)
    try:
        sys.exit(app.run(sys.argv))
    finally:
        (ux/'test').unlink(missing_ok=True)
        if 'scroll' in marks:
            (ux/'tap').unlink(missing_ok=True)
