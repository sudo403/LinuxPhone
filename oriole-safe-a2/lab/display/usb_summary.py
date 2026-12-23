#!/usr/bin/env python3
"""Offline only. Validate ND45-A1 telemetry from one private monitor session."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

BUILD=b'ND45-A1'
LIMIT=4*1024*1024
UUID=rb'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}'
HEAD=rb'^ORIOLE HEARTBEAT ('+UUID+rb') ([0-9]{1,2})\r?\n'
BEAT=re.compile(HEAD+rb'NURA '+BUILD+rb' PID=1 beat=([0-9]{1,2}) uptime_ms=([0-9]{1,16}) '
                rb'remaining_ms=([0-9]{1,5}) screen=([0-3]) usb=([0-3]{10})'
                rb' dead=([01]{3}) kmsg=([0-9]{1,7})\r?$',re.M)
KMSG=re.compile(rb'^ORIOLE KMSG offset=([0-9]{1,7}) bytes=([0-9]{1,4})\n',re.M)
STATUS=re.compile(rb'^ORIOLE STATUS [^\n]{1,1024} kmsg_len=([0-9]{1,7}) kmsg_errno=([0-9]{1,6})\r?$',re.M)

def streams(path):
    """Split on reconnect; never splice parts across a cable loss."""
    buf=bytearray()
    with path.open('rb') as f:
        for line in f:
            try:
                x=json.loads(line)
            except (UnicodeError,ValueError):
                if line.endswith(b'\n'):
                    raise
                print('Incomplete trailing JSON ignored')
                break
            if x.get('source')=='phone':
                buf.extend(x['text'].encode('utf8'))
                if len(buf)>64*1024*1024:
                    raise ValueError('unexpectedly large phone stream')
            elif x.get('source')=='event' and x['text'].startswith(('connected ','disconnected ')):
                if buf:
                    yield bytes(buf)
                buf.clear()
    if buf:
        yield bytes(buf)

def analyze(path):
    received=bytearray(LIMIT)
    present=bytearray(LIMIT)
    beats=[]
    boot=None
    high=reported=errors=bad=0
    for data in streams(path):
        for match in STATUS.finditer(data):
            size,err=map(int,match.groups())
            if size<=LIMIT:
                reported=max(reported,size)
            errors=err or errors
        for match in BEAT.finditer(data):
            identity,seq,b,up,left,screen,usb,dead,kmsg=match.groups()
            if seq!=b:
                continue
            if boot and boot!=identity:
                raise ValueError('mixed boot IDs, refusing to merge sessions')
            boot=identity
            b,up,left,kmsg=map(int,(b,up,left,kmsg))
            if not 1<=b<=46 or left>45000 or kmsg>LIMIT:
                continue
            reported=max(reported,kmsg)
            if not beats or (b>beats[-1][0] and up>beats[-1][1]):
                beats.append((b,up,left,screen.decode(),usb.decode(),dead.decode()))
        for match in KMSG.finditer(data):
            off,n=map(int,match.groups())
            end=off+n
            block=data[match.end():match.end()+n]
            if not 0<n<=4096 or end>LIMIT or len(block)!=n or data[match.end()+n:match.end()+n+1]!=b'\n':
                bad+=1
                continue
            if any(present[off:end]) and any(p and a!=b for p,a,b in zip(present[off:end],received[off:end],block)):
                bad+=1
                continue
            received[off:end]=block
            present[off:end]=b'\x01'*n
            high=max(end,high)
    size=max(reported,high)
    # Keep every known range, marking gaps explicitly. Return no file if
    # the recording contains no KMSG, even when status reported a buffer.
    chunks=[]
    if high:
        for m in re.finditer(rb'\x01+|\x00+',present[:size]):
            if m[0][0]:
                chunks.append(received[m.start():m.end()])
            else:
                chunks.append(f'\n[missing phone kmsg {m.start()}..{m.end()-1}]\n'.encode())
    return beats,b''.join(chunks),present.count(1),size,errors,bad

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('run',type=Path)
    args=ap.parse_args()
    logs=list(args.run.glob('*/events.jsonl'))
    if len(logs)!=1:
        ap.error('expected one monitor session in a single run directory')
    try:
        beats,data,n,size,err,bad=analyze(logs[0])
    except (OSError,ValueError) as exc:
        ap.error(str(exc))
    print('PID1 increasing beats',len(beats))
    for b,up,left,screen,usb,dead in beats:
        print(f'beat={b} uptime_ms={up} remaining_ms={left} screen={screen} usb={usb} dead={dead}')
    print(f'KMSG available={n} observed_extent={size} capture_errno={err} bad_frames={bad}')
    if data:
        dest=args.run/'phone-kmsg.txt'
        try:
            fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        except FileExistsError:
            print('phone-kmsg.txt exists, unchanged')
        else:
            with os.fdopen(fd,'wb') as out:
                out.write(data)
                out.flush()
                os.fsync(fd)
            print('Stored phone-kmsg.txt privately')
    return 0 if len(beats)>=3 else 1

if __name__=='__main__':
    sys.exit(main())
