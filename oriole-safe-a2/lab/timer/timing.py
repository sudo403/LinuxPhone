#!/usr/bin/env python3
"""Offline USB intervals, or a laptop stopwatch for video. Reads a log, never opens USB."""
import argparse,json,re,time
from pathlib import Path

def parse(path):
    usb,fb='', ''
    start=None
    for line in path.read_bytes().splitlines(keepends=True):
        if not line.endswith(b'\n'):break
        row=json.loads(line)
        if row['source']=='host-usb':usb+=row['text']
        if row['source']=='fastboot':
            fb+=row['text']
            if start is None and re.search(r'Booting\s+OKAY',fb):
                start=row['monotonic_ns']/1e9
    events=[(float(t),kind,port) for t,kind,port in re.findall(
         r'KERNEL\[\s*([0-9.]+)\]\s+(remove|add)\s+\S+/([0-9]+-[0-9.]+) \(usb\)',usb)]
    return start,events

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--watch',action='store_true')
    a=parser.parse_args()
    logs=list(a.run.glob('*/events.jsonl'))
    if len(logs)!=1:parser.error('choose one run containing exactly one monitor session')
    log=logs[0]
    if a.watch:
        print('Laptop clock only. Waiting for Booting OKAY. Ctrl+C stops this display.',flush=True)
        try:
            start=None
            while start is None:
                start,_=parse(log)
                time.sleep(.075)
            while True:
                dt=time.monotonic()-start
                if dt<0 or dt>100:break
                print(f'\rHOST Booting OKAY + {dt:06.2f} s   ',end='',flush=True)
                time.sleep(.05)
        except KeyboardInterrupt:pass
        print()
    start,events=parse(log)
    if start is not None:print(f'Booting OKAY received on laptop {start:.6f} (monotonic)')
    last={}
    for ts,kind,port in events:
        info=''
        if kind=='remove':last[port]=ts
        elif port in last:info=f' USB absent {ts-last.pop(port):.6f} s'
        print(f'{ts:.6f} {port} {kind}{info}')
    if not events:print('No complete device-level udev events yet')
    for port in last:print('No subsequent add recorded for',port)
if __name__=='__main__':main()
