"""Real dm-crypt and ext4 inside QEMU only. No key is sent from the host."""
from pathlib import Path
import argparse
import json
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run import BASE, CURRENT, KERNEL, boot, cpio, require, run, sha


def main(p, destination, baseline):
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=destination, prefix='encrypted-vm-'))
    print(tmp, flush=True)
    image = p/'work'/('ni050' if baseline else 'ni051')/'nura.sqfs'
    source = BASE if baseline else CURRENT
    require(sha(image) == source, 'reference mismatch')
    tools = p/'work/live/hostdb'
    root = tmp/'root'
    libs = ('cryptsetup','popt','uuid','blkid','devmapper','crypto','json-c','udev','econf','ucontext')
    run(tools/'lib/ld-musl-x86_64.so.1','--library-path',f'{tools}/lib:{tools}/usr/lib',
        tools/'usr/bin/unsquashfs','-p','1','-no-progress','-d',root,image,
        'usr/bin/cryptsetup','usr/bin/busybox','usr/lib/ld-musl-aarch64.so.1',
        *(f'usr/lib/lib{name}.so*' for name in libs))
    with (tmp/'blank').open('xb') as file:
        file.truncate(16*1024**2)
    run('mkfs.ext4','-F','-q','-O','^metadata_csum_seed,^orphan_file',tmp/'blank')
    bb = (root/'usr/bin/busybox').read_bytes()
    files = {'init':(HERE/'encrypted-init').read_bytes(),'bin/busybox':bb,'bin/sh':bb,
             'bin/cryptsetup':(root/'usr/bin/cryptsetup').read_bytes(),
             'blank':(tmp/'blank').read_bytes()}
    for lib in sorted((root/'usr/lib').iterdir()):
        require(lib.resolve().parent == root/'usr/lib', 'external library')
        files['lib/'+lib.name] = lib.read_bytes()
    files['lib/libc.musl-aarch64.so.1'] = files['lib/ld-musl-aarch64.so.1']
    (tmp/'initrd').write_bytes(cpio(files, graphics=True))
    seed = tmp/'seed'
    seed.mkdir()
    (seed/'nura051-virtual-only').touch()
    with (seed/'synthetic').open('xb') as file:
        file.truncate(48*1024**2)
    with (tmp/'disk.img').open('xb') as file:
        file.truncate(80*1024**2)
    run('mkfs.ext4','-F','-q','-O','^metadata_csum_seed,^orphan_file','-d',seed,tmp/'disk.img')
    digest = sha(tmp/'initrd')
    evidence = boot(p,tmp,1,'encrypted',digest)
    run('e2fsck','-fn',tmp/'disk.img')
    result = dict(kernel=KERNEL,base=source,initramfs=digest,boot=evidence,e2fsck='clean')
    (tmp/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(evidence)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('workspace',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--baseline',action='store_true')
    args = parser.parse_args()
    main(args.workspace.resolve(), args.output.resolve(), args.baseline)
