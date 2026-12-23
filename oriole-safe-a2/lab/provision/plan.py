import json,re,collections
from pathlib import Path
d=json.load(open('pkgs.json'))
rows=re.findall(r'Installing (\S+) \((\S+)\)',open('solve.log').read())
urls={a:f'https://dl-cdn.alpinelinux.org/alpine/edge/{a}' for a in ['main','community','testing']}
urls.update(nura='https://mirror.nura.eco/postmarketos/main',systemd='https://mirror.nura.eco/postmarketos/extra-repos/systemd/main')
data=[]
assert len(rows)==890
for n,v in rows:
 a=[m for m in d[n] if m['V']==v]
 assert a and all(m['C']==a[0]['C'] for m in a),n
 m=a[0]
 repo=m['repo']
 fn=n+'-'+v+'.apk'
 assert re.fullmatch(r'[a-zA-Z0-9._+~-]+',fn),fn
 data.append(dict(name=n,version=v,repo=repo,size=int(m['S']),installed=int(m['I']),checksum=m['C'],url=urls[repo]+'/aarch64/'+fn,path='repo/'+repo+'/aarch64/'+fn))
print(len(data),sum(m['size'] for m in data),sum(m['installed'] for m in data),collections.Counter(m['repo'] for m in data))
print([m['name'] for m in data if 'firmware' in m['name'] or 'openrc' in m['name']])
Path('plan.json').write_text(json.dumps(data,indent=1))
