"""Local host planner for oriole. Only the read protocol has a physical adapter."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

BUILD='CP3A.261005.002.A2'
BL='slider-17.0-15681480'
RADIO='g5123b-145971-260721-B-15910359'
FACTORY='3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8'
INNER='3b8049c1a0376f3b93ee8cd7293e994adadd579d01bfeeb6165a9f084fea297c'
SET=('boot','vendor_boot','dtbo','vbmeta')
STOCK=('boot','dtbo','pvmfw','vendor_boot','vbmeta','vbmeta_system','vbmeta_vendor')
# Both plans explicitly exclude changes to the modem, bootloader and shared storage.
# Full Android recovery would also require an independently qualified dynamic plan.
PROP={'product':'ro.product.device','build':'ro.build.id','bootloader':'ro.bootloader',
      'radio':'gsm.version.baseband','slot':'ro.boot.slot_suffix','verified':'ro.boot.verifiedbootstate',
      'locked':'ro.boot.flash.locked','vbstate':'ro.boot.vbmeta.device_state',
      'virtual_ab':'ro.virtual_ab.enabled','dynamic':'ro.boot.dynamic_partitions'}
VARS=('product','serialno','version-bootloader','version-baseband','current-slot','unlocked',
      'slot-count','is-userspace','snapshot-update-status')+tuple(
      'slot-'+f+':'+s for s in 'ab' for f in ('successful','unbootable','retry-count'))+tuple(
      'partition-size:'+p+'_'+s for s in 'ab' for p in STOCK)

from .errors import Stop

def require(test,reason):
    if not test:
        raise Stop(reason)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

PROBE_PROPS={'boot_completed':'sys.boot_completed','vbmeta_digest':'ro.boot.vbmeta.digest',
             'dtbo_idx':'ro.boot.dtbo_idx'}

def read_command(mode,serial,query,run=subprocess.run):
    require(isinstance(serial,str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}',serial),'invalid selector')
    if mode=='adb' and query in PROP:
        command=['/usr/bin/adb','-s',serial,'shell','getprop',PROP[query]]
    elif mode=='adb' and query in PROBE_PROPS:
        command=['/usr/bin/adb','-s',serial,'shell','getprop',PROBE_PROPS[query]]
    elif mode=='adb' and query=='battery':
        command=['/usr/bin/adb','-s',serial,'shell','dumpsys','battery']
    elif mode=='adb' and query=='identity':
        command=['/usr/bin/adb','-s',serial,'get-serialno']
    elif mode=='fastboot' and query in VARS+('max-download-size',):
        command=['/usr/bin/fastboot','-s',serial,'getvar',query]
    else:
        raise Stop('forbidden query')
    try:
        result=run(command,capture_output=True,text=True,timeout=6,stdin=subprocess.DEVNULL,
                   env={'PATH':'/usr/bin','LC_ALL':'C'})
    except subprocess.TimeoutExpired:
        raise Stop('timeout') from None
    except (OSError,UnicodeError):
        raise Stop('transport failure') from None
    require(result.returncode==0,'command failed')
    if mode=='adb':
        require(not result.stderr and result.stdout.strip(),'ambiguous adb reply')
        if query=='battery':
            levels=re.findall(r'(?m)^\s*level: (\d+)\s*$',result.stdout)
            require(len(levels)==1 and re.search(r'(?m)^\s*scale: 100\s*$',result.stdout),'battery unknown')
            return int(levels[0])
        require(len(result.stdout.splitlines())==1,'multiple replies')
        return result.stdout.strip()
    rows=(result.stdout+'\n'+result.stderr).splitlines()
    rows=[s.strip() for s in rows if s.strip() and not re.fullmatch(
        r'Finished\. Total time: [0-9.]+s',s.strip())]
    require(len(rows)==1 and rows[0].startswith(query+': ') and
            not re.search('error|fail|unknown',rows[0],re.I),'ambiguous fastboot reply')
    return rows[0].split(': ',1)[1]

def inspect(mode,serial,run=subprocess.run):
    def read(q):
        return read_command(mode,serial,q,run)
    key='identity' if mode=='adb' else 'serialno'
    require(read(key)==serial,'wrong device')
    d={'id':digest(serial.encode()),'transport':mode}
    if mode=='adb':
        d.update({k:read(k) for k in PROP})
        d['slot']=d['slot'].removeprefix('_')
        d['battery']=read('battery')
        radios=set(d['radio'].split(','))
        require(len(radios)==1,'mixed radio versions')
        d['radio']=radios.pop()
        require(d['locked'] in ('0','1') and d['vbstate']==('locked' if d['locked']=='1' else 'unlocked'),
                'lock mismatch')
        d['locked']=d['locked']=='1'
    else:
        v={q:read(q) for q in VARS if q!=key}
        require(v['unlocked'] in ('yes','no'),'unknown lock')
        d.update(product=v['product'],bootloader=v['version-bootloader'],radio=v['version-baseband'],
                 slot=v['current-slot'],locked=v['unlocked']=='no',snapshot=v['snapshot-update-status'],
                 slot_count=int(v['slot-count']),userspace=v['is-userspace'])
        for s in 'ab':
            for k in ('successful','unbootable','retry-count'):
                d[k+s]=v['slot-'+k+':'+s]
        d['sizes']={p+'_'+s:int(v['partition-size:'+p+'_'+s],0) for p in STOCK for s in 'ab'}
    require(read(key)==serial,'device changed')
    # No inference of rollback floors, charge in fastboot or USB quality.
    return d

def blockers(d,identity):
    expected={'id':identity,'product':'oriole','build':BUILD,'bootloader':BL,'radio':RADIO,
              'slot':'a','locked':False,'slot_count':2,'userspace':'no','transport':'fastboot',
              'verified':'orange','vbstate':'unlocked','virtual_ab':'true','dynamic':'true',
              'snapshot':'none','ota':'idle','arb_a':'compatible','arb_b':'compatible',
              'bl_a':BL,'bl_b':BL,'radio_a':RADIO,'radio_b':RADIO,
              'shared_state':'verified','backup':'verified','usb':'qualified',
              'boot_control':'qualified','set_compatibility':'qualified'}
    for s in 'ab':
        expected.update({'successful'+s:'yes','unbootable'+s:'no'})
    errors=[k for k,v in expected.items() if type(d.get(k)) is not type(v) or d[k]!=v]
    for s in 'ab':
        if not re.fullmatch('[0-7]',str(d.get('retry-count'+s))):
            errors.append('retry-count'+s)
    if type(d.get('battery')) is not int or not 70<=d['battery']<=100:
        errors.append('battery')
    for p in STOCK:
        for s in 'ab':
            name=p+'_'+s
            size=d.get('sizes',{}).get(name)
            if type(size) is not int or size<=0:
                errors.append('size:'+name)
    return errors

def verify_file(path,expected,size):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as stream:
        before=os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_size==size,'size')
        require(hashlib.file_digest(stream,'sha256').hexdigest()==expected,'checksum')
        after=os.fstat(stream.fileno())
        require((before.st_mtime_ns,before.st_ctime_ns)==(after.st_mtime_ns,after.st_ctime_ns),'changed file')

def check_factory(path):
    # Pinned full file digest also commits the inner ZIP, scripts and boot chain.
    verify_file(path,FACTORY,3759378442)

def check_set(directory,manifest,sizes,slot):
    require(slot in ('a','b') and set(manifest)==set(SET),'incomplete image set')
    for p,(length,sha) in manifest.items():
        capacity=sizes.get(p+'_'+slot)
        require(type(length) is int and type(capacity) is int and 0<length<=capacity,'partition size')
        verify_file(Path(directory)/(p+'.img'),sha,length)

def plan(recovery=False):
    if recovery:
        return ['verify-stock-A2','verify-boot-chain','verify-snapshots',
                *['check-reference:'+p for p in STOCK],
                'stop-before-target-selection',
                'review-dynamic-partitions-and-wipe-separately','stop-before-reboot']
    return ['verify-device','verify-backup','verify-A2','verify-candidate',
            'stage:boot_b','verify:boot_b','stage:vendor_boot_b','verify:vendor_boot_b',
            'stop-before-activation']

def main(argv=None):
    a=argparse.ArgumentParser()
    a.add_argument('mode',choices=['inspect','plan','dry-run','validate','install','recover'])
    a.add_argument('--transport',choices=['adb','fastboot'])
    a.add_argument('--serial')
    a.add_argument('--factory',type=Path)
    a.add_argument('--images',type=Path,help='extracted stock A2 quartet for comparison only')
    a.add_argument('--approval',help='explicit approval bound to plan digest; never enables hardware')
    a.add_argument('--state',type=Path)
    a.add_argument('--recovery-plan',action='store_true')
    o=a.parse_args(argv)
    require(not o.recovery_plan or o.mode in ('plan','dry-run'),'invalid recovery option')
    require(bool(o.transport)==bool(o.serial),'selector and transport required together')
    writing=o.mode in ('install','recover')
    session=None
    if writing:
        from .journal import Journal
        require(o.state is not None,'new state directory required')
        session=Journal(o.state)
        session.append('begin',o.mode)
    try:
        d=inspect(o.transport,o.serial) if o.transport else {}
        if session:
            session.append('observation',digest(encode(d)))
        if o.mode=='inspect':
            require(d,'explicit read transport required')
            print(json.dumps(d,sort_keys=True))
            return 0
        issues=blockers(d,digest((o.serial or '').encode()))
        report=None
        if o.factory:
            from .recovery import reference
            check_factory(o.factory)
            report=reference(o.factory)
            if session:
                session.append('verified','stock-chain')
        else:
            issues.append('factory')
        if o.images:
            stock=json.loads((Path(__file__).parents[1]/'evidence/stock.json').read_text())
            check_set(o.images,{k:stock[k][:2] for k in SET},d.get('sizes',{}),'a')
        else:
            issues.append('stock quartet not checked against device')
        recovery=o.mode=='recover' or o.recovery_plan
        issues.extend(['no qualified physical writer','no independent slot evidence',
                       'dynamic recovery unqualified' if recovery else 'no qualified Linux set for A2'])
        steps=plan(recovery)
        token=digest(encode([d,steps,FACTORY,report,issues]))
        output={'blocked':issues,'steps':steps,'digest':token,'physical_writes':0}
        if report:
            output['reference']=report
        if o.mode=='dry-run':
            from .transaction import simulate
            output['synthetic_only']=simulate(recovery)
        print(json.dumps(output,indent=2))
        if writing:
            session.append('plan',token)
            require(o.approval==o.mode+':'+token,'no exact approval')
            require(not issues,'unqualified transaction')
            raise Stop('no hardware writer compiled')
        return 2 if o.mode=='validate' else 0
    except Exception as exc:
        if session:
            session.append('error',type(exc).__name__)
        raise
    finally:
        if session:
            session.append('inhibited',o.mode)

if __name__=='__main__':
    try:
        sys.exit(main())
    except (Stop,OSError,ValueError,KeyError,TypeError) as err:
        sys.exit('STOP: '+(str(err) if isinstance(err,Stop) else type(err).__name__))
