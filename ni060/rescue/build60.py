"""Repack immutable NI-05.2 Rescue kernel with the NI-06.0 external PID 1."""
from pathlib import Path
from hashlib import sha256
import os
import fcntl
import subprocess
import sys
import tempfile
import shutil

here = Path(__file__).resolve().parent
project = here.parents[4]
previous = here.parents[1] / 'ni050/rescue'
sys.path.insert(0, str(previous))
import build

old = project / 'outputs/oriole-interactive-05.2/rescue'
work = project / 'work/ni060/rescue-build'
out = project / 'outputs/oriole-interactive-06.0/rescue'
kernel = {
    'Image': '729c91a01282232ee2163f40126d55c4de4627bac12eae754c306b00cd26e53d',
    'kernel.config': 'afeee9a222693dc6a4e07fd06eb3b078f8b7aae365bfa07fb2cc01da76045021',
    'gs101-oriole.dtb': 'bfec7b057f94295352684d965e517fd5d99d2c7c9c241bd665f47672d5098955',
}


def main():
    os.umask(0o077)
    lock = os.open(project, os.O_RDONLY | os.O_DIRECTORY)
    fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    subprocess.run([project/'nura-clean', '--check', '--need-gib', '1', '--destination', work], check=True)
    build.base = project / 'work/dependencies/rescue-base'
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    build.here = here
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        k = Path(tmp)
        boot = k / 'arch/arm64/boot'
        dt = boot / 'dts/exynos/google'
        dt.mkdir(parents=True)
        for name, dest in zip(kernel, [boot/'Image', k/'.config', dt/'gs101-oriole.dtb']):
            data = (old/name).read_bytes()
            build.require(sha256(data).hexdigest()==kernel[name], name)
            dest.write_bytes(data)
        build.build(k, k/'first', False)
        build.build(k, k/'second', False)
        for name in ['init','boot.img','vendor_boot.img','ram-overlays.img','images.json']:
            build.require((k/'first'/name).read_bytes()==(k/'second'/name).read_bytes(),name)
        print('PASS identical double build')
        for name in ['Image','init','bootconfig','generic.cpio.lz4','vendor.cpio.lz4',
                     'gs101-oriole.dtb','kernel.config','images.json','test-public.pem',
                     'boot.img','vendor_boot.img','ram-overlays.img','checks']:
            src=k/'first'/name
            if src.is_file():
                shutil.copyfile(src,out/name)
            else:
                shutil.copytree(src,out/name,dirs_exist_ok=True)


if __name__ == '__main__':
    main()
