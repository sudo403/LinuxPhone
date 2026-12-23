import hashlib,base64,struct,subprocess,zipfile,sys,json,re
from pathlib import Path
p=Path(sys.argv[1])
def check(condition,label):
 if not condition: raise ValueError(label)
n=p.stat().st_size
check(n==2996461745,'length')
s=Path('catalog.html').read_text()
url,expected=re.search(r'<tr id="oriolecp3a\.261005\.002\.a2">\s*<td>17\.0\.0 \(CP3A\.261005\.002\.A2, Dec 2026\)</td>\s*<td><a href="([^"]+)">Link</a></td>\s*<td>([a-f0-9]{64})</td>',s).groups()
check(url=='https://dl.google.com/dl/android/aosp/'+p.name,'Google row')
with p.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
check(actual==expected,'sha256')
print('SHA256 verified',actual)
report={'source':'https://developers.google.com/android/ota#oriole','url':url,'size_bytes':n,'sha256_published':expected,'sha256_computed':actual}
def kv(z,name):
 text=z.read(name).decode()
 return dict(l.split('=',1) for l in text.splitlines() if '=' in l)
with zipfile.ZipFile(p) as z:
 names=z.namelist()
 check(len(names)==len(set(names)),'duplicate entries')
 print(names)
 meta=kv(z,'META-INF/com/android/metadata')
 props=kv(z,'payload_properties.txt')
 print(props)
 check(meta['pre-device']=='oriole' and meta['post-build']=='google/oriole/oriole:17/CP3A.261005.002.A2/16701390:user/release-keys' and meta['post-build-incremental']=='16701390' and meta['post-security-patch-level']=='2026-10-05' and meta['post-timestamp']=='1792723369' and meta['ota-type']=='AB','target')
 check(not any(k in meta for k in ['pre-build','pre-build-incremental','ota-downgrade','ota-wipe','serialno']),'restrictions')
 check(props.get('POWERWASH','0')=='0' and props.get('SWITCH_SLOT_ON_REBOOT','1')=='1','install flags')
 report['metadata']=meta
 report['payload_properties']=props
 with z.open('payload.bin') as f:
  m=f.read(int(props['METADATA_SIZE']))
  h=hashlib.sha256(m)
  check(base64.b64encode(h.digest()).decode()==props['METADATA_HASH'],'metadata hash')
  while b:=f.read(8*1024*1024): h.update(b)
  check(f.tell()==int(props['FILE_SIZE']) and base64.b64encode(h.digest()).decode()==props['FILE_HASH'],'payload hash')
  report['payload_sha256_computed']=h.hexdigest()
 for member in names:
  if member!='payload.bin':z.read(member)
 print('ZIP CRC, FILE_HASH and METADATA_HASH OK')
 report['zip_crc']='OK'
 report['payload_integrity']='OK'
manifest=subprocess.check_output(['python3','manifest.py',p],text=True)
report['manifest_summary']=manifest.splitlines()
report['official_factory_reference']=Path('factory_ref.log').read_text().splitlines()
with open('pending.json','w') as f:json.dump(report,f,indent=2)
with p.open('rb') as f:
 f.seek(-6,2)
 sig,marker,comment=struct.unpack('<HHH',f.read(6))
 check(marker==65535 and 6<sig<=comment,'OTA footer')
 f.seek(-22-comment,2)
 end=f.read()
 check(end[:4]==b'PK\x05\x06' and end.count(b'PK\x05\x06')==1,'EOCD')
 Path('sign.der').write_bytes(end[-sig:-6])
 print('Signed bytes',n-comment-2)
 f.seek(0)
 cmd=['openssl','cms','-verify','-binary','-inform','DER','-in','sign.der','-nointern','-certfile','trusted0.pem','-CAfile','trusted0.pem','-purpose','any','-content','/dev/stdin','-out','/dev/null']
 with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
  left=n-comment-2
  while left:
   b=f.read(min(4*1024*1024,left))
   check(b,'truncated')
   proc.stdin.write(b)
   left-=len(b)
  proc.stdin.close()
  check(proc.wait()==0,'CMS not verified')
report['ota_whole_file_signature']='OpenSSL CMS verified with external trusted certificate from factory A2 system/etc/security/otacerts.zip'
Path('verified.json').write_text(json.dumps(report,indent=2)+'\n')
print('VERIFIED')
