"""Build a temporary, additive Oriole-only overlay table. Only regular local inputs."""
import os, re, struct, subprocess
from pathlib import Path
from safe.lab_dt import fdt, validate_dts, IDS, unpack
from safe.installer import require, digest

P,W,K,O = [Path(os.environ[s]) for s in ('P','W','K','O')]
base = K/'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb'
tools = K/'scripts/dtc'
dtc = tools/'dtc'
apply = tools/'fdtoverlay'
stock = P/'work/ram-review'
def checked(name, sha):
    b = (stock/name).read_bytes()
    require(digest(b) == sha, 'stock '+name)
    return b

def text(b):
    return subprocess.check_output([dtc,'-qqq','-I','dtb','-O','dts'],input=b).decode()
def props(s,key):
    tail = s.split('\n\t'+key+' {\n')
    if len(tail)==1:
        return set()
    return set(re.findall(r'(?m)^\s*([a-zA-Z0-9_]+) = ',tail[1].split('\n\t};',1)[0]))

def patch(src,overlay,ok):
    p=subprocess.run([apply,'-i',src,'-o','-','-'],input=overlay,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    require((p.returncode == 0) == ok,'unexpected merge '+str(src)+' '+str(p.stderr[:120]))
    return p.stdout

def generate():
    data=base.read_bytes()
    require(digest(data)=='52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8','base pin')
    orig=text(data)
    validate_dts(orig)
    require('role-switch-default-mode = "peripheral";' in orig and 'google,gs101-dwusb3' in orig,'UDC')
    raw=checked('dtbo.img','b4db0796bf326673bb6dda5a1316931b598ad39e22364be33bb3222dd29ac8c9')
    stock_overlays=unpack(raw[:struct.unpack_from('>I',raw,4)[0]])
    vb=checked('vendor_boot.img','231ee5b70b711bc4a56df1820badb256785a68ea1b2557d7499ad414dae252c3')
    size=struct.unpack_from('<I',vb,24)[0]
    n=struct.unpack_from('<I',vb,2100)[0]
    pos=4096+((size+2047)//2048)*2048
    dt=vb[pos:pos+n]
    for i in range(2):
        src=P/f'work/build2/stock/stock-{i}.dtb'
        b=src.read_bytes()
        require(dt.startswith(b),'stock reference')
        dt=dt[len(b):]
        for overlay in stock_overlays:
            fdt(patch(src,overlay,True))
    require(not dt,'stock trailing')
    print('A2 stock 2 x 18 overlays applied')
    sym=W/'dt/symbols.dtb'
    symbols=props(text(sym.read_bytes()),'__symbols__')
    require(symbols,'symbols missing')
    entries=[]
    for i,overlay in enumerate(stock_overlays):
        patch(base,overlay,False)
        patch(sym,overlay,False)
        missing=sorted(props(text(overlay),'__fixups__')-symbols)
        print('A2 on Linux',i,'plain & -@ rejected, missing',len(missing),','.join(missing[:8]))
        if i>=6:
            continue
        require(b'oriole' in overlay.lower() and b's6e3fc3' in overlay.lower()
                and b'raven' not in overlay.lower(), 'board family')
        id_,rev,*_=IDS[i]
        marker=f'oriole-{id_:x}-{rev:x}'
        dts=f'''/dts-v1/;
/plugin/;
/ {{
    board_id = <{id_}>;
    board_rev = <{rev}>;
    fragment@0 {{ target-path = "/chosen"; __overlay__ {{ oriole,first-boot = "{marker}"; }}; }};
    fragment@1 {{ target-path = "/soc@0/ufs@14700000"; __overlay__ {{ status = "disabled"; }}; }};
    fragment@2 {{ target-path = "/soc@0/phy@14704000"; __overlay__ {{ status = "disabled"; }}; }};
    fragment@3 {{ target-path = "/regulator-1"; __overlay__ {{ status = "disabled"; }}; }};
}};
'''
        new=subprocess.check_output([dtc,'-I','dts','-O','dtb'],input=dts.encode())
        fdt(new)
        result=patch(base,new,True)
        merged=text(result)
        validate_dts(merged)
        line=f'\t\toriole,first-boot = "{marker}";\n'
        require(merged.count(line)==1 and merged.replace(line,'')==orig, 'unexpected changes')
        for j in range(2):
            patch(P/f'work/build2/stock/stock-{j}.dtb', new, False)
        print('RAM overlay',i,marker,'passed, hardware properties unchanged, stock bases refused')
        entries.append(new)
    rows=b''
    offset=32+32*len(entries)
    for i,b in enumerate(entries):
        rows+=struct.pack('>8I',len(b),offset,*IDS[i])
        offset+=len(b)
    table=struct.pack('>8I',0xd7b7ab1e,offset,32,32,len(entries),32,4096,0)+rows+b''.join(entries)
    require(len(table)==offset and len(table)<16*1024**2,'table')
    for i,entry in enumerate(entries):
        n,start,*ids=struct.unpack_from('>8I',table,32+32*i)
        require(ids==IDS[i] and table[start:start+n]==entry,'DTBO roundtrip')
    (O/'ram-overlays.img').write_bytes(table)
    (O/'gs101-oriole.dtb').write_bytes(data)
    print('RAM table only',len(table),digest(table))
if __name__=='__main__':
    generate()
