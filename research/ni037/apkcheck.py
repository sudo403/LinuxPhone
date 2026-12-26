"""Native apk under qemu-user with no network and a disposable root."""
import json, tempfile, shutil, subprocess, os, fcntl, time
from pathlib import Path
from installer import OLD, HERE, P, sha

host=P/'work/ni02/mesa/host'
root=OLD/'root'
def main(d):
    target=d/'db'
    keys=target/'etc/apk/keys'
    keys.mkdir(parents=True)
    for key in (root/'etc/apk/keys').glob('*.pub'):shutil.copyfile(key,keys/key.name)
    repo=d/'repo/aarch64'
    repo.mkdir(parents=True)
    for row in json.loads((HERE.parent/'permanent-installation/download-provenance.json').read_text())['files']:
        src=OLD/'persistent/downloads'/row['name']
        assert sha(src)==row['sha256']
        shutil.copyfile(src,repo/src.name)
    (keys.parent/'repositories').write_text('/tmp/lab/repo\n')
    cmd=['bwrap','--unshare-all','--uid','0','--gid','0','--new-session','--die-with-parent','--clearenv',
         '--ro-bind',root,'/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--tmpfs','/run',
         '--tmpfs','/opt','--ro-bind','/usr/lib','/opt/hostlib','--ro-bind',host/'usr/lib','/opt/extra',
         '--ro-bind',host/'usr/bin/qemu-aarch64','/opt/qemu','--bind',d,'/tmp/lab','--setenv','PATH','/usr/bin:/bin',
         '/opt/hostlib/ld-linux-x86-64.so.2','--library-path','/opt/extra:/opt/hostlib','/opt/qemu']
    def apk(*args,fail=False):
        a=subprocess.run(cmd+['/usr/bin/apk','--root','/tmp/lab/db','--arch','aarch64','--no-network',*args],
                         capture_output=True,text=True,timeout=15)
        if (a.returncode!=0)!=fail:raise RuntimeError((args,a.returncode,a.stdout[-450:],a.stderr[-450:]))
        return a.stdout
    print(apk('--version'))
    print(apk('--initdb','add','tree'))
    assert 'tree' in apk('info','-e','tree') and 'musl' in apk('info','-e','musl')
    # Interrupt a real apk waiting on the isolated database lock, before mutation.
    def snapshot():
        return {str(f.relative_to(target)):sha(f) for f in target.rglob('*')
                if f.is_file() and not f.is_symlink() and f.name!='lock'}
    before=snapshot()
    locks=[target/'lib/apk/db/lock']
    locks[0].touch(exist_ok=True)
    with locks[0].open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with subprocess.Popen(cmd+['/usr/bin/apk','--root','/tmp/lab/db','--arch','aarch64',
                '--no-network','--wait','10','del','tree'],stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
            time.sleep(.8)
            if proc.poll() is not None:raise RuntimeError(proc.communicate())
            proc.terminate()
            proc.communicate(timeout=3)
    assert {k for k,_ in (set(before.items()) ^ set(snapshot().items()))} <= {'var/log/apk.log'} and 'tree' in apk('info','-e','tree')
    print('PASS interrupt with DB lock held, DB and package files unchanged except activity log')
    print(apk('upgrade'))
    print(apk('del','tree'))
    apk('info','-e','tree',fail=True)
    print(apk('add','tree'))
    print(apk('query','--format','json','--fields','name,version,installed-size','--recursive','tree','musl=1.2.6-r7'))
    tree=next(repo.glob('tree*.apk'))
    damaged=d/'bad.apk'
    damaged.write_bytes(tree.read_bytes()[:1024])
    apk('verify','/tmp/lab/bad.apk',fail=True)
    apk('verify','/tmp/lab/repo/aarch64/'+tree.name)
    index=repo/'APKINDEX.tar.gz'
    backup=index.read_bytes()
    index.write_bytes(backup[:256])
    # apk update can exit 0 after ignoring a bad local index. Check actual resolution.
    apk('del','tree')
    apk('add','tree',fail=True)
    keys.rename(keys.parent/'disabled')
    index.write_bytes(backup)
    try:apk('add','tree',fail=True)
    finally:(keys.parent/'disabled').rename(keys)
    print(apk('add','tree'))
    index.write_bytes(backup)
    assert 'tree' in apk('info','-e','tree')
    print('PASS trusted local index, tree + musl resolution, upgrade on same index, delete, reinstall, reject truncated apk/index')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:main(Path(tmp))
