from pathlib import Path
import subprocess as sp,re,hashlib,concurrent.futures
base=Path('/home/diezel/Projects/pixel6-linux')
d=base/'distfiles'
d.mkdir(exist_ok=True)
urls={
'ffmpeg':'https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz',
'gst-plugins-base':'https://gstreamer.freedesktop.org/src/gst-plugins-base/gst-plugins-base-1.28.9.tar.xz',
'networkmanager':'https://github.com/NetworkManager/NetworkManager/archive/refs/tags/1.58.0.tar.gz',
'mesa':'https://archive.mesa3d.org/mesa-26.3.2.tar.xz',
'kdeconnect-kde':'https://download.kde.org/stable/release-service/26.08.3/src/kdeconnect-kde-26.08.3.tar.xz',
'plasma-camera':'https://download.kde.org/stable/release-service/26.08.3/src/plasma-camera-26.08.3.tar.xz',
'powerdevil':'https://download.kde.org/stable/plasma/6.8.4/powerdevil-6.8.4.tar.xz',
'qtsvg-everywhere-src':'https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/qtsvg-everywhere-src-6.12.1.tar.xz',
'pipewire':'https://gitlab.freedesktop.org/PipeWire/pipewire/-/archive/1.6.12/pipewire-1.6.12.tar.gz'}
items=[]
for p in sorted((base/'pmaports-oriole').glob('*/*/APKBUILD')):
 for h,f in re.findall('^([0-9a-f]{128})  ([a-zA-Z0-9._+-]+)$',p.read_text(),re.M):
  path=p.parent/f
  if path.is_file():
   print('local',f,hashlib.sha512(path.read_bytes()).hexdigest()==h,flush=True)
   continue
  m=re.fullmatch(r'(.+?)-(\d+\.\d+.*)\.tar\.(?:gz|xz)',f)
  if not m: print('missing',f);continue
  name,v=m.groups()
  if name in urls:url=urls[name]
  elif name in ['syn','paste','proc-macro2','quote','unicode-ident','rustc-hash']:url=f'https://static.crates.io/crates/{name}/{name}-{v}.crate'
  else:url=f'https://github.com/Rocho-EL-Locho/{name}/archive/refs/tags/v{v}.tar.gz'
  items.append((h,f,url))
def fetch(it):
 h,f,url=it
 path=d/f
 if not path.exists():
  result=sp.run(['curl','-fsSL','--proto','=https','--proto-redir','=https','--max-filesize','380000000','--max-time','360','--retry','1',url,'-o',str(path)+'.partial'])
  if result.returncode:print('failed',f,flush=True);return
  path=Path(str(path)+'.partial')
 with path.open('rb') as r: ok=hashlib.file_digest(r,'sha512').hexdigest()==h
 if ok and path!=d/f:path.rename(d/f)
 print('dist',f,ok,flush=True)
(d/'sources.tsv').write_text(''.join('\t'.join(i)+'\n' for i in items))
with concurrent.futures.ThreadPoolExecutor(3) as pool:list(pool.map(fetch,items))
