"""Extract only the seven common BCM files from the pinned local factory image."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
from zipfile import ZipFile

here=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(here/'rescue'))
import factory


def prepare(p,out):
    os.umask(0o077)
    archive=p/'recovery'/factory.ARCHIVE
    factory.check(archive)
    manifest=p/'oriole-android-parts/manifest/packages/firmware-google-oriole-wlan.json'
    data=json.loads(manifest.read_bytes())
    expected={'fw_bcmdhd.bin','bcmdhd.cal','bcmdhd.cal_ROW','bcmdhd_clm.blob','bcmdhd_clm.blob_ROW'}
    if data['pkgver']!='20.101.91' or len(data['entries'])!=len(expected):
        raise ValueError('manifest')
    sys.path.insert(0,str(here/"wifi"))
    from install52 import extra
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        sparse=Path(tmp)/'vendor.sparse'
        raw=Path(tmp)/'vendor.ext4'
        with ZipFile(archive) as z, z.open(factory.IMAGE) as nested, ZipFile(nested) as img:
            with img.open('vendor.img') as source,sparse.open('xb') as dest:
                shutil.copyfileobj(source,dest,1024*1024)
        with sparse.open('rb') as f:
            if f.read(4)==bytes.fromhex('3aff26ed'):
                sp.run(['simg2img',sparse,raw],check=True)
            else:
                raw=sparse
        staged=Path(tmp)/'firmware'
        staged.mkdir()
        for item in data['entries']:
            name=Path(item['path']).name
            expected.remove(name)
            if item['copy']!='vendor:/firmware/'+name:
                raise ValueError('source')
            b=sp.run(['debugfs','-R','cat /firmware/'+name,raw],capture_output=True,check=True).stdout
            if not b or hashlib.sha256(b).hexdigest()!=item['sha256']:
                raise ValueError(name)
            (staged/name).write_bytes(b)
            print('PASS',name,len(b),item['sha256'])
        if expected or out.exists() or out.is_symlink():
            raise ValueError('incomplete or destination occupied')
        for name, expected_data in extra.items():
            value=sp.check_output(["debugfs","-R","cat /firmware/"+name,raw],stderr=sp.DEVNULL)
            if hashlib.sha256(value).hexdigest()!=expected_data: raise ValueError(name)
            (staged/name).write_bytes(value)
        staged.rename(out)


if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:]))
