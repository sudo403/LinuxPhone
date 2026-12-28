"""Pinned musl userspace in a separate executable, never linked into PID 1."""
import gzip,hashlib,io,os,subprocess as sp
from pathlib import Path
from elftools.elf.elffile import ELFFile
from safe.lab_images import cpio
from safe.installer import require
src=Path(__file__).resolve().parent
def runtime(app):
    root=Path(os.environ.get('NI_MESA',Path.home()/'Apps/LinuxPhone/work/ni02/mesa'))/'runtime'
    files={'bin/nura-graphics':app}
    for line in (src/'mesa/mesa-runtime.sha256').read_text().splitlines():
        checksum,name=line.split()
        file=root/name
        require(file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(root.resolve()),name)
        data=file.read_bytes()
        require(hashlib.sha256(data).hexdigest()==checksum,name)
        files[name]=data
    require(len(files)==11,'runtime set')
    names={Path(k).name for k in files}|{'libc.musl-aarch64.so.1'}
    for name,data in files.items():
        elf=ELFFile(io.BytesIO(data))
        require(elf['e_machine']=='EM_AARCH64' and elf['e_type']=='ET_DYN',name)
        if name.startswith('bin/'):
            require([s.get_interp_name() for s in elf.iter_segments() if s['p_type']=='PT_INTERP']==['/lib/ld-musl-aarch64.so.1'],'runtime linker')
        for tag in elf.get_section_by_name('.dynamic').iter_tags('DT_NEEDED'):
            require(tag.needed in names,'unresolved '+tag.needed)
    return files
def build_app(target):
    exe=target/'nura-graphics'
    sp.run(['bash',src/'gpu-cc.sh','-std=gnu11','-Wall','-Wextra','-Werror',src/'gpu.c','-o',exe],check=True)
    return exe.read_bytes()
def archive(init,app,extra=None):
    return gzip.decompress(cpio({'init':init,**runtime(app),**(extra or {})},graphics=True))
