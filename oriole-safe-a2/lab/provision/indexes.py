from pathlib import Path
import sys,os,subprocess,gzip,zlib,hashlib,base64,io,tarfile,shutil,json
sys.path.insert(0,'../fork')
from safe.ramdisk import split,member
keydir=Path(os.environ['P'])/'pmbootstrap/pmb/data/keys'
def validate(data,signed,expected):
    name=tarfile.open(fileobj=io.BytesIO(data)).getnames()[0]
    assert name=='.SIGN.RSA.'+expected
    Path('check.sig').write_bytes(member(data,name))
    subprocess.run(['openssl','dgst','-sha1','-verify',keydir/expected,'-signature','check.sig'],input=signed,check=True)
alpine='alpine-devel@lists.alpinelinux.org-616ae350.rsa.pub'
host='alpine-devel@lists.alpinelinux.org-6165ee59.rsa.pub'
nura='build.postmarketos.org.rsa.pub'
meta={}
for repo in ['host','nura','systemd','main','community','testing']:
    path=Path('host-index.gz' if repo=='host' else 'indices/'+repo+'.gz')
    sig,index=split(path.read_bytes())
    validate(sig,index,host if repo=='host' else nura if repo in ('nura','systemd') else alpine)
    text=member(gzip.decompress(index),'APKINDEX').decode()
    entries=[dict(line.split(':',1) for line in entry.splitlines() if ':' in line) for entry in text.strip().split('\n\n')]
    print(repo,len(entries))
    if repo=='host':
        apk=Path('apk-host.apk').read_bytes()
        sig,rest=split(apk)
        ctrl,data=split(rest)
        signed=rest[:-len(data)]
        validate(sig,signed,host)
        assert next(e for e in entries if e['P']=='apk-tools-static')['C']=='Q1'+base64.b64encode(hashlib.sha1(signed).digest()).decode()
        assert b'datahash = '+hashlib.sha256(data).hexdigest().encode() in member(ctrl,'.PKGINFO')
        payload=gzip.decompress(data)
        binary=member(payload,'sbin/apk.static')
        Path('check.sig').write_bytes(member(payload,'sbin/apk.static.SIGN.RSA.sha256.'+host))
        subprocess.run(['openssl','dgst','-sha256','-verify',keydir/host,'-signature','check.sig'],input=binary,check=True)
        Path('host/apk').write_bytes(binary)
        Path('host/apk').chmod(0o755)
    else:
        root=Path('repo')/repo/'aarch64'
        root.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,root/'APKINDEX.tar.gz')
        for e in entries:
            meta.setdefault(e['P'],[]).append(dict(e,repo=repo))
Path('pkgs.json').write_text(json.dumps(meta))
