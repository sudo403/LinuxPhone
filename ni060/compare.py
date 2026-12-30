"""Export aggregate counts and reproducible inputs, never raw phone data."""
import collections, hashlib, json, re, subprocess as sp
from pathlib import Path
n=Path(__file__).resolve().parent
w=n.parents[1]
p=w.parents[1]
d=w/'donor'
o=p/'outputs/oriole-interactive-06.0'
recipes=d/'pmaports-oriole'
def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def save(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
def rev(repo):
    return sp.check_output(['git','-C',repo,'rev-parse','HEAD'],text=True).strip()
repos={name:dict(commit=rev(d/name)) for name in ('pixel6-nura-postmarketos-unofficial','pmaports-oriole')}
repos['oriole-packages']={'commit':json.loads((o/'reference/packages.json').read_text())['commit']}
tags={'linux-gs101':'7.3.11-r339','bcmdhd-gs101':'1.4','cpif-gs101':'1.1','libcamera-gs101':'0.8.0-r56','oriole-android-parts':'1.3.0'}
for file in sorted(d.glob('*.refs')):
    name=file.stem
    tag=tags.get(name)
    if not tag:
        tag=re.search('^pkgver=(.*)$',(recipes/'device'/name/'APKBUILD').read_text(),re.M)[1]
    refs=dict(reversed(line.split()) for line in file.read_text().splitlines())
    repos[name]=dict(commit=refs['refs/tags/v'+tag+'^{}'],tag='v'+tag)
for name,info in repos.items():
    info['url']='https://github.com/Rocho-EL-Locho/'+name
    if not re.fullmatch('[0-9a-f]{40}',info['commit']):raise ValueError(name)
forks={str(f.parent.relative_to(recipes)):digest(f) for f in sorted(recipes.glob('*/*/APKBUILD'))}
lock={'sources':repos,'recipes_sha256':forks,'base':'2e1dee5d6ac2a46c63d0b41ddcd24faf7a9d0c98',
      'reference_index':digest(p/'work/dependencies/oriole-packages/aarch64/APKINDEX.tar.gz'),
      'native_config':digest(o/'native/kernel.config'),'device_tree':digest(o/'native/gs101-oriole.dtb')}
save(n/'DEPENDENCIES.lock',lock)
save(o/'DEPENDENCIES.lock',lock)
if (o/'reference/gs101-oriole.dtb').read_bytes()!=(o/'native/gs101-oriole.dtb').read_bytes():
    raise ValueError('DTB')
def config(file):
    return dict(re.findall(r'^CONFIG_(\w+)=(.+)$',file.read_text(),re.M))
configs={name:config(p/'outputs'/('oriole-interactive-'+name)/'desktop/kernel.config') for name in ['05.1','05.2']}
configs.update({'04.4.1':config(p/'work/dependencies/rescue-base/kernel.config'),
    '05.2-WLAN':config(p/'outputs/oriole-interactive-05.2/connectivity/kernel.config'),
    'r339':config(recipes/'device/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64'),
    'NI-06.0':config(o/'native/kernel.config')})
rows={}
for name in set().union(*configs.values()):
    values={ver:c.get(name,'n') for ver,c in configs.items()}
    if len(set(values.values()))>1: rows[name]=values
save(o/'config-delta.json',rows)
packages=[]
for file in (o/'reference/installed.txt',o/'userspace/packages.txt'):
    packages.append(dict(line.split('=',1) for line in file.read_text().splitlines()))
a,z=packages
save(o/'package-delta.json',{name:[a.get(name),z.get(name)] for name in a.keys()|z.keys() if a.get(name)!=z.get(name)})
patterns=[b'Kernel panic',b'ufshcd',b'panfrost',b'gs101',b'ACPM',b'TMU',b'bcmdhd',b'Call trace:']
counts=collections.Counter()
for f in (p/'logs').rglob('*kmsg*.txt'):
    if not f.is_file() or f.is_symlink(): continue
    text=f.read_bytes().lower()
    counts['files']+=1
    for token in patterns:
        counts[token.decode()]+=int(token.lower() in text)
save(o/'historical-counts.json',counts)
print(len(repos),len(forks),len(rows),len(a),len(z),counts)
