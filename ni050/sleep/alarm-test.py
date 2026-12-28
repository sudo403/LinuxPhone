"""Verify the S2MPG10 change in an isolated copy, with two C targets."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
P=HERE.parents[4]
K=P/'work/ni0441/linux'
LAB=P/'work/ni052/ufslab'
PATCH=HERE/'s2mpg10-alarm.patch'


def extract(source):
    return re.search(r'^static int s5m_check_pending_alarm_interrupt\(.*?^\}',source,re.M|re.S)[0]


def reg_enum(chip,scope):
    text=(K/f'include/linux/mfd/samsung/{chip}.h').read_text()
    return re.search(rf'^enum {scope} \{{.*?^\}};',text,re.M|re.S)[0]


def main():
    with TemporaryDirectory() as dir_name:
        tmp=Path(dir_name)
        src=Path('drivers/rtc/rtc-s5m.c')
        (tmp/src.parent).mkdir(parents=True)
        shutil.copy(K/src,tmp/src)
        before=(tmp/src).read_text()
        sp.run(['patch','--batch','--fuzz=0','-p1','-d',tmp,'-i',PATCH],check=True)
        after=(tmp/src).read_text()
        header=reg_enum('s2mpg10','s2mpg10_pmic_reg')+'\n'+reg_enum('s2mps14','s2mps14_reg')
        (tmp/'test.inc').write_text(header+'\n'+extract(before).replace('s5m_check_pending_alarm_interrupt',
                                     'old_pending')+'\n'+extract(after)+'\n')
        cc=Path('/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin')
        q=P/'work/ni02/mesa/host/usr/bin/qemu-aarch64'
        flags=['-O1','-I',tmp,'-Wall','-Werror',HERE/'alarm_test.c']
        sp.run(['clang',*flags,'-fsanitize=address,undefined','-fno-sanitize-recover=all','-o',tmp/'host'],check=True)
        sp.run([cc/'aarch64-linux-android35-clang',*flags,'-static','-o',tmp/'arm64'],check=True)
        host=sp.check_output([tmp/'host'],env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0'),text=True)
        arm=sp.check_output([q,tmp/'arm64'],env=dict(os.environ,LD_LIBRARY_PATH=str(q.parent.parent/'lib')),text=True)
        if host!=arm or not host.startswith('PASS '):
            raise ValueError('different results')
        report=dict(result=host.strip(),targets=['host ASan+UBSan','ARM64 QEMU user'],
                    source=hashlib.sha256(before.encode()).hexdigest(),
                    candidate=hashlib.sha256(after.encode()).hexdigest(),
                    scope='Synthetic register values only. No hardware test or release kernel modification.')
        LAB.mkdir(exist_ok=True)
        (LAB/'alarm-tests.json').write_text(json.dumps(report,indent=2)+'\n')
        print(host.strip())


if __name__=='__main__':
    main()
