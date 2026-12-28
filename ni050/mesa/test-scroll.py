"""Local GTK test on a virtual server; no touchscreen trace or key events."""
from pathlib import Path
import tempfile
import scroll


def activate(app):
    scroll.activate(app)
    scroll.marks['down'] = scroll.now()
    view = app.get_windows()[0].get_child()
    scroll.GLib.timeout_add(350, lambda: view.get_vadjustment().set_value(88))
    scroll.GLib.timeout_add(900, scroll.report)


with tempfile.TemporaryDirectory() as tmp:
    scroll.ux = Path(tmp)
    scroll.app = scroll.Gtk.Application(flags=scroll.Gio.ApplicationFlags.NON_UNIQUE)
    scroll.app.connect('activate', activate)
    scroll.GLib.timeout_add(2600, scroll.app.quit)
    scroll.app.run([])
    assert int((scroll.ux/'tap').read_text()) == scroll.marks['scroll'] <= scroll.marks['paint']
