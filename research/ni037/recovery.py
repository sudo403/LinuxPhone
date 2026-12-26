"""Rollback, backup and corruption exercises on private disposable file copies."""
import os, subprocess, tempfile, shutil, signal
from pathlib import Path
import installer as i

def refused(fn):
    try:fn()
    except (ValueError,OSError):return
    raise AssertionError('expected rejection')

def extract(disk,part):
    with i.regular(disk).open('rb') as f,part.open('xb') as out:
        f.seek(1048576)
        shutil.copyfileobj(f,out,1<<20)

def fsck(part,ok):
    a=subprocess.run(['e2fsck','-fn',i.regular(part)],capture_output=True,timeout=30)
    assert (a.returncode==0)==ok,(a.returncode,a.stdout[-160:])

def debug(part,cmd,write=False):
    args=['debugfs']+(['-w'] if write else [])+['-R',cmd,i.regular(part)]
    r=subprocess.run(args,capture_output=True,text=True,timeout=20,env=dict(os.environ,LC_ALL='C'))
    return r.stdout+r.stderr

def full(d):
    # A small independent ext4 for genuine ENOSPC, never a host mount.
    part=d/'tiny.ext4'
    with part.open('xb') as f:f.truncate(16<<20)
    subprocess.run(['mkfs.ext4','-q','-m','0',part],check=True)
    data=d/'data'
    data.write_bytes(os.urandom(1<<20))
    for n in range(22):
        r=debug(part,'write '+str(data)+' /part'+str(n),True)
        if 'Could not allocate block' in r:break
    else:raise AssertionError('missing full disk refusal')
    print('PASS ENOSPC disposable ext4 after',n,'MiB')
    fsck(part,True)

def test(d):
    origin=i.R/'simulation'
    for slot in ('A','B'):
        i.check(origin/slot)
        g=d/slot
        (g/'vm').mkdir(parents=True)
        for file in ['seal.json','root.sqfs','vm/disk.img','vm/credential.private','vm/full-result.json']:
            subprocess.run(['cp','--reflink=auto','--sparse=always','--',i.regular(origin/slot/file),g/file],check=True)
        i.check(g)
    a,b=d/'A',d/'B'
    i.activate(d,a)
    assert i.current(d)==a
    # Stop a child after staging but before the durable pointer switch.
    pid=os.fork()
    if pid==0:
        def interrupt(src,dest):
            assert dest==d/'active.json' and i.load(Path(src))['name']=='B'
            os.kill(os.getpid(),signal.SIGKILL)
        os.replace=interrupt
        i.activate(d,b)
        os._exit(2)
    assert os.waitstatus_to_exitcode(os.waitpid(pid,0)[1])==-signal.SIGKILL
    assert i.current(d)==a
    seal=i.load(b/'seal.json')
    i.put(b,'seal.json',dict(seal,abi='incompatible'))
    refused(lambda:i.activate(d,b))
    i.put(b,'seal.json',seal)
    assert i.current(d)==a
    i.activate(d,b)
    assert i.current(d)==b
    backup=d/'backup.img'
    assert i.backup(b,backup)==seal['upper']
    # Alter one byte in the ext4 superblock on the clone. Restore from a sealed backup.
    with (b/'vm/disk.img').open('r+b') as f:
        f.seek(1048576+1024+56)
        assert f.read(2)==b'\x53\xef'
        f.seek(-2,1)
        f.write(b'\0\0')
    refused(lambda:i.current(d))
    i.activate(d,a)
    assert i.current(d)==a
    part=d/'broken'
    extract(b/'vm/disk.img',part)
    fsck(part,False)
    refused(lambda:i.restore(b,a/'vm/disk.img'))
    i.restore(b,backup)
    extract(b/'vm/disk.img',d/'restored')
    fsck(d/'restored',True)
    assert 'Nura full-root persistent document' in debug(d/'restored','cat /data/home/lab/Desktop/persistent-proof.txt')
    i.activate(d,b)
    assert i.current(d)==b
    with (a/'root.sqfs').open('r+b') as f:f.write(b'bad!')
    refused(lambda:i.activate(d,a))
    assert i.current(d)==b
    alias=d/'alias'
    alias.symlink_to(backup)
    refused(lambda:i.sha(alias))
    refused(lambda:i.sha(Path('/dev/null')))
    refused(lambda:i.clone(backup,alias,seal['upper']))
    print('PASS partial update, ABI mismatch, hash refusal, damaged ext4, rollback, verified backup/restore, link/device rejection')
    full(d)
    assert i.current(origin)==origin/'B'

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=i.R) as tmp:test(Path(tmp))
