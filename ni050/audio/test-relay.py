"""Isolated PipeWire playback without redirecting host audio."""
import json
import os
from pathlib import Path
import select
import signal
import subprocess as sp
import sys
import time

if not Path('/tmp/inside-nura-fixture').exists() or Path('/dev/snd').exists():
    raise SystemExit('Use the isolated launcher')
sys.path.insert(0,'/audio')
from listen import stop
from chime import WORKER


def run(*argv):
    return sp.check_output(argv, text=True, timeout=4,stderr=sp.DEVNULL).strip()


def pulse(*args):
    return run('pactl', *args)


def select_default(kind, name):
    # WirePlumber publishes the selected node asynchronously.
    pulse('set-default-'+kind,name)
    for _ in range(50):
        if pulse('get-default-'+kind) == name:
            return
        time.sleep(.1)
    raise AssertionError('missing default '+kind)


assert 'PipeWire' in pulse('info') and run('pw-cli','ls','Node') and run('wpctl','status')
test = pulse('load-module','module-null-sink','sink_name=nura_receiver')
select_default('sink','nura_receiver')
select_default('source','nura_receiver.monitor')
pulse('set-sink-volume','nura_receiver','10%')
pulse('set-sink-mute','nura_receiver','1')
assert 'yes' in pulse('get-sink-mute','nura_receiver')
pulse('set-sink-mute','nura_receiver','0')
assert 'no' in pulse('get-sink-mute','nura_receiver')
assert '10%' in pulse('get-sink-volume','nura_receiver')
print('PASS PipeWire, WirePlumber, pactl, sink/source, volume and mute',flush=True)
ssh=['/usr/bin/ssh','-F','/dev/null','-T','-i','client','-o','BatchMode=yes','-o','UserKnownHostsFile=hosts',
     '-o','GlobalKnownHostsFile=/dev/null','-o','StrictHostKeyChecking=yes','-p','2222',
     'lab@127.0.0.1','/audio/nura-audio-send']
def chime(mode):
    return sp.run([*ssh[:-1],'/usr/bin/python3','-IB','-',mode],input=WORKER.encode(),timeout=12).returncode


assert chime('USB')==3 and chime('BT')==3
for attempt in range(2):
    relay=sp.Popen(ssh,stdin=sp.PIPE,stdout=sp.PIPE)
    try:
        for _ in range(40):
            if 'nura_usb' in pulse('list','short','sinks'): break
            assert relay.poll() is None
            time.sleep(.05)
        assert 'nura_usb' in pulse('list','short','sinks')
        select_default('sink','nura_usb')
        status=json.loads(run('/audio/nura-audio-status'))
        assert status['relay_default'] and not status['hci_count']
        assert all(type(val) in (int,bool) for val in status.values())
        assert sp.run(ssh,stdin=sp.DEVNULL,stderr=sp.DEVNULL,stdout=sp.DEVNULL,timeout=4).returncode!=0
        assert chime('BT')==3
        if attempt == 1:
            assert chime('USB')==0
            received=bytearray()
            while len(received)<12288 or not any(received):
                assert len(received)<196608 and select.select([relay.stdout],[],[],3)[0]
                fragment=os.read(relay.stdout.fileno(),4096)
                assert fragment
                received.extend(fragment)
            print('PASS virtual output chime and wrong target rejection')
        # Generated low-level alternating PCM samples in virtual devices only.
        block=b'\x78\0\x78\0'*64+b'\x88\xff\x88\xff'*64
        feed=sp.Popen(['pacat','--playback','--rate=48000','--channels=2','-d','nura_usb'],stdin=sp.PIPE)
        recv=sp.Popen(['pacat','--playback','--rate=48000','--channels=2','-d','nura_receiver','--volume=8192'],stdin=sp.PIPE)
        try:
            feed.stdin.write(block*48)
            feed.stdin.close()
            data=bytearray()
            while len(data)<12288 or not any(data):
                assert len(data)<131072 and select.select([relay.stdout],[],[],3)[0]
                chunk=os.read(relay.stdout.fileno(),4096)
                assert chunk
                data.extend(chunk)
                recv.stdin.write(chunk)
            assert len(data)%4==0
            recv.stdin.close()
            assert recv.wait(timeout=4)==0
        finally:
            feed.terminate()
            feed.wait(timeout=2)
            if recv.poll() is None:
                recv.terminate()
                recv.wait(timeout=2)
    finally:
        stop(relay)
    time.sleep(.2)
    assert 'nura_usb' not in pulse('list','short','sinks')
    print('PASS isolated SSH PCM, output-only FIFO, single listener, unload and retry',attempt+1)
pulse('unload-module',test)
