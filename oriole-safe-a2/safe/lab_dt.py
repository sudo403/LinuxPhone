"""Offline GS101 overlay test. Not a stock replacement or a flash instruction."""
import struct,hashlib,re,sys,json,subprocess,tempfile
from pathlib import Path
from .installer import require
ROOT=Path(__file__).resolve().parents[1]
IDS=json.loads((ROOT/'lab/dtbo-ids.json').read_text())
def fdt(data):
    require(len(data)>40 and struct.unpack_from('>II',data)==(0xd00dfeed,len(data)),'bad fdt')
def table(entries):
    require(len(entries)==len(IDS)==18,'count')
    payload=b''
    rows=b''
    base=32+32*len(entries)
    for blob,identity in zip(entries,IDS):
        fdt(blob)
        rows+=struct.pack('>8I',len(blob),base+len(payload),*identity)
        payload+=blob
    return struct.pack('>8I',0xd7b7ab1e,base+len(payload),32,32,len(entries),32,4096,0)+rows+payload
def unpack(image):
    require(len(image)>=608 and struct.unpack_from('>8I',image)==(0xd7b7ab1e,len(image),32,32,18,32,4096,0),'bad table')
    pos=608
    out=[]
    for i,row in enumerate(IDS):
        size,start,*identity=struct.unpack_from('>8I',image,32+i*32)
        require(identity==row and start==pos and pos+size<=len(image),'bad id, range or overlap')
        blob=image[pos:pos+size]
        fdt(blob)
        out.append(blob)
        pos+=size
    require(pos==len(image),'trailing data')
    return out
def validate_dts(s):
    require('compatible = "google,gs101-oriole", "google,gs101";' in s,'board mismatch')
    for name in ['ufs@14700000','phy@14704000','regulator-1']:
        matches=re.findall(r'(?m)^\s*'+name+r' \{([^{}]+)\};',s)
        require(len(matches)==1 and 'status = "disabled";' in matches[0],name)
    require('read-only;' in s.split('eeprom@50 {',1)[1].split('nvmem-layout')[0],'eeprom')
def build(kernel,target):
    original=kernel/'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb'
    fdt(original.read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        (d/'base').write_bytes(original.read_bytes())
        for i in range(18):
            (d/f'{i}.dts').write_text('/dts-v1/;\n/plugin/;\n/ { fragment@0 { target-path = "/chosen"; __overlay__ { oriole-lab-index = <'+str(i)+'>; }; }; };\n')
        cmd=['bwrap','--unshare-all','--clearenv','--die-with-parent','--new-session',
            '--ro-bind','/usr','/usr','--symlink','usr/lib','/lib','--symlink','usr/lib','/lib64',
            '--ro-bind',kernel/'scripts/dtc','/tools','--bind',d,'/lab','--chdir','/lab','--dev','/dev',
            '--setenv','PATH','/usr/bin:/tools','/usr/bin/bash','-ec',
            """dtc -qqq -I dtb -O dts -o base.dts base
            for i in {0..17}; do
                dtc -I dts -O dtb "$i.dts" -o "$i.dtbo"
                fdtoverlay -i base -o "$i.out" "$i.dtbo"
                dtc -qqq -I dtb -O dts -o "$i.result" "$i.out"
            done"""]
        subprocess.run(cmd,check=True)
        orig=(d/'base.dts').read_text()
        validate_dts(orig)
        entries=[]
        for i in range(18):
            s=(d/f'{i}.result').read_text()
            validate_dts(s)
            marker=re.search(r'(?m)^[ \t]*oriole-lab-index = <(0x[0-9a-f]+)>;\n',s)
            require(marker and int(marker[1],16)==i,'marker')
            require(s[:marker.start()]+s[marker.end():]==orig,'overlay changed hardware')
            entries.append((d/f'{i}.dtbo').read_bytes())
        image=table(entries)
        require(unpack(image)==entries,'round trip')
        with target.open('xb') as f:
            f.write(image)
        print('lab only: 18/18 applied, only /chosen/oriole-lab-index changed',len(image),hashlib.sha256(image).hexdigest())
if __name__=='__main__':
    build(*map(Path,sys.argv[1:]))
