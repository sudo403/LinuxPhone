"""Offline inspection only. Never execute scripts from the archive."""
from hashlib import file_digest
from pathlib import Path
import shutil
import sys
from zipfile import ZipFile

SHA = "3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8"
BUILD = "oriole-cp3a.261005.002.a2"
ARCHIVE = BUILD+"-factory-3213dfd8.zip"
BL = "slider-17.0-15681480"
RADIO = "g5123b-145971-260721-B-15910359"
IMAGE = BUILD+"/image-"+BUILD+".zip"


def check(path):
    if path.name!=ARCHIVE or path.is_symlink() or not path.is_file() or path.stat().st_size!=3759378442:
        raise ValueError("Нужен полный ZIP oriole A2")
    with path.open('rb') as src:
        if file_digest(src,'sha256').hexdigest()!=SHA:
            raise ValueError("SHA256 A2")
    with ZipFile(path) as z:
        for f in ['bootloader-oriole-'+BL+'.img','radio-oriole-'+RADIO.lower()+'.img',
                  'flash-all.sh','flash-base.sh','flash-all.bat']:
            if not z.getinfo(BUILD+'/'+f).file_size:
                raise ValueError(f)
        with z.open(IMAGE) as src, ZipFile(src) as inner:
            for f in ('boot vendor_boot dtbo vbmeta vbmeta_vendor vbmeta_system system '
                      'system_other system_ext super_empty vendor vendor_dlkm product '
                      'pvmfw abl bl1 bl2 bl31 gsa ldfw modem pbl tzsw').split():
                if not inner.getinfo(f+'.img').file_size:
                    raise ValueError(f)
            info=inner.read('android-info.txt').decode().splitlines()
            if not {'require version-baseband='+RADIO,'require version-bootloader='+BL,
                    'require board=slider|whitefin|oriole|raven'}<=set(info):
                raise ValueError("android-info")
            if not (inner.read('boot.img').startswith(b'ANDROID!') and
                    inner.read('vendor_boot.img').startswith(b'VNDRBOOT')):
                raise ValueError("boot magic")
            if not inner.read('fastboot-info.txt'):
                raise ValueError("fastboot-info")
    for name in ('fastboot','adb','unzip','sh'):
        if not shutil.which(name):
            raise ValueError('Нет программы '+name)
    print('PASS oriole A2 · полный SHA256, состав ZIP, модель, версии, инструменты. Прошивка не проверялась.')


if __name__=='__main__':
    check(Path(sys.argv[1]))
