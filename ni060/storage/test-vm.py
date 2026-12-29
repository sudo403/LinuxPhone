"""Boot the ext4 output of the new installer on ARM64 virt, offline and disk-only."""
from pathlib import Path
import json
import os
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
P = HERE.parents[4]
sys.path.insert(0, str(HERE.parents[1]/'ni050/generations'))
from run import boot, cpio, sha, require, KERNEL
import early

base = Path(sys.argv[1]).resolve()
results = Path(sys.argv[2]).resolve()
data = json.loads((base/'summary.json').read_bytes())
require(data['passed'] and not data['full'], 'Expected a passed NI-05.2 run.py')
user = P/'outputs/oriole-interactive-05.2/rescue'
boots = []
with tempfile.TemporaryDirectory(dir=results) as tmp:
    work = Path(tmp)
    vm = work/'vm'
    vm.mkdir()
    target = work/'target'
    def invoke(action, *args):
        return sp.check_output([sys.executable, '-IB', HERE/'nura_storage.py', action,
                                '--virtual', target, *args], text=True)

    def assets(root):
        return ['--rootfs',root,'--boot',user/'boot.img','--vendor-boot',user/'vendor_boot.img']

    lib = (base/'base/usr/lib/ld-musl-aarch64.so.1').read_bytes()
    bb = (base/'base/usr/bin/busybox').read_bytes()
    evidence = {'kernel':KERNEL, 'boots':boots, 'machine':'virt', 'type':'NI-06.0 ext4 + NI-05.2 mini'}
    def guest(testcase, launch=None):
        state = json.loads(invoke('status'))
        # spent never grants another try. Only the successful trial command does.
        slot = state['active']
        if launch is not None:
            require(state['phase']=='spent' and 'Одна попытка B' in launch, 'one trial expected')
            slot = 'B'
        root = data['images'][slot]
        require(state['slots'][slot]['root.sqfs']==root, 'unexpected root')
        files = {'init': (HERE/'vm-init').read_bytes(), 'bin/busybox':bb, 'bin/sh':bb,
                 'lib/ld-musl-aarch64.so.1':lib, 'lib/libc.musl-aarch64.so.1':lib,
                 'expected':f'slot={slot}\ntestcase={testcase}\nroot={root}\n'.encode()}
        initrd = vm/'initrd'
        initrd.write_bytes(cpio(files,graphics=True))
        disk = target/'userdata.ext4'
        disk.rename(vm/'disk.img')
        try:
            record = boot(P, vm, len(boots)+1, testcase, sha(initrd))
        except Exception:
            print((vm/f'boot-{len(boots)+1}.private').read_text(errors='replace')[-800:])
            raise
        finally:
            (vm/'disk.img').rename(disk)
        sp.run(['e2fsck','-fn',disk],capture_output=True,check=True)
        boots.append(dict(slot=slot,testcase=testcase,seconds=record['seconds'],filesystem='clean'))
        print(testcase,flush=True)

    invoke('install','--size-mib','256',*assets(base/'seed/A/root.sqfs'))
    guest('install-A')
    invoke('update',*assets(base/'seed/installed/nura_2.sqfs'))
    guest('trial-B', invoke('trial'))
    invoke('confirm')
    guest('stable-B')
    invoke('rollback')
    guest('rollback-A')
    # B now contains real OverlayFS changes. Reusing the slot must retain its old
    # layer offline without exposing those changes during the new trial.
    invoke('update',*assets(base/'seed/installed/nura_2.sqfs'))
    guest('retry-B', invoke('trial'))
    invoke('rollback')
    guest('cancel-A')

    (work/'initrd').write_bytes((base/'initrd').read_bytes())
    selector = early.Trial(work, data)
    evidence['early'] = selector.tests()
    evidence['early'].append(selector.before_init())
    (results/'virtual.json').write_text(json.dumps(evidence, indent=2)+'\n')
