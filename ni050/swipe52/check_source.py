"""Validate Phosh sources and ARM64 UI against the local Nura package set."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET

here=Path(__file__).resolve().parent
project=here.parents[4]
recipe=project/'pmaports/extra-repos/systemd/phosh/APKBUILD'
repo=project/'work/build2/repo/systemd/aarch64'
lock=here.parents[1]/'oriole-safe-a2/lab/provision/rootfs.lock'


def verify(ok,key):
    if not ok:
        raise ValueError(key)


def inspect_sources(archive,dest):
    if dest.exists():
        raise ValueError('empty new directory required')
    verify(hashlib.sha256(recipe.read_bytes()).hexdigest()=='078857aced6c77bfa4a2f665094099a8bc8ce24fbb30669453623497e16f07d4','APKBUILD')
    for filename in ('firefox-esr.patch','oo7.patch'):
        checksum=hashlib.sha512((recipe.parent/filename).read_bytes()).hexdigest()
        verify(checksum+'  '+filename in recipe.read_text(),'packaging patch')
    checksum=hashlib.sha512(archive.read_bytes()).hexdigest()
    verify(checksum+'  phosh-0.59.0.tar.xz' in recipe.read_text(),'archive')
    root='phosh-0.59.0/'
    with tarfile.open(archive,'r:xz') as source:
        original=source.extractfile(root+'src/lockscreen.c').read()
        ui=source.extractfile(root+'src/ui/lockscreen.ui').read()
        meson=source.extractfile(root+'src/meson.build').read()
    verify(b'link_with: phosh_lib.get_static_lib()' in meson,'static shell')
    dest.mkdir(mode=0o700)
    dest=dest.resolve()
    with tempfile.TemporaryDirectory(dir=dest) as folder:
        for pkg,member in [('libphosh','usr/lib/libphosh-0.45.so.0'),('phosh','usr/libexec/phosh')]:
            path=repo/(pkg+'-99990.59.0-r3.apk')
            record,=[item for item in json.loads(lock.read_text()) if item['name']==pkg]
            verify(hashlib.sha256(path.read_bytes()).hexdigest()==record['sha256'],pkg)
            with tarfile.open(path,'r:gz',ignore_zeros=True) as package:
                binary=Path(folder)/pkg
                binary.write_bytes(package.extractfile(member).read())
            embedded=sp.check_output(['gresource','extract',binary,'/mobi/phosh/ui/lockscreen.ui'])
            verify(ET.canonicalize(ui,strip_text=True)==ET.canonicalize(embedded,strip_text=True),'template')
            if pkg=='phosh':
                verify('libphosh-' not in sp.check_output(['readelf','-d',binary],text=True),'static linkage')
    file=dest/'src/lockscreen.c'
    file.parent.mkdir()
    file.write_bytes(original)
    patch=here/'free-space.patch'
    updated=sp.check_output(['patch','-s','-p1','--fuzz=0','--batch','-i',patch,'-o','-'],cwd=dest)
    file.write_bytes(updated)
    text=file.read_text()
    addition=text[text.index('/* Nura NI-05.2'):text.index('static gboolean\nfinish_shake_entry')]
    verify('show_unlock_page (self);' in addition,'page request')
    for forbidden in ['g_signal_emit','entry_pin','unlock_submit','phosh_auth','g_settings_','require_unlock =']:
        verify(forbidden not in addition,'unexpected credential operation')
    (dest/'gesture.c.inc').write_text(addition.rstrip()+'\n')
    print('PASS Phosh 99990.59.0-r3, both embedded GTK templates, static linkage, source patch')


if __name__=='__main__':
    inspect_sources(*map(Path,sys.argv[1:]))
