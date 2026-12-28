"""Exercise actual arm64 ufshcd.c against four disposable QEMU UFS LUs.
No host /dev access in guest, no disk argument accepted, no raw media.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from tests import fixture
from layout import android, parse

HERE = Path(__file__).resolve().parent
P = HERE.parents[4]
sys.path.insert(0, str(HERE.parents[1]/"oriole-safe-a2"))
from safe.lab_images import cpio

def check(ok, message):
    if not ok:
        raise ValueError(message)

def run(case, image, tmp, out):
    command = ['nice','-n','15','bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
        '--ro-bind',P/'work/build2/hostdb','/','--ro-bind',P/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
        '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',image,'/tmp/Image',
        '--ro-bind',tmp/'initrd','/tmp/initrd','--setenv','PATH','/usr/bin:/bin']
    qemu = ['/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-accel','tcg,thread=single',
        '-smp','1','-m','256','-nodefaults','-display','none','-monitor','none','-nic','none',
        '-serial','stdio','-no-reboot','-kernel','/tmp/Image','-initrd','/tmp/initrd',
        '-append','console=ttyAMA0 earlycon=pl011,0x09000000 rdinit=/init panic=-1 loglevel=8',
        '-trace','enable=ufs_exec_*','-trace','enable=ufs_err_*','-trace','enable=ufs_process_uiccmd',
        '-trace','enable=scsi_req_parsed*','-trace','enable=scsi_disk_dma_command*',
        '-trace','enable=scsi_req_build_sense','-trace','enable=blk_co_pwritev',
        '-device','ufs,id=ufs0,serial=QEMU_TEST_ONLY']
    expected = {}
    for lun,names in enumerate(android.values()):
        disk = tmp/f'lun{lun}'
        content = fixture(4096, case if lun==0 else 'valid', names)
        if case == 'geometry' and lun==3:
            content.extend(bytes(4096))
        expected[disk] = sha256(content).hexdigest()
        disk.write_bytes(content)
        command.extend(['--ro-bind',disk,f'/tmp/lun{lun}'])
        qemu.extend(['-drive', f'if=none,id=d{lun},file=/tmp/lun{lun},format=raw,readonly=on',
                     '-device',f'ufs-lu,bus=ufs0,drive=d{lun},lun={lun}'])
    proc = sp.run(command + qemu, timeout=220, capture_output=True)
    check(all(sha256(d.read_bytes()).hexdigest()==digest for d,digest in expected.items()),'image changed')
    log=proc.stdout.decode(errors='replace')
    trace=proc.stderr.decode(errors='replace')
    (out/(case+'.console')).write_text(log)
    (out/(case+'.trace')).write_text(trace)
    check(proc.returncode==0 and 'NI052 VM PID1!' in log, 'guest did not complete, see private logs')
    check(not re.search('Oops:|BUG:|Kernel panic|WARNING:',log), 'kernel error')
    scsi = [(int(x,16),int(y,16)) for x,y in re.findall(
        r'ufs_exec_scsi_cmd .*?lun 0x(\w+), opcode 0x(\w+)',trace)]
    queries=[int(m,16) for m in re.findall(r'ufs_exec_query_cmd .*?opcode 0x(\w+)',trace)]
    check(all(0<=x<=3 and y in (0x12,0x88) for x,y in scsi),'unexpected command')
    check(queries[:1]==[6] and queries.count(6)==1 and queries.count(5)>0 and queries.count(1)==5
          and set(queries)=={6,5,1}, 'unexpected query')
    warnings=[line for line in trace.splitlines() if 'ufs_err_' in line]
    check(trace.count('ufs_exec_nop_cmd')==1 and warnings==[
        'ufs_err_invalid_register_offset Register offset 0x4c is invalid',
        'ufs_err_unsupport_register_offset Register offset 0x80 is not yet supported'],
        'unexpected UFS transport event')
    reads=[lun for lun,op in scsi if op==0x88]
    lbas=[(int(lun),int(lba)) for lun,lba in re.findall(
        r'scsi_req_parsed_lba .*?lun (\d+) tag \d+ command 136 lba (\d+)',trace)]
    allowed=[1,1023,2,3,4,5,1019,1020,1021,1022]
    blocks={'valid':40,'geometry':0,'primary_header':1,'backup_header':2,
            'primary_array':6,'backup_array':10}[case]
    units=range((blocks+9)//10)
    check(scsi==[(lun,op) for lun in units for op in [0x12]+[0x88]*(1+min(10,blocks-lun*10))],
          'unexpected SCSI sequence')
    senses=re.findall(r'scsi_req_build_sense target 0 lun (\d+) tag \d+ (.*)',trace)
    check(senses==[(str(lun),'key 0x06 asc 0x29 ascq 0x00') for lun in units],
          'only one power-on attention per queried LU')
    check(lbas==[(lun,lba) for lun in units for lba in [1]+allowed[:blocks-lun*10]],'LBA sequence')
    dma=re.findall(r'scsi_disk_dma_command_READ Read \(sector (\d+), count (\d+)\)',trace)
    check(dma==[(str(allowed[i%10]),'1') for i in range(blocks)],'DMA reads')
    check('blk_co_pwritev ' not in trace and 'scsi_disk_dma_command_WRITE' not in trace, 'unexpected write')
    check(re.findall(r'ufs_process_uiccmd uiccmd 0x(\w+)',trace)==['16'],'link startup')
    if case=='valid':
        result=parse(log.splitlines(),virtual=True)
        check([d["android_exact"] for d in result["disks"]]==[[k] for k in android], 'LU inventory')
        (out/'virtual-geometry.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    else:
        check('NI050 STOP inventory' in log and 'NI050 COMPLETE' not in log,'failure did not stop')
    return dict(case=case, queries=queries, scsi_inquiry=len(scsi)-len(reads),read16=len(reads),
                dma_blocks=len(dma), power_on_ua=len(senses),mmio_warnings=warnings,
                read_lbas=lbas,changed_disks=0, sha256=list(expected.values()), result='QEMU PASS')

def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('objdir',type=Path)
    cli=args.parse_args()
    base=P/'work/ni052/ufslab'
    image=cli.objdir.resolve()/'arch/arm64/boot/Image'
    check(image.is_file() and not image.is_symlink(),'not a guest Image')
    cfg=(cli.objdir/'.config').read_text()
    check('CONFIG_SCSI_UFSHCD_PCI=y' in cfg and 'CONFIG_SCSI_UFS_EXYNOS=y' not in cfg,
          'QEMU-only kernel required')
    out=base/'vm'
    out.mkdir(exist_ok=True,mode=0o700)
    ndk=Path('/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin')
    with TemporaryDirectory(dir=base) as td:
        tmp=Path(td)
        sp.run([ndk/'aarch64-linux-android35-clang','-static','-nostdlib',HERE/'vm-init.S',
                '-o',tmp/'init'],check=True)
        (tmp/'initrd').write_bytes(cpio({'init':(tmp/'init').read_bytes()}))
        results=[run(case,image,tmp,out) for case in ('valid','geometry','primary_header','backup_header',
                                                      'primary_array','backup_array')]
        report=dict(kernel_sha256=sha256(image.read_bytes()).hexdigest(),tests=results,
                    scope='PCI UFS model, synthetic media only. No GS101 PHY, PMU, S2MPU or hardware.')
        (out/'vm-ufs.json').write_text(json.dumps(report,indent=2)+'\n')
        print('QEMU PASS',[(r['case'],r['read16']) for r in results])

if __name__=='__main__':
    main()
