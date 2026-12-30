"""Build a private offline report and inventory. Never collect build directories."""
import fcntl, hashlib, json, os, shutil, subprocess as sp, sys
from pathlib import Path

n=Path(__file__).resolve().parent
w=n.parents[1]
p=w.parents[1]
o=p/'outputs/oriole-interactive-06.0'

def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def save(file,value):
    file.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n')

def profiles():
    shutil.copyfile(n/'nura-run',o/'nura-run')
    (o/'nura-run').chmod(0o700)
    common={'root.sqfs':digest(o/'userspace/rootfs.sqfs'),'modules.sqfs':digest(o/'native/modules.sqfs')}
    for slot in 'AB':
        d=o/('installed-'+slot)
        save(d/'manifest.json',common|{key:digest(d/key) for key in ('boot.img','vendor_boot.img')})

if __name__=='__main__':
    os.umask(0o077)
    lock=os.open(p,os.O_RDONLY)
    fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
    o.chmod(0o700)
    for path in o.rglob('*'):
        if path.is_symlink():
            raise ValueError(path)
    profiles()
    shutil.copyfile(n/'live.py',o/'live/transfer.py')
    sys.path.insert(0,str(n))
    from report import render
    for file in ('README.md','SOURCE_COMPARISON.md','BUILD_INSTRUCTIONS.md','REPORT-060.md','DEPENDENCIES.lock',
                 'userspace/HARDWARE.md','userspace/FACTORY_COMPATIBILITY.md',
                 'storage/INSTALLATION.md','storage/UPDATE_ARCHITECTURE.md','storage/nura_storage.py'):
        shutil.copyfile(n/file,o/file)
    for path in o.rglob('*'):
        if not (path.is_dir() or path.is_file()):
            raise ValueError(path)
        if path.suffix in {'.log','.rsa','.key','.pem'} and path.name!='test-public.pem':
            raise ValueError(path)
    rev=sp.check_output(['git','-C',n,'rev-parse','HEAD'],text=True).strip()
    (o/'REVISION').write_text(rev+'\n')
    files={}
    for path in sorted(o.rglob('*')):
        name=str(path.relative_to(o))
        if path.is_file() and name not in {'SHA256SUMS','manifest.json','index.html'}:
            files[name]={'bytes':path.stat().st_size,'sha256':digest(path)}
    if files['virtual/userdata.ext4']['sha256']!=json.loads((o/'vm/volume.json').read_text())['disk']:
        raise ValueError('VM disk mismatch')
    for profile in ['live','installed-A','installed-B','ufs']:
        for name,(sha,size) in json.loads((o/profile/'images.json').read_text()).items():
            if files[profile+'/'+name]!={'sha256':sha,'bytes':size}:
                raise ValueError(name)
    save(o/'manifest.json',dict(release='NI-06.0',revision=rev,device='oriole',physical_boot_tested=False,
         physical_install_enabled=False,distribution='private',sources=json.loads((o/'DEPENDENCIES.lock').read_text()),
         firmware='userspace/FIRMWARE_MANIFEST.json',services='userspace/SERVICES.json',
         forks='userspace/FORKS.json',files=files))
    render(o,rev,files)
    for name in ('manifest.json','index.html'):
        files[name]={'sha256':digest(o/name)}
    (o/'SHA256SUMS').write_text(''.join(files[name]['sha256']+'  '+name+'\n' for name in sorted(files)))
    print(len(files),'files',digest(o/'SHA256SUMS'))
