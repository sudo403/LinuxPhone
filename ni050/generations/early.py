"""Disposable A/B trial *before* the guest kernel, plus existing in-guest checks.
Not a Pixel bootloader. No user-supplied paths, executables, or targets.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import model
from run import boot, provision, require, sha, cpio

P = Path(__file__).resolve().parents[5]
LAB = P/'work/ni052/ufslab'
KERNEL = P/'work/ni03/virtual/arch/arm64/boot/Image'


def flush(path, value):
    tmp = path.with_suffix('.pending')
    with tmp.open('xb') as f:
        f.write(value)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    require(path.read_bytes()==value,'readback')


class Trial:
    """Same states as the reference selector. No private key kept on disk."""
    def __init__(self, directory, evidence):
        self.dir = directory
        self.evidence = evidence
        self.copies = [directory/'record0', directory/'record1']
        self.signer = Ed25519PrivateKey.generate()
        self.verifier = self.signer.public_key()
        for slot in 'AB':
            (directory/slot).mkdir()
            (directory/slot/'Image').write_bytes(KERNEL.read_bytes())
            (directory/slot/'initrd').write_bytes((directory/'initrd').read_bytes())
            (directory/slot/'sig').write_bytes(self.signer.sign(self.manifest(slot)))

    def manifest(self,slot):
        fields=['nura-virt-arm64/early-v1',slot,sha(self.dir/slot/'Image'),
                sha(self.dir/slot/'initrd'),self.evidence['images'][slot]]
        return json.dumps(fields,separators=(',',':')).encode()

    def verified(self,slot):
        try:
            self.verifier.verify((self.dir/slot/'sig').read_bytes(),self.manifest(slot))
        except (InvalidSignature, OSError, ValueError):
            return False
        return True

    @staticmethod
    def record(state):
        text=(state+'\n').encode()
        return state.encode()+b' '+hashlib.sha256(text).hexdigest().encode()+b'\n'

    def read(self):
        return tuple(next((s for s in model.STATES if path.read_bytes()==self.record(s)),None)
                     if path.is_file() and not path.is_symlink() else None for path in self.copies)

    def publish(self,state,copies=2):
        for path in self.copies[:copies]:
            flush(path,self.record(state))

    def choose(self,spend=2):
        pair=self.read()
        if pair==(model.PENDING,)*2:
            self.publish(model.SPENT,spend)
            if self.read()!=(model.SPENT,)*2:
                return model.RESCUE
        verified={slot for slot in 'AB' if self.verified(slot)}
        decision,expected=model.select(pair,verified,spend)
        require(self.read()==expected,'metadata readback')
        return decision

    def tests(self):
        records=[]
        for name in ('Image','initrd','sig'):
            candidate=self.dir/'B'/name
            good=candidate.read_bytes()
            self.publish(model.PENDING)
            flush(candidate,good[:-1])
            require(self.choose()=='A' and self.read()==(model.SPENT,)*2,'bad '+name)
            flush(candidate,good)
            require(self.choose()=='A','replenished trial')
            records.append('damaged-'+name+' denied, A retained')
        self.publish(model.PENDING)
        require(self.choose(1)==self.choose()==model.RESCUE,'torn publish')
        records.append('torn spend -> Rescue')
        self.publish(model.PENDING)
        flush(self.copies[0],b'bad')
        require(self.choose()==model.RESCUE,'bad copy')
        records.append('bad metadata -> Rescue')
        self.publish(model.PENDING)
        require(self.choose()=='trial' and self.choose()=='A','failed trial')
        records.append('no acknowledgement -> A')
        return records

    def before_init(self):
        """Inject *after* verification to exercise real guest failure before /init."""
        self.publish(model.PENDING)
        require(self.choose()=='trial','trial not armed')
        failed = self.dir/'fault.cpio'
        failed.write_bytes(cpio({'fault':b'no init program'}))
        # No virtual disk attached. The outer selector has already spent the try.
        cmd=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
             '--ro-bind',P/'work/build2/hostdb','/','--ro-bind',P/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
             '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',self.dir/'B/Image','/tmp/Image',
             '--ro-bind',failed,'/tmp/bad','--setenv','PATH','/usr/bin:/bin',
             '/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-accel','tcg,thread=single',
             '-smp','1','-m','384','-nodefaults','-display','none','-monitor','none','-nic','none',
             '-serial','stdio','-no-reboot','-kernel','/tmp/Image','-initrd','/tmp/bad',
             '-append','console=ttyAMA0 rdinit=/init panic=-1 loglevel=6']
        guest=sp.run(cmd,timeout=90,capture_output=True)
        log=guest.stdout.decode(errors='replace')
        (self.dir/'pre-init.private').write_text(log)
        require('Kernel panic' in log and ('Unable to mount root' in log or 'No working init' in log)
                and 'NI051 ' not in log,'unexpected failure')
        require(self.choose()=='A' and sha(self.dir/'A/Image')==sha(KERNEL)
                and sha(self.dir/'A/initrd')==sha(self.dir/'initrd'),'wrong fallback')
        return 'QEMU panic before /init, spent copy pair, verified A selected'


def main():
    os.umask(0o077)
    LAB.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=LAB) as directory:
        tmp=Path(directory)
        evidence=provision(P,tmp,baseline=True)
        selector=Trial(tmp,evidence)
        evidence['early']=selector.tests()
        evidence['early'].append(selector.before_init())
        print(evidence['early'],flush=True)
        # A is the same signed kernel/initrd pair used by run.boot.
        plan=('first','cut-part','bad-image','rollback','bad-upper','rollback','request',
              'failed-smoke','corrupt-budget','restore','request','commit','confirmed','previous','confirmed-a')
        for number,scenario in enumerate(plan,1):
            row=boot(P,tmp,number,scenario,evidence['initramfs'])
            evidence['boots'].append(row)
            print(number,scenario,row['signals'],flush=True)
        sp.run(['e2fsck','-fn',tmp/'disk.img'],check=True)
        evidence['filesystem']='clean'
        evidence['scope']='Virtual ARM64 Linux only. Early selector is external. No physical device.'
        flush(LAB/'early-tests.json',(json.dumps(evidence,indent=2)+'\n').encode())


if __name__=='__main__':
    main()
