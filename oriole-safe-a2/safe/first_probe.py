"""Explicit read-only observations and offline comparison. No boot or write command."""
import argparse
import json
import re
import subprocess
from pathlib import Path

from .errors import Stop
from .installer import (BL, RADIO, PROBE_PROPS, digest, inspect, read_command,
                        require, verify_file)
from .ram_preflight import unique, review, slot_errors, SLOTS, mismatch

NAMES = {'boot.img', 'vendor_boot.img', 'ram-overlays.img'}
ABL_LIMIT = 0x0f900000
ROOT = Path(__file__).resolve().parents[1]


def capture(mode, serial, run=subprocess.run):
    data = inspect(mode, serial, run)
    if mode == 'adb':
        data.update({k:read_command(mode, serial, k, run) for k in PROBE_PROPS})
        require(data['dtbo_idx'] in tuple('012345'), 'unexpected A2 board overlay')
    else:
        limit = read_command(mode, serial, 'max-download-size', run)
        require(re.fullmatch(r'(?:0[xX][0-9a-fA-F]+|[0-9]+)',limit),'invalid size')
        data['max_download'] = int(limit,16 if limit[:2].lower()=='0x' else 10)
    identity = read_command(mode, serial, 'identity' if mode=='adb' else 'serialno', run)
    require(identity == serial, 'device changed')
    return data


def compare(records, serial, largest):
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}',serial),'selector')
    identity = digest(serial.encode())
    for k in ('stock','android','before','now','baseline'):
        require(isinstance(records.get(k),dict),'missing '+k)
    for k in ('stock','android'):
        require(records[k].get('dtbo_idx') in tuple('012345'), 'board id unknown')
    require(records['stock']['dtbo_idx']==records['android']['dtbo_idx'],'changed board')
    base=records['baseline']
    err=mismatch(base, dict(transport='fastboot',id=identity,product='oriole',bootloader=BL,
                            radio=RADIO,locked=True,slot_count=2,userspace='no'))+slot_errors(base)
    require(not err,'locked baseline '+str(err))
    for k in (*SLOTS,'max_download'):
        require(base.get(k)==records['before'].get(k),'baseline changed '+k)
    # The booleans below are operator attestations required by the check CLI.
    d=dict(records, id=identity, backup='verified', usb='qualified', recovery='verified')
    err=review(d,'ram')
    require(not err, 'preflight '+str(err))
    require(largest<=min(ABL_LIMIT,d['now']['max_download']),'download too large')
    return records['stock']['dtbo_idx']


def files(kit, second=False, *, avb_probe=False, timer=None, display_usb=False, display_fix=False, interactive=False):
    require(timer in (None, 7, 27, 43) and sum(map(bool,(second,avb_probe,timer,display_usb,display_fix,interactive)))<=1, "ambiguous kit")
    manifest = 'lab/second/images.json' if second else 'lab/first/images.json'
    if interactive:
        manifest = 'lab/interactive/connectivity/images.json' if Path(kit).name == 'connectivity' else 'lab/interactive/images.json'
    elif display_fix:
        manifest = "lab/display/images-a2.json"
    elif display_usb:
        manifest = "lab/display/images.json"
    if avb_probe:
        manifest = "lab/avb/images.json"
    if timer is not None:
        manifest = f"lab/timer/images-{timer}.json"
    pins=json.loads((ROOT/manifest).read_text(),object_pairs_hook=unique)
    require(set(pins)==NAMES,'manifest')
    for name,(sha,n) in pins.items():
        verify_file(kit/name,sha,n)
    return max(v[1] for v in pins.values())


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    sub=parser.add_subparsers(dest='op',required=True)
    snap=sub.add_parser('observe',allow_abbrev=False)
    snap.add_argument('mode',choices=('adb','fastboot'))
    snap.add_argument('serial')
    snap.add_argument('--ota-idle',action='store_true',help='confirm manually verified idle Android updater')
    check=sub.add_parser('check',allow_abbrev=False)
    check.add_argument('serial')
    check.add_argument('kit',type=Path)
    check.add_argument('run',type=Path)
    kits=check.add_mutually_exclusive_group()
    kits.add_argument('--interactive',action='store_true',help='pinned NI-02, board 0 only')
    kits.add_argument('--display-fix',action='store_true',help='pinned ND45-A2 only, A2 board 0')
    kits.add_argument('--display-usb',action='store_true',help='pinned ND45 kit, A2 board 0 only')
    kits.add_argument('--timer',type=int,choices=(7,27,43),help='require the pinned timer and board 0')
    kits.add_argument('--avb-probe',action='store_true',help='require the first payload with its development AVB footer')
    kits.add_argument('--second',action='store_true',help='require the pinned second diagnostic kit')
    check.add_argument('--returning',action='store_true')
    for flag in ['backup-verified','recovery-verified','usb-qualified']:
        check.add_argument('--'+flag,action='store_true',required=True)
    try:
        a=parser.parse_args()
        if a.op=='observe':
            require(a.ota_idle==(a.mode=='adb'),'confirm OTA idle only for Android observations')
            data=capture(a.mode,a.serial)
            if a.mode=='adb':
                data['ota']='idle'
            print(json.dumps(data,sort_keys=True))
            return
        records={k:json.loads((a.run/(k+'.json')).read_text(),object_pairs_hook=unique)
                 for k in ('stock','baseline','android','before','now')}
        n=files(a.kit,a.second,avb_probe=a.avb_probe,timer=a.timer,display_usb=a.display_usb,display_fix=a.display_fix,interactive=a.interactive)
        idx=compare(records,a.serial,n)
        if a.display_usb or a.display_fix or a.interactive:
            require(idx=='0','display probe requires A2 board overlay 0')
        if a.timer is not None:
            require(idx=='0','timer requires A2 board overlay 0')
        if a.returning:
            records['now']=json.loads((a.run/'return.json').read_text(),object_pairs_hook=unique)
            compare(records,a.serial,n)
        print('OFFLINE checks passed, no device action. Stock dtbo_idx',idx,'largest download',n)
    except (Stop,OSError,ValueError) as e:
        parser.error('STOP '+str(e))


if __name__=='__main__':
    main()
