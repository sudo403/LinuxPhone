import concurrent.futures,json,os,re,subprocess,pathlib,hashlib
P=pathlib.Path.home()/'Apps/LinuxPhone'
W=P/'work/ni03/desktop'
d=json.loads((P/'work/build2/pkgs.json').read_text())
urls={a:f'https://dl-cdn.alpinelinux.org/alpine/edge/{a}' for a in ['main','community','testing']}
urls.update(nura='https://mirror.nura.eco/postmarketos/main',systemd='https://mirror.nura.eco/postmarketos/extra-repos/systemd/main')
def get(row):
 n,v=row
 repo=next(p['repo'] for p in d[n] if p['V']==v)
 f=n+'-'+v+'.apk'
 path=W/'repo'/repo/'aarch64'/f
 url=urls[repo]+'/aarch64/'+f
 if not path.exists() and subprocess.run(['curl','--retry','2','--max-time','90','-LfsS',url,'-o',str(path)+'.part']).returncode:
  print('failed',f,flush=True);return
 if not path.exists():os.rename(str(path)+'.part',path)
 print(hashlib.sha256(path.read_bytes()).hexdigest(),url,flush=True)
with concurrent.futures.ThreadPoolExecutor(8) as ex:
 list(ex.map(get,re.findall(r'Installing (\S+) \((\S+)\)',(W/'plan').read_text())))
