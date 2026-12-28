"""Install in a fresh NI-04.4.1 desktop staging root. Never change the build inputs."""
from pathlib import Path
import re
import shutil
import subprocess
import sys

APPS = {
    "org.gnome.Settings": "gnome-control-center",
    "mobi.phosh.MobileSettings": "phosh-mobile-settings",
    "org.gnome.Nautilus": "nautilus",
    "org.gnome.Loupe": "loupe",
    "org.gnome.SystemMonitor": "gnome-system-monitor",
}


def install(root, work):
    root = Path(root).resolve(strict=True)
    work = Path(work).resolve(strict=True)
    dst = root / 'opt/ni05-mesa'
    if root == Path('/') or dst.exists() or dst.is_symlink() or dst.resolve().parent != root/'opt':
        raise ValueError("expected a fresh staging root")
    package = work/'overlay'
    expected = {'run', 'scroll.py', 'probe', 'app.so', 'lib/libEGL.so.1', 'lib/libgbm.so.1',
                'lib/libGLESv2.so.2', 'lib/libnura050-26.3.2.so', 'lib/gbm/dri_gbm.so'}
    entries = list(package.rglob('*'))
    if (package.is_symlink() or any(p.is_symlink() for p in entries) or
            {str(p.relative_to(package)) for p in entries if not p.is_dir()} != expected or
            any(not (package/name).is_file() for name in expected)):
        raise ValueError('unexpected package layout')
    hashes = (work/'overlay.sha256').read_text().splitlines()
    if len(hashes) != len(expected) or {line[66:] for line in hashes} != expected:
        raise ValueError('unexpected manifest layout')
    subprocess.run(['sha256sum', '--quiet', '-c', str(work/'overlay.sha256')],
                   cwd=work/'overlay', check=True)
    edits = {}
    for name, exe in APPS.items():
        for path in (root/'usr/share/applications'/(name+'.desktop'),
                     root/'usr/share/dbus-1/services'/(name+'.service')):
            if path.resolve(strict=True) != path:
                raise ValueError(path)
            prefix = 'Exec=/usr/bin/env LD_PRELOAD=/usr/lib/ni44-app.so /usr/bin/'
            edits[path], count = re.subn('^'+re.escape(prefix+exe)+r'(?= |$)',
                    'Exec=/opt/ni05-mesa/run /usr/bin/'+exe, path.read_text(), flags=re.M)
            if not count or 'ni44-app.so' in edits[path]:
                raise ValueError(path)
    # Panel launchers and FileManager1 may create the primary GApplication
    # process before its canonical desktop entry runs.
    for folder, suffix in (('applications', 'desktop'), ('dbus-1/services', 'service')):
        for path in sorted((root/'usr/share'/folder).glob('*.'+suffix)):
            if path in edits or path.is_symlink():
                continue
            data, count = re.subn(r'^Exec=(?:/usr/bin/)?(' + '|'.join(APPS.values()) + r')(?= |$)',
                                  r'Exec=/opt/ni05-mesa/run /usr/bin/\1', path.read_text(), flags=re.M)
            if count:
                edits[path] = data
    shutil.copytree(work/'overlay', dst)
    for path, text in edits.items():
        path.write_text(text)
    print(f"NI050 client Mesa staged for five applications via {len(edits)} entry points")


if __name__ == '__main__':
    install(*sys.argv[1:])
