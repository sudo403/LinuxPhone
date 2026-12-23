"""Offline source overlay. Never invokes pmbootstrap, apk or a flasher."""
import gzip,hashlib,io,json,os,re,shutil,sys,tarfile
from pathlib import Path
from .installer import require,digest
ROOT=Path(__file__).resolve().parents[1]
REC=ROOT/'components/pmaports-oriole/device'
K='linux-postmarketos-gs101'
C='config-postmarketos-gs101.aarch64'
PROFILES=('diagnostic','development','hardened')
INPUT=Path(os.environ.get('ORIOLE_INPUTS',Path.home()/'Apps/LinuxPhone'))

def audit_config(text,opts):
    for key,v in opts.items():
        assigned=re.findall(r'^CONFIG_'+key+r'=(.*)$',text,re.M)
        require(assigned==[v] or (v=='n' and not assigned),'config '+key+' '+str(assigned))
    require('landlock' in re.search('^CONFIG_LSM=(.*)$',text,re.M)[1].split('"')[1].split(','),'LSM')

def configure(opts):
    keep=[]
    for line in (REC/K/C).read_text().splitlines():
        key=re.match(r'^(?:# )?CONFIG_(\w+)(?:=| is not set)',line)
        if not key or key[1] not in opts:
            keep.append(line)
    for k,v in sorted(opts.items()):
        require(re.fullmatch('[A-Z0-9_]+',k) and v in ('0','y','m','n'),'invalid config')
        keep.append(f'CONFIG_{k}={v}' if v!='n' else f'# CONFIG_{k} is not set')
    text='\n'.join(keep)+'\n'
    audit_config(text,opts)
    return text

def configs(target,name):
    require(name in PROFILES,'unknown profile')
    target.mkdir(mode=0o700)
    src=ROOT/'profiles'/(name+'.json')
    data=json.loads(src.read_text())
    require(data['name']==name and data['release'] is False,'invalid manifest')
    shutil.copyfile(src,target/'profile.json')
    shutil.copytree(REC/K,target/K)
    (target/K/C).write_text(configure(data['config']))
    return data

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha512').hexdigest()

def locks():
    archives={}
    for row in (ROOT/'archives.lock').read_text().splitlines():
        pin,name,url=row.split('\t')
        require(name not in archives and Path(name).name==name and url.startswith('https://'),'bad lock')
        p=INPUT/'distfiles'/name
        require(not p.is_symlink() and sha(p)==pin,'source mismatch '+name)
        archives[name]=pin
    return archives

def local_service(folder):
    name='oriole-system-1.9.0'
    base=ROOT/'components/oriole-system'
    # Source allowlist. The archived programs never enter the local tarball.
    paths=['Makefile','LICENSE','config/10-oriole-keep-names.link','config/oriole-video.js',
           'src/oriole-wifi-recovery','src/oriole-time','systemd/oriole-wifi-recovery.service',
           'systemd/oriole-time.service','systemd/oriole-time.timer']
    package=folder/(name+'.tar.gz')
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w',format=tarfile.USTAR_FORMAT) as archive:
        for item in paths:
            data=(base/item).read_bytes()
            entry=tarfile.TarInfo(name+'/'+item)
            entry.mode=0o755 if item.startswith('src/') else 0o644
            entry.size=len(data)
            archive.addfile(entry,io.BytesIO(data))
    package.write_bytes(gzip.compress(buf.getvalue(),mtime=0,compresslevel=9))
    a=folder/'APKBUILD'
    s=a.read_text()
    require(s.startswith('return 77') and s.count('@SHA512@')==1,'service template')
    a.write_text(s.split('\n',1)[1].replace('@SHA512@',sha(package)))

def enforce(folder,data):
    a=folder/'APKBUILD'
    s=a.read_text()
    anchor='make ARCH="$_carch" LLVM=1 olddefconfig'
    require(s.count(anchor)==1,'kernel recipe')
    rules=[anchor+' || return 1']
    for k,v in sorted(data['config'].items()):
        if v=='n':
            rules.append(f"if grep -q '^CONFIG_{k}=' .config; then return 1; fi")
        else:
            rules.append(f"grep -Fxq 'CONFIG_{k}={v}' .config || return 1")
    s=s.replace(anchor,'\n\t'.join(rules))
    s=re.sub(r'(?m)^[0-9a-f]{128}  '+re.escape(C)+'$',sha(folder/C)+'  '+C,s)
    # Never package the optional modem driver. Diagnostic uses built-ins only.
    for module in (['cpif','bcmdhd'] if data['name']=='diagnostic' else ['cpif']):
        lines=s.splitlines(True)
        for i,line in enumerate(lines):
            if line.startswith('\t\tM="$_'+module+'_dir"'):
                lines[i-1]=lines[i]=''
                if 'modules_install' in lines[i+1]:
                    lines[i+1]=''
        s=''.join(lines)
    s=re.sub(r'(?m)^(install|triggers)=.*\n','',s)
    # Separate module trees for profiles.
    s=s.replace('pkgrel=338','pkgrel='+str(339+PROFILES.index(data['name'])))
    a.write_text(s)
    for p in folder.iterdir():
        if p.suffix in ('.trigger','.pre-upgrade'):
            p.unlink()  # only in the new staging directory

def verify_recipes(target,archives):
    for recipe in target.glob('*/APKBUILD'):
        text=recipe.read_text()
        require(not re.search('allow-untrusted|--lax|devmem2|^return 77|@SHA512@',text,re.M),'unsafe recipe')
        for pin,name in re.findall('^([a-f0-9]{128})  (.*)$',text,re.M):
            require(Path(name).name==name,'source name')
            path=recipe.parent/name
            require((sha(path) if path.exists() else archives.get(name))==pin,'recipe '+name)

def prepare(target,name,archives):
    data=configs(target,name)
    enforce(target/K,data)
    if name!='diagnostic':
        for pkg in ['device-google-oriole','oriole-phosh','oriole-system']:
            shutil.copytree(REC/pkg,target/pkg)
        local_service(target/'oriole-system')
        soc=target/'soc-google-gs101'
        soc.mkdir()
        shutil.copyfile(ROOT/'profiles/soc.APKBUILD',soc/'APKBUILD')
    else:
        shutil.copyfile(ROOT/'profiles/init',target/'init')
    verify_recipes(target,archives)
    for item in ('archives.lock','sources.lock'):
        shutil.copyfile(ROOT/item,target/item)
    files=sorted(p for p in target.rglob('*') if p.is_file())
    hashes=''.join(digest(p.read_bytes())+'  '+str(p.relative_to(target))+'\n' for p in files)
    (target/'SHA256SUMS').write_text(hashes)
    return digest(hashes.encode())

if __name__=='__main__':
    cache=locks()
    print(len(cache),'verified source archives')
    for name in PROFILES:
        print(name,prepare(Path(sys.argv[1])/name,name,cache))
