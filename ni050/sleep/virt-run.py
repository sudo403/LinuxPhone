"""One bounded ARM64 PL031 wake test. QEMU virt only, no guest drive."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
P=HERE.parents[4]
LAB=P/'work/ni052/ufslab'
sys.path.insert(0,str(HERE.parents[1]/'oriole-safe-a2'))
from safe.lab_images import cpio


def result(log):
    marks=[x.strip() for x in log.splitlines() if x.startswith('NI052PM ')]
    if not marks or len(marks)!=5 or marks[-1]!='NI052PM PASS s2idle 0':
        raise ValueError(f'no complete wake evidence {marks}')
    if 'PM: suspend entry (s2idle)' not in log or 'PM: suspend exit' not in log:
        raise ValueError('missing PM transitions')
    if re.search(r'WARNING:|BUG:|Oops:|Kernel panic|NI052PM STOP',log):
        raise ValueError('kernel diagnostic')
    start=re.fullmatch(r'NI052PM preflight s2idle PL031 irq=(\d+)',marks[0])
    complete=re.fullmatch(r'NI052PM resume seconds=(\d+) irq=(\d+) success=1 fail=0',marks[3])
    if not start or not complete or int(start[1])==0 or start[1]!=complete[2] or not 5<=int(complete[1])<=9:
        raise ValueError('invalid cause, duration or counters')
    if marks[1]!='NI052PM stale count denied' or not re.fullmatch(r'NI052PM enter requested=5 count=\d+',marks[2]):
        raise ValueError('missing admission checks')
    return dict(scope='ARM64 virt PL031 only. No GS101 DT, RTC, PMIC, USB or physical tests.',
                source='PL031',irq=int(start[1]),duration_rtc_s=int(complete[1]),
                success=1,fail=0,signals=marks)


def negative_tests(log):
    cases=(log.replace('success=1','success=0'),log.replace('fail=0','fail=1'),
           log.replace('PM: suspend exit',''),log.replace('NI052PM stale count denied',''),
           log.replace('NI052PM PASS','NI052PM STOP'),log+'\nBUG: test\n',
           re.sub('PL031 irq=\\d+','PL031 irq=0',log),re.sub('seconds=\\d+','seconds=55',log))
    for invalid in cases:
        try:
            result(invalid)
        except ValueError:
            continue
        raise ValueError('invalid evidence passed')
    return len(cases)


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('objdir',type=Path)
    obj=parser.parse_args().objdir.resolve()
    kernel=obj/'arch/arm64/boot/Image'
    if not kernel.is_file() or kernel.is_symlink():
        raise ValueError('missing VM kernel')
    config=(obj/'.config').read_text()
    for key in ('SUSPEND','PM_SLEEP_DEBUG','RTC_DRV_PL031'):
        if f'CONFIG_{key}=y' not in config:
            raise ValueError(key)
    if re.search('^CONFIG_(PCI|SCSI|SCSI_UFSHCD|ARCH_EXYNOS|HIBERNATION)=[ym]',config,re.M):
        raise ValueError('not an isolated kernel')
    ndk=Path('/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin')
    LAB.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=LAB) as td:
        tmp=Path(td)
        sp.run([ndk/'aarch64-linux-android35-clang','-static','-Os','-s','-Wall','-Wextra',
                '-Werror',HERE/'virt-init.c','-o',tmp/'init'],check=True)
        ram=cpio({'init':(tmp/'init').read_bytes()})
        (tmp/'initrd').write_bytes(ram)
        cmd=['taskset','-c','8-15','bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
             '--ro-bind',P/'work/build2/hostdb','/','--ro-bind',P/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
             '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',kernel,'/tmp/Image',
             '--ro-bind',tmp/'initrd','/tmp/ram','--setenv','PATH','/usr/bin:/bin',
             '/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-accel','tcg,thread=single',
             '-smp','1','-m','192','-nodefaults','-display','none','-monitor','none','-nic','none',
             '-rtc','clock=vm,base=2026-01-01T00:00:00','-serial','stdio','-no-reboot',
             '-kernel','/tmp/Image','-initrd','/tmp/ram','-append',
             'console=ttyAMA0 earlycon=pl011,0x09000000 panic=-1 rdinit=/init loglevel=7 ni052_qemu_pl031=once']
        proc=sp.run(cmd,timeout=180,capture_output=True)
        log=(proc.stdout+proc.stderr).decode(errors='replace')
        (LAB/'pm.private').write_text(log)
        if proc.returncode:
            raise ValueError('QEMU failed')
        report=result(log)
        report.update(invalid_evidence_rejected=negative_tests(log),kernel=sha256(kernel.read_bytes()).hexdigest(),
                      initrd=sha256(ram).hexdigest(),outer_timeout_s=180)
        (LAB/'sleep.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report))


if __name__=='__main__':
    main()
