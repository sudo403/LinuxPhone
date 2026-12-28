"""Offline cross-build and QEMU smoke test. Never modifies a system image."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tarfile

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from check_source import inspect_sources, project, recipe, verify

ndk = Path('/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64')
mirrors = {'systemd':'https://mirror.nura.eco/postmarketos/extra-repos/systemd/main'}
for name in ['main','community','testing']:
    mirrors[name] = 'https://dl-cdn.alpinelinux.org/alpine/edge/'+name


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def headers(root, cache, fetch):
    """Use the pinned contents only, no APK scripts, executables or installation."""
    for line in (here/'headers.lock').read_text().splitlines():
        digest, item = line.split()
        repo, filename = item.split('/')
        verify(re.fullmatch(r'[\w.+~-]+\.apk',filename) and repo in mirrors, 'APK path')
        rel = Path('repo')/repo/'aarch64'/filename
        paths = [cache/filename, project/'work/build2'/rel, here.parents[2]/rel]
        path = next((p for p in paths if p.is_file()),paths[0])
        if not path.exists() and fetch:
            cache.mkdir(mode=0o700, exist_ok=True)
            verify(not path.is_symlink(), 'cache symlink')
            url = mirrors[repo]+'/aarch64/'+filename
            sp.run(['curl','-fsSL','--proto','=https','--max-time','90','-o',path,url],check=True)
        verify(sha(path)==digest, filename)
        with tarfile.open(path,'r:gz',ignore_zeros=True) as apk:
            for entry in apk:
                name = entry.name
                if not (name.startswith(('usr/include/','usr/lib/pkgconfig/','usr/share/pkgconfig/',
                                         'usr/share/wayland-protocols/'))
                        or (name.endswith('.h') and name.startswith('usr/lib/'))
                        or re.fullmatch(r'usr/lib/(lib[^/]+\.so|S?crt.*\.o|lib(crypt|m|pthread|dl|rt)\.a)',name)):
                    continue
                if entry.isfile() or (entry.issym() and not os.path.isabs(entry.linkname)):
                    apk.extract(entry,root,filter='data')


def needed(files):
    info = sp.check_output(['readelf','-d',*files],text=True)
    return set(re.findall(r'NEEDED.*?\[(.*?)\]',info))


def libraries(image, root):
    """Read libraries directly from the target SquashFS, including all symlink targets."""
    host = project/'work/live/hostdb'
    def extract(*names):
        sp.run([host/'lib/ld-musl-x86_64.so.1','--library-path',f'{host}/usr/lib:{host}/lib',
                host/'usr/bin/unsquashfs','-p','1','-no-progress','-f','-d',root,image,*names],
               check=True,stdout=sp.DEVNULL)

    extract('usr/lib/ld-musl-aarch64.so.1','usr/share/glib-2.0/schemas/gschemas.compiled',
            'usr/libexec/phosh','usr/lib/libphosh-0.45.so.0')
    (root/'lib').symlink_to('usr/lib')
    lib = root/'usr/lib'
    extra = ['libgcc_s.so.1','libedataserver-1.2.so','libecal-2.0.so','libical.so','libicalss.so',
             'libicalvcal.so','libical-glib.so','libxml2.so','libpangoft2-1.0.so','libp11-kit.so',
             'libpangocairo-1.0.so','libharfbuzz.so','libcairo-gobject.so','libgck-1.so','libz.so']
    extract(*['usr/lib/'+s+'*' for s in extra])
    todo = [root/'usr/libexec/phosh',lib/'libphosh-0.45.so.0']
    seen = set()
    while todo:
        group = needed(todo) - seen
        seen.update(group)
        todo = []
        missing = []
        for name in sorted(group):
            verify(re.fullmatch(r'[a-zA-Z0-9._+-]+',name),'ELF dependency')
            sub = 'pulseaudio/' if name.startswith('libpulsecommon') else ''
            path = lib/sub/name
            todo.append(path)
            if not path.exists():
                missing.append('usr/lib/'+sub+name+'*')
        if missing:
            extract(*missing)
        for _ in range(4):
            broken = [p.resolve().relative_to(root) for p in todo if p.is_symlink() and not p.exists()]
            if not broken:
                break
            extract(*broken)
        verify(all(p.is_file() and p.resolve().is_relative_to(lib) for p in todo),'runtime library')
    print('PASS ARM64 dynamic dependencies',len(seen),flush=True)


def compare(base, test):
    def public(file):
        table = sp.check_output(['readelf','--dyn-syms','-W',file],text=True)
        exports = set()
        for line in table.splitlines():
            fields = line.split()
            if (len(fields)>=8 and fields[4] in ('GLOBAL','WEAK') and fields[5]=='DEFAULT'
                    and fields[6] not in ('UND','ABS')):
                exports.add((fields[3], fields[7]))
        return exports
    deps = needed([base])
    verify(len(deps)>0 and deps==needed([test]),'different NEEDED')
    exported = public(base)
    verify(exported and exported==public(test),'different public symbols')
    for file in (base,test):
        if file.name.startswith('libphosh'):
            verify('LIBPHOSH_0_45_0' in sp.check_output(['readelf','-V',file],text=True),'ABI version')
            verify('[libphosh-0.45.so.0]' in sp.check_output(['readelf','-d',file],text=True),'SONAME')
    verify('AArch64' in sp.check_output(['readelf','-h',test],text=True),'architecture')
    return dict(original_sha256=sha(base),test_sha256=sha(test),needed=len(deps),
                public_symbols=len(exported),excluding_absolute_symbols=True)


def sandbox(dest, script):
    code = dest/'cross52'
    sp.run(['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
            '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
            '--symlink','usr/lib','/lib64','--ro-bind',ndk,'/llvm','--ro-bind',dest,'/input',
            '--ro-bind',code/'sysroot','/sysroot','--bind',code/'out','/out',
            '--ro-bind',here,'/swipe','--ro-bind',recipe.parent,'/ports',
            '--ro-bind',dest/'runtime','/arm','--ro-bind',project/'work/ni02/mesa/host','/qemu',
            '--ro-bind','/etc/fonts','/etc/fonts','--dev','/dev','--proc','/proc',
            '--tmpfs','/tmp','--chdir','/tmp','--setenv','PATH','/usr/bin:/llvm/bin',
            '--setenv','HOME','/tmp','--setenv','LC_ALL','C.UTF-8','--setenv','CCACHE_DISABLE','1',
            '--setenv','SOURCE_DATE_EPOCH','1797858977','/bin/bash','/input/cross52/'+script],check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('image',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('cache',type=Path)
    parser.add_argument('--fetch',action='store_true')
    a = parser.parse_args()
    dest = a.dest.resolve()
    verify(not dest.exists(),'fresh private directory required')
    dest.mkdir(mode=0o700)
    code = dest/'cross52'
    root = code/'sysroot'
    out = code/'out'
    out.mkdir(parents=True)
    root.mkdir()
    inspect_sources(a.archive,dest/'inspection2')
    with tarfile.open(a.archive,'r:xz') as source:
        source.extractall(dest,filter='data')
    headers(root,a.cache,a.fetch)
    runtime = dest/'runtime'
    libraries(a.image.resolve(),runtime)
    shutil.copytree(runtime/'usr/lib',root/'usr/lib',symlinks=True,dirs_exist_ok=True)
    (root/'lib').symlink_to('usr/lib')
    lib = root/'usr/lib'
    for path in sorted(lib.glob('lib*.so.*')):
        link = lib/(path.name.split('.so.')[0]+'.so')
        if not link.exists() and not link.is_symlink():
            link.symlink_to(path.name)
    for name,text in scripts.items():
        (code/name).write_text(text)
    (code/'cc').chmod(0o755)
    sandbox(dest,'build.sh')
    sandbox(dest,'armtest.sh')
    report = {'shell':compare(runtime/'usr/libexec/phosh',out/'phosh'),
              'library':compare(lib/'libphosh-0.45.so.0',out/'libphosh-0.45.so.0'),
              'gtk_fixture':{'requests':28,'negative':17},'phoc_login_tested':False,
              'installed':False}
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))


scripts = {
    'cc': r"""#!/bin/bash
