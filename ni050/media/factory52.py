"""Read stock codec declarations from a verified local archive. No blob exports."""
from pathlib import Path
from zipfile import ZipFile
import hashlib,json,os,re,shutil,subprocess as sp,sys,tempfile
from xml.etree import ElementTree as xml
n=Path(__file__).resolve().parents[1]
p=n.parents[3]
sys.path.insert(0,str(n/'rescue'))
import factory
os.umask(0o077)
archive=p/'recovery'/factory.ARCHIVE
import contextlib
with contextlib.redirect_stdout(sys.stderr):factory.check(archive)
result={'vendor':{},'codec_xml':{},'declared':{}}
with tempfile.TemporaryDirectory(dir=n.parents[1]) as tmp:
    f=Path(tmp)/'vendor.img'
    with ZipFile(archive) as z,z.open(factory.IMAGE) as nested,ZipFile(nested) as img:
        with img.open('vendor.img') as src,f.open('xb') as dst:
            shutil.copyfileobj(src,dst,1<<20)
    with f.open('rb') as fp:sparse=fp.read(4)==bytes.fromhex('3aff26ed')
    if sparse:
        raw=f.with_suffix('.ext4')
        sp.run(['simg2img',f,raw],check=True)
        f=raw
    def debug(op):
        return sp.check_output(['debugfs','-R',op,f],stderr=sp.DEVNULL)
    for sub in ('etc','firmware','firmware/mfc'):
        names=debug('ls -p /'+sub).decode().splitlines()
        for row in names:
            parts=row.split('/')
            if len(parts)<7:continue
            name=parts[5]
            if not re.fullmatch('[A-Za-z0-9_.-]+',name):continue
            target='/'+sub+'/'+name
            if sub.startswith('firmware') and re.search('mfc|av1|bigo',name,re.I):
                data=debug('cat '+target)
                if data:result['vendor'][target]=[len(data),hashlib.sha256(data).hexdigest()]
            if sub=='etc' and name.startswith('media_codecs') and name.endswith('.xml'):
                data=debug('cat '+target)
                result['codec_xml'][name]=hashlib.sha256(data).hexdigest()
                for decoder in xml.fromstring(data).iter('Decoders'):
                    for tag in decoder.findall('MediaCodec'):
                        mime=tag.get('type','')
                        if mime in ('video/avc','video/hevc','video/x-vnd.on2.vp9','video/av01'):
                            names=result['declared'].setdefault(mime,[])
                            if tag.get('name') not in names:names.append(tag.get('name'))
    assert result['codec_xml']
print(json.dumps(result,indent=2))
