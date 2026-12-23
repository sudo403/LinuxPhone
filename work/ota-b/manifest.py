from pathlib import Path
import sys,struct,subprocess,re,json,ast
path=Path(sys.argv[1])
with path.open('rb') as f:
 f.seek(4359)
 magic,major,n,sig=struct.unpack('>4sQQI',f.read(24))
 assert magic==b'CrAU' and n+sig+24==51097
 manifest=f.read(n)
print('major',major,'metadata',n,'signature',sig)
s=subprocess.check_output(['protoc','--decode=chromeos_update_engine.DeltaArchiveManifest','update17.proto'],input=manifest).decode()
ref=json.loads(Path('../fork/evidence/stock.json').read_text())
for section in re.findall('^partitions \\{\n(.*?)^\\}',s,re.S|re.M):
 name=re.search(r'partition_name: "(.*?)"',section)[1]
 h=re.search('new_partition_info \\{\n    size: (\\d+)\n    hash: (.+)\n',section)
 size=int(h[1]);checksum=ast.literal_eval('b'+h[2]).hex()
 status='old' if 'old_partition_info' in section else 'full'
 if name in ref:
  a,b,*_=ref.pop(name)
  print(name,size,status,checksum,'matches_factory' if (size,checksum)==(a,b) else 'different')
 else:print(name,size,status)
print("not_listed_directly",list(ref))
assert list(ref)==["pvmfw"]
print('\n'.join(row for row in s.splitlines() if re.match(r'^(minor_version|block_size|max_timestamp|security_patch_level|partial_update|  snapshot_enabled|  vabc_enabled|  cow_version|  vabc_compression_param)',row)))
