"""Spin up virt with a dedicated, guest-only display and inspect QMP snapshots.
No host peripherals, persistent images, phone DT edits, or guest /dev/mem access.
Run after vm.sh init. Arguments are the Image and ram basenames and output dir.
"""
import hashlib,json,os,sys,time,subprocess as sp,tempfile
from pathlib import Path
from PIL import Image
p,x,w=[Path(os.environ[k]) for k in ('P','X','W')]
vm=x/'vm'
image,ram,out=sys.argv[1:]
assert all(Path(n).name==n and (vm/n).is_file() for n in (image,ram))
out=Path(out)
out.mkdir(exist_ok=True)
# 1 GiB guest RAM (virt) starts at 0x40000000. Reserve a private 16 MiB
# region within that machine's own RAM. No relation to a handset address.
base=0x76000000
width,height=1080,2400
stride=width*4
size=height*stride
dt=(w/'vm/fixture.dts').read_text()+f'''
/ {{
    reserved-memory {{
        #address-cells = <2>;
        #size-cells = <2>;
        ranges;
        labvideo: framebuffer@{base:x} {{
            reg = <0 {base:#x} 0 0x1000000>;
            no-map;
        }};
    }};
    chosen {{
        framebuffer-0 {{
            compatible = "simple-framebuffer";
            memory-region = <&labvideo>;
            width = <{width}>;
            height = <{height}>;
            stride = <{stride}>;
            format = "a8r8g8b8";
            status = "okay";
        }};
    }};
}};
'''
with tempfile.TemporaryDirectory(dir=x) as scratch:
    d=Path(scratch)
    sp.run([w/'kbuild/scripts/dtc/dtc','-qqq','-I','dts','-O','dtb','-o',d/'fb.dtb'],
           input=dt.encode(),check=True)
    append=(vm/'cmd').read_text().strip()
    if ram=='metrics':
        assert image=='Image' and append.count('rdinit=/init')==1
        append=append.replace('rdinit=/init','rdinit=/metrics')
    cmd=['timeout','--kill-after=2','2400','bwrap','--unshare-all','--die-with-parent','--new-session',
         '--clearenv','--ro-bind',p/'work/build2/hostdb','/','--dev','/dev','--proc','/proc',
         '--tmpfs','/tmp','--ro-bind',vm,'/vm','--bind',d,'/tmp/capture','--setenv','PATH','/usr/bin:/bin',
         '/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-accel','tcg,thread=multi',
         '-smp','2','-m','1024','-nodefaults','-no-reboot','-qmp','stdio','-serial',
         'file:/tmp/capture/serial','-display','none','-nic','none','-dtb','/tmp/capture/fb.dtb',
         '-kernel','/vm/'+image,'-initrd','/vm/'+ram,'-append','console=ttyAMA0 loglevel=7 '+append]
    q=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE)
    def request(name,**args):
        q.stdin.write(json.dumps({'execute':name,'arguments':args}).encode()+b'\n')
        q.stdin.flush()
        while True:
            answer=json.loads(q.stdout.readline())
            if 'return' in answer:return answer['return']
            if 'error' in answer:raise RuntimeError(answer)
    log=out/'screen-vm.log'
    try:
        assert 'QMP' in json.loads(q.stdout.readline())
        request('qmp_capabilities')
        frames=[]
        points=(10,22,39) if image=='Image-dummy' else (10,20,32) if ram=='metrics' else (10,55,175,301,900,1801) if os.environ.get('NI_SOAK')=='1' else (10,55,175,301)
        for beat in points:
            while not ((d/'serial').exists() and f'beat={beat} ' in (d/'serial').read_text(errors='replace')):
                if q.poll() is not None:raise RuntimeError('early QEMU exit')
                time.sleep(.1)
            # Capture only the dedicated guest scanout. This display has no
            # host window and no emulated QEMU VGA device.
            request('pmemsave',val=base,size=size,filename='/tmp/capture/frame')
            raw=(d/'frame').read_bytes()
            pic=Image.frombytes('RGB',(width,height),raw,'raw','BGRX')
            pic.save(out/f'screen-qemu-{beat}.png')
            print('QEMU guest display',beat,hashlib.sha256(raw).hexdigest(),flush=True)
            frames.append(pic.tobytes())
        request('quit');q.wait(timeout=10)
    finally:
        if q.poll() is None:q.terminate()
        q.wait(timeout=6)
        if (d/'serial').exists():log.write_bytes((d/'serial').read_bytes())
s=log.read_text()
assert s.count('Restarting system')==0 and 'NURA GUI respawn' not in s and f'beat={points[-1]} ' in s and 'TIMER guards OK' in s and s.count('screen=2')>=3
assert not any(k in s for k in ('BUG:','Kernel panic','Oops:','TIMER STOP'))
assert len(frames)==len(points) and frames[0]!=frames[-1]
assert all(bytes.fromhex('60e6d2') in raw for raw in frames)
if image=='Image-dummy':assert 'LOOPBACK PASS' in s
if ram=='metrics':
    samples=[line for line in s.splitlines() if 'NI02-VM-RAM sample=' in line]
    assert len(samples)==4
    for line in samples:
        row=dict(token.split('=') for token in line.split() if '=' in token)
        assert int(row['users'])>=4 and 0<int(row['pss_kib'])<=int(row['used_kib'])<int(row['total_kib'])
        print(line)
print('PASS SimpleDRM',image,points,'then QMP quit')
