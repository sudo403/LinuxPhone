from pathlib import Path
import hashlib,json,os,struct,sys,re
sys.path.insert(0,'../fork')
from safe.compare import PARTS,Factory
from safe.recovery import check_reference
P=Path(os.environ['P'])
spec=json.loads((PARTS/'manifest/factory.json').read_text())
f=Factory(P/'recovery'/spec['factory_zip']['name'],spec)
check_reference(f.zip,json.loads(Path('../fork/evidence/stock.json').read_text()))
root=Path('stock')
root.mkdir(exist_ok=True)
for k in ['boot','vendor_boot','dtbo']:
 b=f.zip.read(k+'.img')
 if k=='boot':
    print(k,struct.unpack_from('<5I',b,8),b[44:1580].rstrip(b'\0')[:200],b[4096:4104])
 if k=='vendor_boot':
    version,pg,kaddr,rdaddr,n=struct.unpack_from('<5I',b,8)
    size,dtb,addr,tab,nr,stride,bc=struct.unpack_from('<IIQIIII',b,2096)
    print(k,version,pg,hex(kaddr),hex(rdaddr),hex(addr),hex(struct.unpack_from('<I',b,2076)[0]),size,dtb,tab,nr,stride,bc)
    print(b[28:2076].rstrip(b'\0')[:300])
    al=lambda s:(s+pg-1)//pg*pg
    i=al(size)+al(n)
    j=i+al(dtb)
    print('vendor fragments',[(struct.unpack_from('<3I',b,j+c*stride),b[j+c*stride+12:j+c*stride+44].rstrip(b'\0')) for c in range(nr)])
    print('config',b[j+al(tab):j+al(tab)+bc])
    x=i;t=0
    while x<i+dtb:
        magic,length=struct.unpack_from('>II',b,x)
        assert magic==0xd00dfeed and 0<length<=i+dtb-x
        (root/f'stock-{t}.dtb').write_bytes(b[x:x+length])
        x+=length;t+=1
    print('dtbs',t)
 if k=='dtbo':
    magic,total,header,stride,count,offset,pagesize,version=struct.unpack_from('>8I',b)
    assert magic==0xd7b7ab1e and 0<total<=len(b) and header==stride==offset==32 and count==18
    for i in range(count):
        size,start,id,rev,*_=struct.unpack_from('>8I',b,offset+i*stride)
        assert start>=offset+count*stride and start+size<=total
        magic,length=struct.unpack_from('>II',b,start)
        assert magic==0xd00dfeed and size==length
        (root/f'overlay-{i}.dtbo').write_bytes(b[start:start+size])
        print('overlay',i,start,size,hex(id),hex(rev))
f.close()
