"""Preseed only the standard Large cache for images referenced by stock GNOME XML."""
from pathlib import Path
from PIL import Image, PngImagePlugin
import hashlib, io, subprocess, sys
import xml.etree.ElementTree as ET

def build(root):
    # desktop/tree.py makes home/lab files owned by the session uid.
    cache=root/'home/lab/.cache/thumbnails/large'
    for p in (cache.parent.parent, cache.parent, cache):
        if p.is_symlink(): raise ValueError(p)
        p.mkdir(mode=0o700,exist_ok=True)
        p.chmod(0o700)
    images=set()
    for xml in sorted((root/'usr/share/gnome-background-properties').glob('*.xml')):
        for item in ET.parse(xml).iter():
            if item.tag not in ('filename','filename-dark') or not item.text: continue
            src=root/item.text.lstrip('/')
            if not src.resolve().is_relative_to(root/'usr/share') or not src.is_file(): continue
            candidates=[src]
            if src.suffix.lower()=='.xml':
                # The Phosh entries are sized slideshows. Cache individual
                # file URIs, retaining GNOME's own size selection at runtime.
                candidates=[root/e.text.strip().lstrip('/') for e in ET.parse(src).iter('size') if e.text]
            for f in candidates:
                if f.suffix.lower() not in ('.png','.jpg','.svg','.jxl'): continue
                if not f.resolve().is_relative_to(root/'usr/share') or not f.is_file():
                    raise ValueError(f)
                images.add(f)
    for src in sorted(images):
        uri=Path('/',src.relative_to(root)).as_uri()
        dest=cache/(hashlib.md5(uri.encode(),usedforsecurity=False).hexdigest()+'.png')
        raw=subprocess.check_output(['magick','-limit','thread','2',str(src),'-auto-orient',
                                     '-thumbnail','256x256>','-strip','png:-'],timeout=45)
        info=PngImagePlugin.PngInfo()
        for k,v in [('URI',uri),('MTime','1700000000'),('Size',str(src.stat().st_size))]:
            info.add_text('Thumb::'+k,v)
        with Image.open(io.BytesIO(raw)) as image, dest.open('xb') as stream:
            image.convert('RGBA').save(stream,format='PNG',pnginfo=info)
        dest.chmod(0o600)
        with Image.open(dest) as check:
            assert max(check.size)<=256 and check.info['Thumb::URI']==uri
            check.verify()
    print('GNOME Large',len(images))
    assert len(images)>=5

if __name__=='__main__':
    build(Path(sys.argv[1]).resolve())
