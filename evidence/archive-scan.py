import tarfile,hashlib,re,collections,pathlib,json
P=pathlib.Path('/home/diezel/Projects/pixel6-linux/distfiles')
r=re.compile(rb'/dev/(?:disk/by-partlabel|block/by-name)|boot_lun_enabled|fastboot (?:flash|erase|format|set.active|stage)|(?:curl|wget) [^\n]{0,160}\|\s*(?:sudo\s+)?(?:ba)?sh\b|--allow-untrusted|StrictHostKeyChecking=no|/sys/fs/selinux/load|/dev/mem\b',re.I)
out=open('work/archive-hits.tsv','w')
for line in (P/'sources.tsv').read_text().splitlines():
 h,name,url=line.split('\t')
 c=collections.Counter()
 with (P/name).open('rb') as f: assert hashlib.file_digest(f,'sha512').hexdigest()==h
 with tarfile.open(P/name,mode='r|*') as tar:
  for t in tar:
   if t.name.startswith('/') or '..' in t.name.split('/'): c['badpath']+=1
   if not t.isfile():continue
   c['files']+=1
   f=tar.extractfile(t)
   while b:=f.read(1024*1024):
    if b.startswith(b'\x7fELF'):
     c['elf']+=1;print(name,t.name,'ELF',sep='\t',file=out)
    if b'\0' not in b:
     keys={m[0][:72].decode(errors='replace') for m in r.finditer(b)}
     if keys:c['hits']+=1;print(name,t.name,sorted(keys),sep='\t',file=out)
 print(name,json.dumps(c),flush=True)
