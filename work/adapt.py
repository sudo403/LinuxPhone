from pathlib import Path
import json,hashlib
a,b=[json.load(open('../A'+i+'.json')) for i in '12']
assert a['elf']==b['elf'] and a['refs']==b['refs'] and a['items'].keys()==b['items'].keys()
changes=[k for k in a['items'] if a['items'][k]!=b['items'][k]]
assert set(changes)&set(a['refs'])=={'vendor:/build.prop','vendor:/firmware/cs40l20.bin'}
for k in ('vendor:','vendor_dlkm:','camera:','runtime:','tethering:','vendor:/etc/vintf','vendor:/firmware','vendor_dlkm:/lib/modules'):
 print(k,len([i for i in a['items'] if i.startswith(k)]),len([i for i in changes if i.startswith(k)]))
flags,flags2=[json.load(open('../A'+i+'-build_flags.json'))['flags'] for i in '12']
print(type(flags),len(flags))
if type(flags)==dict:print([k for k in flags if flags[k]!=flags2.get(k)][:20])
else:print([(x,y) for x,y in zip(flags,flags2) if x!=y][:2])
delta={n:[a['items'][n],b['items'][n]] for n in changes}
Path('evidence/changes.json').write_text(json.dumps(delta,sort_keys=True,indent=2)+'\n')
for i,x in enumerate([a,b],1):
 Path('evidence/A%d-index.json'%i).write_text(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n')
d=Path('components/oriole-android-parts')
m=d/'manifest/factory.json'
s=json.loads(m.read_text())
s['build']='CP3A.261005.002.A2'
s['date']='2026-10-23'
s['sources']['vendor_dlkm']={'image':'vendor_dlkm.img'}
s['factory_zip'].update(name='oriole-cp3a.261005.002.a2-factory-3213dfd8.zip',size=3759378442,sha256='3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8')
s['image_zip'].update(name='image-oriole-cp3a.261005.002.a2.zip',size=3713382368,sha256='3b8049c1a0376f3b93ee8cd7293e994adadd579d01bfeeb6165a9f084fea297c',member='oriole-cp3a.261005.002.a2/image-oriole-cp3a.261005.002.a2.zip')
m.write_text(json.dumps(s,indent=2)+'\n')
for n,old,new in [('firmware-google-oriole-haptics','6f113dbb464595d7cbd97c6f1610c74eb461d0c488a619f70f906c667271d9ee',b['items']['vendor:/firmware/cs40l20.bin'][0]),('oriole-modem-android','94520569b6e1cb31195c36beeeb29f810bd5ab8938011aeba105c2a0f8f60f27','309c9a6ba375410cfde9d9c85b20b61f7f8c4e7bb71e6b0a56e03c8293296144')]:
 p=d/('manifest/packages/'+n+'.json')
 assert old in p.read_text()
 p.write_text(p.read_text().replace(old,new).replace('"pkgrel": 0','"pkgrel": 2').replace('"pkgrel": 1','"pkgrel": 2'))
p=d/'oriole_android_parts/factory.py'
s=p.read_text().replace('log=print, check=True','log=print')
s=s[:s.index('        size = os.path')] + '''        r = FileReader(path)
        def verify(reader, spec):
            if reader.size != spec['size']:
                raise FactoryError('unexpected size')
            h = hashlib.sha256()
            for offset in range(0, reader.size, 8 << 20):
                h.update(reader.pread(offset, 8 << 20))
            if h.hexdigest() != spec['sha256']:
                raise FactoryError('unexpected digest')
        if r.size == outer['size']:
            verify(r, outer)
            container = Zip(r)
            if container.names().count(inner['member']) != 1:
                raise FactoryError('ambiguous or missing inner zip')
            r = container.member(inner['member'])
        verify(r, inner)
        z = Zip(r)
        if len(z.names()) != len(set(z.names())):
            raise FactoryError('duplicate member')
''' +s[s.index('        self.zip = z'):]
p.write_text(s)
p=d/'oriole_android_parts/cli.py'
s=p.read_text().replace(', check=not a.skip_factory_check','').replace('CP3A.261005.002.A1','CP3A.261005.002.A2')
s=s[:s.index("    b.add_argument('--skip-factory-check")] + s[s.index('    a = p.parse_args'):]
p.write_text(s)
