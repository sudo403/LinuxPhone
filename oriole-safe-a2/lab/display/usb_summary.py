#!/usr/bin/env python3
"""Offline only. Validate ND45-A2 telemetry from one private monitor session."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

BUILD=b'ND45-A2'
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

RENDER=re.compile(rb'^ORIOLE RENDER seq=([1-9]\d{0,4}) driver=([12]) minor=([0-7]) crc32=([0-9a-f]{8})\r?$',re.M)
PREVIEW=re.compile(rb'^ORIOLE PREVIEW seq=([1-9]\d{0,4}) part=([0-9]) crc32=([0-9a-f]{8}) data=([0-9a-f]{1800})\r?$',re.M)
STAGES='DECON_ADOPTED DSIM_PROBE DSIM_ADOPTED DSI_HOST_REGISTERED PANEL_BOUND DRM_BOUND FIRST_COMMIT FIRST_FRAME_START FIRST_FRAME_DONE'.split()

def preview_image(stream):
    import zlib
    parts={}
    key=None
    for seq,index,crc,chunk in PREVIEW.findall(stream):
        if key and key!=(seq,crc) or index in parts and parts[index]!=chunk:
            return None
        key=seq,crc
        parts[index]=chunk
    if len(parts)!=10:
        return None
    data=b''.join(parts[str(i).encode()] for i in range(10))
    if zlib.crc32(data)!=int(key[1],16):
        return None
    # One byte per pixel. Black is 0 in a binary portable graymap.
    pixels=bytes(255 if x&(1<<bit) else 0 for x in bytes.fromhex(data.decode()) for bit in range(7,-1,-1))
    return int(key[0]), b'P5\n180 400\n255\n'+pixels

def display(path,kmsg,run):
    seen=set()
    renders={}
    sample=None
    for stream in streams(path):
        if not BEAT.search(stream):
            continue
        for seq,driver,minor,crc in RENDER.findall(stream):
            renders[int(seq)]=(int(driver),int(minor),crc.decode())
        for state,index,driver in re.findall(rb'^ORIOLE STATUS fb_state=(\d) fb_index=([0-7]) fb_driver=([12]) ',stream,re.M):
            seen.add('FRAMEBUFFER_FOUND')
        if sample is None:
            sample=preview_image(stream)
    for seq,(driver,minor,crc) in sorted(renders.items()):
        seen.update(('FRAMEBUFFER_FOUND','FRAMEBUFFER_WRITE_OK','SIMPLEDRM_ACTIVE' if driver==1 else 'GS101_DRM_ACTIVE'))
        print(f'RENDER seq={seq} driver={driver} minor={minor} crc32={crc}')
    for name in STAGES:
        pattern=rb'NURA-DISPLAY '+name.encode()+rb'\b'
        if name=='FIRST_COMMIT':
            pattern+=rb' rc=0\b'
        if re.search(pattern,kmsg):
            seen.add(name)
    for name in ['FRAMEBUFFER_FOUND','FRAMEBUFFER_WRITE_OK','SIMPLEDRM_ACTIVE','GS101_DRM_ACTIVE',*STAGES]:
        print(name, 'observed' if name in seen else 'unknown')
    print('Successful write samples',len(renders),'distinct CRC32',len({v[2] for v in renders.values()}))
    if sample:
        seq,pixels=sample
        try:
            fd=os.open(run/'render.pgm',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        except FileExistsError:
            print('render.pgm exists, unchanged')
        else:
            with os.fdopen(fd,'wb') as out:
                out.write(pixels)
                out.flush()
                os.fsync(fd)
            print('Software render.pgm frame',seq,'not panel readback')
    else:
        print('No complete software preview')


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
    display(logs[0],data,args.run)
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
