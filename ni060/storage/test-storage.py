"""Exercise controller on private ordinary files. All faults are local to this run."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

here=Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import nura_storage as api

results=[]
build=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(dir=build) as directory:
    tmp=Path(directory)
    folder=tmp/'vm'
    disk=folder/api.DISK
    def check(label, cmd, *args, fail=False, host=False):
        r=sp.run([sys.executable,'-IB',here/'nura_storage.py',cmd,
                  *([] if host else ['--virtual',folder]),*args],text=True,capture_output=True)
        assert r.returncode==(2 if fail else 0), (label,r)
        results.append(label)
        return r.stdout

    for cmd in ('install','update','rollback','backup','restore'):
        check(cmd+' plan',cmd,'--dry-run',host=True)
        check(cmd+' physical stop',cmd,host=True,fail=True)
    check('GPT preflight','install','--dry-run','--layout',build/'fixture.txt',host=True)
    (tmp/'short').write_text((build/'fixture.txt').read_text()[:-20])
    check('broken capture stopped','install','--layout',tmp/'short','--dry-run',host=True,fail=True)

    # Minimal synthetic files here. Real SquashFS + ARM64 smoke lives in test-vm.py.
    assets=[]
    for option,name in api.NAMES.items():
        (tmp/name).write_bytes(api.SIGNATURE[name]+b'X'*4096)
        assets += ['--'+option.replace('_','-'),tmp/name]
    check('install dry','install','--dry-run',*assets)
    assert not folder.exists()
    def interrupted(cmd, *args):
        with patch.object(api.os,'rename',side_effect=OSError('test interruption')), \
             patch.object(sys,'argv',['nura',cmd,'--virtual',str(folder),*map(str,args)]), \
             redirect_stdout(StringIO()):
            assert api.main()==2
        results.append('interrupted '+cmd)
    interrupted('install','--size-mib','64',*assets)
    assert not folder.exists()
    check('install A','install','--size-mib','64',*assets)
    check('no reinstall','install',*assets,fail=True)
    check('no premature confirm','confirm',fail=True)
    check('no previous','rollback',fail=True)
    interrupted('backup')
    assert not (folder/'backup').exists()
    check('snapshot','backup')
    check('restore dry','restore','--dry-run')
    check('invalid dry confirm','confirm','--dry-run',fail=True)
    check('no backup overwrite','backup',fail=True)
    initial=api.digest(disk)
    manifest=tmp/'sha.json'
    manifest.write_text(json.dumps({name:api.digest(tmp/name) for name in api.SIGNATURE}))
    (tmp/'modules.sqfs').write_bytes(b'hsqs'+b'Z'*4096)
    check('wrong module digest','update',*assets,'--manifest',manifest,fail=True)
    check('missing modules','update',*assets[:-2],fail=True)
    with (tmp/'root.sqfs').open('ab') as f:
        for _ in range(65):
            f.write(b'X'*api.MIB)
    check('storage full','update',*assets,fail=True)
    assert api.digest(disk)==initial
    (tmp/'root.sqfs').write_bytes(b'hsqs'+b'B'*4096)
    with patch.object(api.os,'replace',side_effect=OSError('interrupted')), \
         patch.object(sys,'argv',['nura','update','--virtual',str(folder),*map(str,assets)]), \
         redirect_stdout(StringIO()):
        assert api.main()==2
    assert api.digest(disk)==initial
    results.append('interrupted publication')
    check('pending B','update',*assets)
    check('staging is not a backup','backup','--dry-run',fail=True)
    check('trial B','trial')
    check('budget empty','trial',fail=True)
    state=json.loads(check('A by default','status'))
    assert state['active']=='A' and state['phase']=='spent'
    check('cancel B','rollback')
    check('never select failed B','rollback',fail=True)
    api.diskcmd(disk, 'write boot.img /B/upper/preserved', True, tmp)
    check('retry B','update',*assets)
    assert api.diskcmd(disk,'cat /B/upper.1/preserved')==(tmp/'boot.img').read_bytes()
    assert b'preserved' not in api.diskcmd(disk,'ls /B/upper')
    results.append('retain old upper separately')
    check('second trial','trial')
    check('confirm B','confirm')
    assert json.loads(check('now B','status'))['active']=='B'
    check('selected A','rollback')
    assert json.loads(check('back on A','status'))['active']=='A'
    for name in ('root.sqfs','boot.img'):
        check('restore A','restore')
        assert api.digest(disk)==initial
        api.diskcmd(disk,'rm /A/'+name,True)
        if name=='root.sqfs':
            api.diskcmd(disk,'write root.sqfs /A/root.sqfs',True,tmp)
        check('failure '+name,'status',fail=True)
    check('restore clean','restore')
    check('new B','update',*assets)
    check('trial next B','trial')
    check('confirm next B','confirm')
    api.diskcmd(disk,'rm /B/root.sqfs',True)
    check('corrupt active','status',fail=True)
    check('rollback to healthy A','rollback')
    state=api.load(disk)
    assert state['active']=='A' and state['phase']=='stable'
    api.validate(disk,state,'A')
    check('restore healthy baseline','restore')
    (folder/api.SAVE).write_bytes(b'bad')
    check('truncated dry backup','restore','--dry-run',fail=True)
    check('truncated backup','restore',fail=True)
    assert api.digest(disk)==initial
    disk.unlink()
    disk.symlink_to(tmp/'boot.img')
    check('symlink denied','update',*assets,fail=True)
print(json.dumps({'passed':len(results),'scenarios':results},indent=2))
