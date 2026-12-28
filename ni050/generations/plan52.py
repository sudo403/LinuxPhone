"""Read-only planning. No target path, device, formatting or apply mode.
--capture accepts only bounded NI050 records on stdin.
--virtual creates temporary sparse regular files carrying synthetic GPTs.
"""
import argparse
import json
import os
import stat
from pathlib import Path
import struct
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import zlib

STORAGE=Path(__file__).resolve().parents[1]/'storage'
sys.path.insert(0,str(STORAGE))
from layout import android, factory, parse, require

BS=4096
MIB=1<<20
SHAPE=(16384,32,32,8)


def make_fixture(path, lun, names):
    count=SHAPE[lun]*MIB//BS
    step=MIB//BS
    array=bytearray(16384)
    cursor=step
    for index,name in enumerate(names):
        key=name[:-2] if name.endswith(('_a','_b')) else name
        length=factory.get(key,MIB)//BS
        if name=='userdata':
            length=count-step-cursor
        require(length>0 and cursor+length<=count-step,'fixture bounds')
        struct.pack_into('<16s16sQQQ72s',array,index*128,bytes([1]),bytes([index+1,lun]),
                         cursor,cursor+length-1,0,name.encode('utf-16le'))
        cursor=((cursor+length+step-1)//step)*step
    with path.open('xb') as stream:
        stream.truncate(count*BS)
        for block,other,entries in ((1,count-1,2),(count-1,1,count-5)):
            header=bytearray(struct.pack('<8sIIIIQQQQ16sQIII',b'EFI PART',65536,92,0,0,
                             block,other,34,count-35,bytes([lun+1]),entries,128,128,zlib.crc32(array)))
            struct.pack_into('<I',header,16,zlib.crc32(header))
            stream.seek(block*BS)
            stream.write(header)
            stream.seek(entries*BS)
            stream.write(array)


def virtual():
    with TemporaryDirectory() as temp:
        tmp=Path(temp)
        validator=tmp/'reader'
        sp.run(['clang','-std=c11','-Wall','-Werror','-O1',STORAGE/'model.c','-o',validator],check=True)
        disks=[]
        for lun,(disk,names) in enumerate(android.items()):
            path=tmp/f'lun{lun}'
            make_fixture(path,lun,names)
            path.chmod(0o400)
            before=path.stat()
            proc=sp.run([validator,path,str(BS),'valid'],check=True,text=True,capture_output=True)
            require(proc.stderr.strip()=='reads=10' and path.stat().st_mtime_ns==before.st_mtime_ns,
                    'unexpected virtual IO')
            # The C harness handles each sparse LU separately. Restore its fixture index.
            result=parse(proc.stdout.splitlines(),virtual=True)['disks'][0]
            result['lu']=lun
            require(result['android_exact']==[disk],'fixture label mismatch')
            require(all(r['delta'] in (None,0) for r in result['rows']),'factory size')
            disks.append(result)
        return {'source':'Синтетическая GPT, все LBA придуманы, размеры LU условны',
                'disks':disks,'approved_bytes':0}


def plan(evidence):
    require(evidence.get('approved_bytes')==0,'no allocation authority')
    disks=evidence['disks']
    exact=len(disks)==4 and all(d['lu']==n and d['android_exact']==[disk]
                               for n,(d,disk) in enumerate(zip(disks,android)))
    spans=[]
    for d in disks:
        for r in d['rows']:
            spans.append(dict(lun=d['lu'],block_bytes=d['bs'],first=r['start'],last=r['end'],
                              name=r['name'],number=r['number'],kind=r['kind'],bytes=r['bytes'],
                              factory_delta=r['delta'],reserved=True))
    return dict(source=evidence['source'],match_A2=exact,approved_bytes=0,targets=[],apply=False,
                decision='BLOCKED',android=spans,
                requirements=['Физическая геометрия и происхождение каждого интервала',
                              'Согласование обеих цепочек AVB, Virtual A/B, OTA и COW',
                              'Независимая Recovery и проверенный возврат до ядра',
                              'Явное выделение отдельной области и отдельное решение владельца'],
                linux_design=dict(location='Только отдельный виртуальный том',
                                  root=['A/root.sqfs','B/root.sqfs'],
                                  overlay=['A/upper','A/work','B/upper','B/work'],
                                  state=['meta.0','meta.1'],persistent=['shared/home',
                                  'shared/etc/NetworkManager/system-connections','shared/var/lib/bluetooth'],
                                  independent='Recovery вне обеих обновляемых систем'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--capture',action='store_true')
    group.add_argument('--virtual',action='store_true')
    args=parser.parse_args()
    if args.virtual:
        evidence=virtual()
    else:
        mode=os.fstat(sys.stdin.fileno()).st_mode
        require(stat.S_ISREG(mode) or stat.S_ISFIFO(mode),'only text capture files or pipes')
        raw=sys.stdin.buffer.read((8<<20)+1)
        require(len(raw)<=8<<20,'capture too long')
        evidence=parse(raw.decode().splitlines())
    result=plan(evidence)
    if args.virtual:
        require(result['match_A2'] and sum(r['number'] is not None for r in result['android'])==49,
                'incomplete fixture')
        require(sum(r['bytes'] for r in result['android'])==sum(SHAPE)*MIB,'uncovered blocks')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
