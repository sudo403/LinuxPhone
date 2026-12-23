"""Offline cross-check of both kits. Never opens a transport to a phone."""
import os, struct, subprocess as sp
from pathlib import Path
from safe.first_probe import files
from safe.installer import require, digest, Stop
from safe.lab_dt import IDS, fdt, unpack, validate_dts

P,K,B,T,OLD=[Path(os.environ[s]) for s in ('P','K','B','T','OLD')]
tools=K/'scripts/dtc'
stock=P/'work/ram-review'
def run():
    for kit,flag in [(OLD,False),(T,True)]:
        print(kit.name,files(kit,flag))
        try:files(kit,not flag)
        except Stop:print('cross-kit rejected')
        else:raise ValueError('wrong set accepted')
        boot=(kit/'boot.img').read_bytes()
        vendor=(kit/'vendor_boot.img').read_bytes()
        reference=(stock/'vendor_boot.img').read_bytes()
        require(digest(reference)=='231ee5b70b711bc4a56df1820badb256785a68ea1b2557d7499ad414dae252c3','reference')
        require(vendor[:24]==reference[:24] and vendor[2076:2100]==reference[2076:2100] and
                vendor[2104:2112]==reference[2104:2112],'vendor addresses or page')
        ksz,rsz,osver,hdr,*_,v=struct.unpack_from('<9I',boot,8)
        require((osver,hdr,v)==(0,1584,4) and boot[:8]==b'ANDROID!' and boot[1580:1584]==bytes(4),'boot v4')
        vo=struct.unpack_from('<I',vendor,24)[0]
        dt=(T/'gs101-oriole.dtb').read_bytes()
        require(vendor[6144:6144+len(dt)]==dt and 0<vo<=2048,'vendor layout')
        require(vendor[4096:4096+vo]==(kit/'vendor.cpio.lz4').read_bytes(),'vendor')
        ro=4096+ksz+(-ksz)%4096
        require(boot[ro:ro+rsz]==(kit/'generic.cpio.lz4').read_bytes(),'generic')
        require(boot[4096:4096+ksz]==(T/'Image.lz4').read_bytes(),'same kernel')
        print('kernel',ksz,'generic',rsz,'at',ro,'vendor',vo,'DTB',len(dt),'at 6144')
    a=(T/'ram-overlays.img').read_bytes()
    require(struct.unpack_from('>8I',a)==(0xd7b7ab1e,len(a),32,32,6,32,4096,0),'table')
    src=stock/'dtbo.img'
    b=src.read_bytes()
    require(digest(b)=='b4db0796bf326673bb6dda5a1316931b598ad39e22364be33bb3222dd29ac8c9','reference table')
    stock0=unpack(b[:struct.unpack_from('>I',b,4)[0]])[0]
    pos=224
    def merge(blob,i,ok):
        src=B/f'{i}.dtbo'
        out=B/f'{i}.dtb'
        src.write_bytes(blob)
        r=sp.run([B/'ufdt',T/'gs101-oriole.dtb',src,out],capture_output=True)
        if not ok:
            require(r.returncode>0 and b'__symbols__' in r.stdout+r.stderr,'negative control')
            print('A2 stock overlay 0 rejected by Linux base (missing __symbols__)')
            return
        require(r.returncode==0,'libufdt')
        s=sp.check_output([tools/'dtc','-qqq','-I','dtb','-O','dts',out]).decode()
        validate_dts(s)
        require('bootargs = [00];' in s and 'oriole,first-boot = "'+i+'";' in s,'chosen')
        print('Android libufdt',i,'bootargs + marker + tree OK')
    for i in range(6):
        n,off,*ids=struct.unpack_from('>8I',a,32+32*i)
        require(ids==IDS[i] and off==pos and off%8==0,'record')
        pos+=n
        fdt(a[off:pos])
        merge(a[off:pos],f'oriole-{ids[0]:x}-{ids[1]:x}',True)
    require(pos==len(a),'end')
    merge(stock0,'stock0',False)
if __name__=='__main__':run()
