from pathlib import Path
import sys,json
sys.path.insert(0,'../fork')
from safe.compare import PARTS,Factory
from safe.recovery import check_reference
s=json.loads((PARTS/'manifest/factory.json').read_text())
f=Factory(Path('/home/diezel/Projects/pixel6-linux/recovery')/s['factory_zip']['name'],s)
try:
 print(check_reference(f.zip,json.loads(Path('../fork/evidence/stock.json').read_text())))
 for name in ('vbmeta','vbmeta_vendor','vbmeta_system','boot','vendor_boot','dtbo'):
  Path(name+'.img').write_bytes(f.zip.read(name+'.img'))
finally:f.close()
