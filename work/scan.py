import subprocess as sp,os,re,hashlib,collections,json,pathlib
P=pathlib.Path('/home/diezel/Projects/pixel6-linux')
rules={k:re.compile(v.encode(),re.I) for k,v in {
'blocks':r'/dev/(?:sd[a-z]|disk/by-partlabel|block/by-name|mmcblk)|boot_lun_enabled|fastboot (?:flash|erase|format|set.active|boot|stage)|\bdd (?:if|of)=|\b(blkdiscard|wipefs|mkfs|luksFormat)\b',
'physical':r'/dev/mem\b|devmem2|i2cset|i2ctransfer|gs101_speichern|\bwrmsr\b',
'network':r'\b(?:curl|wget|scp|ssh|rsync|nc|socat) |urlopen\(|requests\.(?:get|post)|\bconnect\(|\bAF_INET|git clone|\bhttps?://',
'privilege':r'--allow-untrusted|StrictHostKeyChecking=no|chmod [46]?[67]77|\beval\s|shell=True|LD_PRELOAD|NOPASSWD|\brm -rf |systemctl reboot|adb reboot|\bsetcap |\bbase64 -d'}.items()}
allrules=re.compile(b'|'.join(b'(?:'+r.pattern+b')' for r in rules.values()),re.I)
out=open('work/findings.tsv','w');m=open('work/inventory.tsv','w');summary={}
for d in sorted(P.glob('*/.git')):
 d=d.parent
 def git(*args):return sp.check_output(['git','-C',str(d),*args])
 files=git('ls-files','-s','-z').split(b'\0')[:-1]
 n=collections.Counter()
 for line in files:
  desc,path=line.split(b'\t',1);path=os.fsdecode(path);mode=desc.split()[0].decode()
  n[mode]+=1
  if mode=='160000':continue
  f=d/path
  data=os.fsencode(os.readlink(f)) if f.is_symlink() else f.read_bytes()
  n['bytes']+=len(data)
  kind='ELF' if data.startswith(b'\x7fELF') else 'binary' if b'\0' in data else 'text'
  n[kind]+=1
  fn=d.name+'/'+path
  print(hashlib.sha256(data).hexdigest(),mode,kind,fn,sep='\t',file=m)
  if kind!='text':continue
  n['lines']+=data.count(b'\n')
  if d.name in ('pmaports','linux-gs101') and not re.search('gs101|oriole|panfrost|max77759|max17042|ufs-sysfs|postmarketos-ui-phosh|google-tensor|edgetpu|abrolhos',path,re.I):continue
  n['matched_scope']+=1
  if not allrules.search(data): continue
  for i,l in enumerate(data.splitlines(),1):
   if not allrules.search(l):continue
   for k,r in rules.items():
    if r.search(l):
     n[k]+=1
     print(fn,i,k,sep='\t',file=out)
 summary[d.name]=[git('remote','get-url','origin').decode().strip(),git('log','-1','--format=%H %cI').decode().strip(),git('describe','--tags','--always').decode().strip(),n]
 print(d.name,len(files),n['ELF'],n['binary'],n['160000'],flush=True)
json.dump(summary,open('work/scan.json','w'),indent=2)
