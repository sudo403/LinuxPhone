"""Small release gate for this ARM64 toolchain. Fail closed if code generation changes."""
from pathlib import Path
import re
import subprocess
import sys

LLVM = Path('/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin')
PAN = Path('drivers/gpu/drm/panfrost')


def offsets(out):
    result = {}
    for obj, fn, call, op in (
        ('drv', 'panfrost_probe', 'of_device_get_match_data', 'str'),
        ('device', 'panfrost_device_init', 'of_count_phandle_with_args', 'ldr'),
        ('devfreq', 'panfrost_devfreq_init', 'of_device_is_compatible', 'ldr'),
    ):
        for path in (PAN / f'panfrost_{obj}.o', Path('vmlinux')):
            asm = subprocess.check_output([LLVM/'llvm-objdump', '-dr', '--disassemble-symbols='+fn,
                                           out/path], text=True)
            # In .o the call target appears on the relocation line, in vmlinux on bl.
            reg = 'x0' if op == 'str' else r'x\d+'
            matches = re.findall(r'\b'+call+r'>?\s*\n[^\n]*\b'+op+r'\s+'+reg+
                                 r', \[x\d+, #(0x[0-9a-f]+)\]', asm)
            if len(matches) != 1:
                raise ValueError(f'check comp manually: {path} {fn}')
            result[f'{path.name} {fn} {op}'] = matches[0]
    if len(set(result.values())) != 1:
        raise ValueError(f'inconsistent comp: {result}')
    return result


def check(out):
    pin = Path(__file__).with_name('kernel.inputs')
    if (out.parent/'inputs.sha256').read_bytes() != pin.read_bytes():
        raise ValueError('source/config mismatch')
    subprocess.run(['sha256sum', '--strict', '--quiet', '-c', out.parent/'physical.sha256'],
                   cwd=out, check=True)
    members = set(subprocess.check_output([LLVM/'llvm-ar','t','vmlinux.a'], cwd=out,text=True).splitlines())
    pan = sorted((out/PAN).glob('panfrost_*.o'))
    if len(pan)!=10 or any(str(f.relative_to(out)) not in members for f in pan):
        raise ValueError('Panfrost object set')
    config_time = (out/'include/generated/autoconf.h').stat().st_mtime_ns
    for obj in pan:
        cmd = obj.with_name('.'+obj.name+'.cmd').read_text()
        if '/linux/'+str(PAN/'panfrost_device.h') not in cmd or obj.stat().st_mtime_ns < config_time:
            raise ValueError(obj.name)
    print('PASS pinned clean inputs, Image, DTB, vmlinux, Panfrost x10 in vmlinux.a')
    for where, value in offsets(out).items():
        print(where, 'comp', value)


if __name__ == '__main__':
    check(Path(sys.argv[1]).resolve())
