"""Run a fixed offline libavb matrix. Models only A2-specific read semantics, never executes phone firmware."""
import os,struct,subprocess as sp,re,tempfile
from pathlib import Path
from safe.installer import digest,require,Stop
from safe.ram_preflight import VBMETA
from safe.first_probe import files
from pack import B,T,OLD,S,pins,pub
W=Path(os.environ['W'])
X='bl1 pbl bl2 abl bl31 tzsw gsa ldfw'.split()
def prepare(d):
    raw=(W/'bl.bin').read_bytes()
    require(digest(raw)=='d2394ebac2dc4bb53f949403087a4c29aa2065973e9de44336864d665b769895','FBPK')
    for name,sha in pins.items():require(digest((S/(name+'.img')).read_bytes())==sha,name)
    require(pub((S/'vbmeta.img').read_bytes())==(B/'a2-root.avbpubkey').read_bytes(),'A2 root')
    require(files(OLD)==14839808 and files(T,avb_probe=True)==67108864,'image sets')
    for path,options in [(T,{}),(T,{'second':True}),(OLD,{'avb_probe':True})]:
        try:files(path,**options)
        except Stop:continue
        raise RuntimeError('cross-kit acceptance')
    for i,name in enumerate(X):
        row=112+104*(5+i)
        require(raw[row+4:row+68].split(b'\0')[0].decode()==name,'FBPK entry')
        start,size=struct.unpack_from('<QQ',raw,row+80)
        (d/name).write_bytes(raw[start:start+size])
    abl=(d/'abl').read_bytes()
    require(digest(abl)=='119f76955aae765b6ac000d13502661397ed71ffa430d938b2c1481de136b4be','ABL')
    base=0xffff0000f87ff000
    def ptr(offset):return struct.unpack_from('<Q',abl,offset)[0]-base
    def cstr(pos):return abl[pos:pos+64].split(b'\0')[0].decode()
    require((ptr(0x13b3a0),ptr(0x1c5008),ptr(0x1cb300))==(0x172a8,0x16808,0xac71c),'callback table')
    require([cstr(i) for i in (0x1019f4,0x1087aa)]==['boot_a','boot_b'],'boot targets')
    require([cstr(ptr(0x13c000+i*8)) for i in range(8)]==X,'extra targets')
    print('A2 pins, ABL callback addresses, partition names and cross-kit rejection OK')
def run(d):
    ok='OK'
    invalid='ERROR_INVALID_METADATA'
    rejected='ERROR_PUBLIC_KEY_REJECTED'
    mismatch='ERROR_VERIFICATION'
    io='ERROR_IO'
    cases=[
        ('a2-all',S,S,'physical','bvdx','strict',ok,True),
        ('a2-chain',S,T,'physical','-','unlocked',ok,True),
        ('old-chain',OLD,T,'physical','-','unlocked',invalid,False),
        ('new-chain',T,T,'physical','-','unlocked',rejected,True),
        ('new-strict',T,T,'physical','-','strict',rejected,False),
        ('old-extras',OLD,T,'physical','x','unlocked',invalid,False),
        ('new-extras',T,T,'physical','x','unlocked',rejected,True),
        ('new-boot-hash',T,T,'physical','b','unlocked',rejected,True),
        ('new-stock-hashes',T,S,'physical','vd','unlocked',rejected,True),
        ('new-all-short',T,T,'actual','bvd','unlocked',mismatch,True)]
    for p in ('v','d'):
        cases += [(p+'-actual',S,T,'actual',p,'unlocked',mismatch,True),
                  (p+'-physical',S,T,'physical',p,'unlocked',io,False),
                  (p+'-strict',S,T,'actual',p,'strict',io,False)]
    results=[]
    for tag,boot,other,mode,req,policy,expected,have in cases:
        args=[B/'model',B/'a2-root.avbpubkey',S/'vbmeta.img',S/'vbmeta_system.img',S/'vbmeta_vendor.img',
              boot/'boot.img',other/'vendor_boot.img',other/('dtbo.img' if other==S else 'ram-overlays.img'),
              mode,req,policy,*[d/x for x in X]]
        out=sp.check_output(args,text=True,stderr=sp.STDOUT)
        results.append('=== '+tag+' ===\n'+out)
        found=re.search(r'^RESULT (\S+) data=(\w+)',out,re.M)
        require(found and found.groups()==(expected,'yes' if have else 'no'),tag+' '+out[-320:])
        require('trusted A2 root 1' in out and 'read boot_a offset=-64' in out,tag+' missing CHAIN')
        if not ('v' in req or 'd' in req):
            require(not re.search(r'read (vendor_boot_a|dtbo_a) ',out),tag+' unexpected read')
        if tag.startswith('a2-'):require('vbmeta digest '+VBMETA in out,'A2 digest')
        if 'x' in req and have:require(all('payload '+n+' ' in out for n in X),'extras')
        if have and boot==T:require('metadata boot' in out and 'rollback location 2' in out,'new chain')
        if tag=='new-boot-hash':require('payload boot 67108864' in out and 'Hash of data does not match' not in out,'hash validation')
        if tag.endswith('-strict') and req in ('v','d'):
            require(('n=32417792 ' if req=='v' else 'n=1860761 ') in out,'descriptor length')
        print(tag,mode,req,policy,*found.groups())
    (T/'checks/libavb-trace.log').write_text('\n'.join(results))
    print(len(cases),'cases passed')
with tempfile.TemporaryDirectory(dir=B) as tmp:
    prepare(Path(tmp))
    run(Path(tmp))