set -eu
cc=(/usr/bin/clang --target=aarch64-linux-musl --sysroot=/sysroot -fPIC -fstack-protector-strong)
for arg; do
 case "$arg" in -c|-E|-S|--version|-v|-dumpmachine) exec "${cc[@]}" "$@";; esac
done
start=(-pie /sysroot/usr/lib/Scrt1.o)
for arg;do [[ $arg == -shared ]] && start=(); done
exec "${cc[@]}" --ld-path=/llvm/bin/ld.lld -nostdlib -Wl,-z,relro,-z,now,--threads=1 "${start[@]}" /sysroot/usr/lib/crti.o "$@" -L/sysroot/usr/lib -lc -l:libgcc_s.so.1 /sysroot/usr/lib/crtn.o
""",
    'arm.ini': r"""[binaries]
c = '/input/cross52/cc'
ar = '/llvm/bin/llvm-ar'
strip = '/llvm/bin/llvm-strip'
pkg-config = '/usr/bin/pkg-config'
[host_machine]
system = 'linux'
cpu_family = 'aarch64'
cpu = 'armv8-a'
endian = 'little'
[properties]
needs_exe_wrapper = true
sys_root = '/sysroot'
pkg_config_libdir = ['/sysroot/usr/lib/pkgconfig', '/sysroot/usr/share/pkgconfig']
""",
    'build.sh': r"""#!/bin/bash
