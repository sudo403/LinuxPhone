from safe.compare import *
from oriole_android_parts.zipread import FileReader,Zip
from oriole_android_parts.ext4 import Ext4
path,build=sys.argv[1:3]
spec=json.load(open('evidence/A1.json'))
spec['sources']['vendor_dlkm']={'image':'vendor_dlkm.img'}
if build=='A1':
 assert 'stream verified' in Path('../cache.info').read_text()
else:
 assert digest(Path('evidence/A1.json').read_bytes())
 with open(path,'rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()=='3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8'
f=Factory.__new__(Factory)
f.ident=spec
f.log=lambda s:print(s,flush=True)
f._images,f._sources={},{}
z=Zip(FileReader(path))
f.zip=Zip(z.member(next(n for n in z.names() if '/image-oriole-' in n)))
save(profile(f),'../'+build+'.json')
