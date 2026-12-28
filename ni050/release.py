"""Assemble local files only. Does not start a client or commit changes."""
from pathlib import Path
from hashlib import file_digest
import os
import shutil
import subprocess as sp
import sys
import tempfile

n=Path(__file__).resolve().parent
s=n.parent
w=s.parent
p=w.parents[1]
o=p/'outputs/oriole-interactive-05.2'
i=s/'oriole-safe-a2/lab/interactive'
os.umask(0o077)


def require(ok,why):
    if not ok:
        raise ValueError(why)


def sha(f):
    with f.open('rb') as src:
        return file_digest(src,'sha256').hexdigest()


def sums(folder):
    dest=folder/'SHA256SUMS'
    files=sorted(folder.rglob('*'))
    require(all(not f.is_symlink() for f in files),'symlink')
    dest.write_text(''.join(f'{sha(f)}  ./{f.relative_to(folder)}\n'
                            for f in files if f.is_file() and f!=dest))
    sp.run(['sha256sum','--strict','--quiet','-c',dest.name],cwd=folder,check=True)
    return sha(dest)


def portable():
    src=o/'rescue'
    kit=o/'recovery-kit'
    kit.mkdir()
    for name in ['ram-overlays.img','vendor_boot.img','boot.img','images.json','test-public.pem']:
        shutil.copy(src/name,kit)
    for name in ['factory.py','owner.py','README.md','nura-run']:
        shutil.copy(n/'rescue'/name,kit)
    shutil.copy(i/'70-nura-pixel6.rules',kit)
    (kit/'client.sha256').write_text((p/'outputs/oriole-interactive-04.4.1/checks/client.sha256').read_text().split()[0]+'\n')
    sums(kit)
    with tempfile.TemporaryDirectory(dir=w) as tmp:
        new=Path(tmp)/'portable copy'
        shutil.copytree(kit,new)
        for a in [['check'],['rescue','--dry-run']]:
            sp.run([new/'nura-run',*a],cwd='/',env={'PATH':'/usr/bin','HOME':tmp},check=True)
        with (new/'boot.img').open('r+b') as f:
            f.seek(8192)
            v=f.read(1)[0]
            f.seek(8192)
            f.write(bytes([v^1]))
        for cmd in [[new/'nura-run','rescue','--dry-run'],['avbtool','verify_image','--image',new/'boot.img','--key',new/'test-public.pem']]:
            r=sp.run(cmd,cwd=new,capture_output=True)
            require(r.returncode!=0,'corrupt accepted')
    print('PASS relocated standalone, corrupt boot refused by both SHA and AVB')


def desktop(profile='desktop'):
    src=Path((w/('passed-'+profile)).read_text().strip())
    require(src.parent.parent==w and src.name==('connectivity' if profile=='connectivity' else 'oriole-interactive-05.2'),'stage')
    out=o/profile
    shutil.copytree(src,out)
    shutil.copy(n/'nura-run',o)
    for name in ('boot.img','initramfs','Image','kernel.config','nura.sqfs','images.json','root03.digest'):
        require(sha(out/name)==sha(src/name),name)
    if profile=='connectivity':
        require(sha(out/'ram-overlays.img')==sha(p/'outputs/oriole-interactive-04.4.1/ram-overlays.img'),'overlay')
        return
    for name in ('Image','kernel.config','gs101-oriole.dtb','ram-overlays.img','vendor_boot.img'):
        require(sha(out/name)==sha(p/'outputs/oriole-interactive-04.4.1'/name),name)
    print('PASS Desktop image, DTB, vendor and overlay match NI-04.4.1')


def docs():
    for name in """README HANDOFF CHANGES KNOWN_ISSUES REPORT-052 PHYSICAL_TEST_PLAN
            STORAGE_AND_INSTALLATION UFS_BRINGUP PERSISTENT_SYSTEM WIFI_BRINGUP WIFI_PROVISIONING
            BLUETOOTH_BRINGUP AUDIO_BRINGUP GNSS CAMERAS MODEM VIDEO_DECODING POWER_MANAGEMENT
            BATTERY_HEALTH SENSORS USB_DEVELOPMENT USER_SECURITY REGRESSION_REPORT SOURCE_REFERENCES
            HARDWARE_SUPPORT_MATRIX HARDWARE_BLOCKERS GRAPHICS_AND_GESTURES LOCK_SCREEN BACK_GESTURE""".split():
        shutil.copy(n/'docs'/(name+'.md'),o)
    shutil.copy(n/'rescue/README.md',o/'RECOVERY.md')
    shutil.copy(n/'README.md',o/'BUILD.md')
    shutil.copy(n/'nura-run',o)
    for folder in ('desktop','connectivity'):
        shutil.copy(i/'ni04/RECOVERY.md',o/folder)


def finalize():
    sp.run([sys.executable,"-IB",n/"verify_release.py",o],check=True)
    require(not sp.check_output(['git','status','--porcelain'],cwd=s),'dirty')
    rev=sp.check_output(['git','rev-parse','HEAD'],cwd=s)
    for d in ('desktop','rescue','connectivity','storage-probe'):
        path=o/d
        (path/'REVISION').write_bytes(rev)
        h=sums(path)
        if d=='connectivity':
            (w/'CONNECTIVITY_SHA256').write_text(h+'\n')
        if d=='desktop':
            (w/'RELEASE_SHA256').write_text(h+'\n')
    (o/'REVISION').write_bytes(rev)
    print('NI-05.2 SHA256SUMS',sums(o))


if __name__=='__main__':
    {'portable':portable,'desktop':desktop,'connectivity':lambda:desktop('connectivity'),'docs':docs,'final':finalize}[sys.argv[1]]()