set -eu
ulimit -c 0
cd /tmp
cp -r /input/phosh-0.59.0 phosh
cd phosh
for p in /ports/{firefox-esr,oo7}.patch /swipe/free-space.patch; do
 patch --batch -p1 --fuzz=0 <"$p"
done
cmp src/lockscreen.c /input/inspection2/src/lockscreen.c
trap 'cp -f build/meson-logs/meson-log.txt /out/meson.log || true' EXIT
meson setup --prefix=/usr --libdir=lib --buildtype=release --cross-file=/input/cross52/arm.ini --wrap-mode=nodownload -Dphoc_tests=disabled -Dtests=false -Dquick-setting-plugins=false -Dlockscreen-plugins=false -Dstatus-icon-plugins=false -Db_pie=true build
ninja -j2 -C build src/libphosh-0.45.so.0 src/phosh
cp build/src/libphosh-0.45.so.0 build/src/phosh /out/
""",
    'armtest.sh': r"""#!/bin/bash
set -euo pipefail
ulimit -c 0
export PKG_CONFIG_SYSROOT_DIR=/sysroot PKG_CONFIG_LIBDIR=/sysroot/usr/lib/pkgconfig:/sysroot/usr/share/pkgconfig
/input/cross52/cc -I/input/inspection2 -std=c11 -Wall -Wextra -Werror -O2 /swipe/test-touch.c -o /tmp/arm-touch $(pkg-config --cflags --libs gtk+-3.0 libhandy-1)
file /tmp/arm-touch
touch /tmp/nura-swipe-test
cat >/tmp/vm <<'VM'
#!/bin/bash
set -eu
export LD_LIBRARY_PATH=/qemu/usr/lib
exec /qemu/usr/bin/qemu-aarch64 -L /arm -U LD_LIBRARY_PATH -E GIO_USE_VFS=local -E GIO_MODULE_DIR=/tmp -E GSETTINGS_BACKEND=memory -E GDK_BACKEND=x11 -E NO_AT_BRIDGE=1 -E GSETTINGS_SCHEMA_DIR=/arm/usr/share/glib-2.0/schemas "$@"
VM
chmod 700 /tmp/vm
/tmp/vm /arm/usr/libexec/phosh --version
if [[ -f /out/phosh ]]; then /tmp/vm /out/phosh --version; fi
xvfb-run -a -s '-screen 0 1024x1200x24 -nolisten tcp' /tmp/vm /tmp/arm-touch
""",
}


if __name__=="__main__":
    main()
