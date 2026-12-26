import importlib.machinery, tempfile, pathlib, types, unittest
from unittest.mock import patch
M=importlib.machinery.SourceFileLoader('packages',str(pathlib.Path(__file__).with_name('nura-packages'))).load_module()
class Packages(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name);self.calls=[]
  for n,s in {'etc/os-release':'ID="nura"\n','proc/mounts':'overlay / overlay rw,upperdir=/upper/data 0 0\ntmpfs /run/nura/upper-stats tmpfs ro,nosuid,nodev,noexec 0 0\n','etc/apk/keys/stock.pub':'fixture','run/.keep':''}.items():
   p=self.root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
  self.patches=[patch.object(M,'P',lambda p:self.root/str(p).lstrip('/')),patch.object(M.os,'geteuid',lambda:0),patch.object(M.os,'statvfs',lambda p:types.SimpleNamespace(f_bavail=1024*1024,f_frsize=4096)),patch.object(M,'available',lambda:1024<<20),patch.object(M.subprocess,'check_output',lambda *a,**k:'aarch64\n'),patch('builtins.open',self.open),patch.object(M,'run',self.apk_run)]
  self.realopen=open
  for p in self.patches:p.start()
 def open(self,p,*a,**k):
  if str(p).startswith('/run/'):p=self.root/str(p).lstrip('/')
  return self.realopen(p,*a,**k)
 def apk_run(self,args,capture=False,seconds=120):
  self.calls.append(args)
  if args[0]=='query':
   import json
   old=[{'name':'musl','version':'1-r0','installed-size':100}]
   return json.dumps(old if '--installed' in args else old+[{'name':'tree','version':'2-r0','installed-size':self.size}])
  return ''
 def tearDown(self):
  for p in reversed(self.patches):p.stop()
  self.tmp.cleanup()
 def call(self,*args):
  with patch.object(M.sys,'argv',['nura-packages',*args]):M.main()
 def test_exact_versions(self):
  self.size=1000;self.call('install','tree');self.assertIn(['add','musl=1-r0','tree=2-r0'],self.calls)
 def test_large_refused(self):
  self.size=65<<20
  with self.assertRaises(SystemExit):self.call('install','tree')
  self.assertFalse(any(x[0]=='add' for x in self.calls))
 def test_critical_refused(self):
  with self.assertRaises(SystemExit):self.call('install','mesa-dri-gallium')
 def test_unknown_remove_refused(self):
  with self.assertRaises(SystemExit):self.call('remove','tree')
 def test_nonram_refused(self):
  (self.root/'proc/mounts').write_text('/dev/vda1 / ext4 rw 0 0\n')
  with self.assertRaises(SystemExit):self.call('install','tree')
 def test_low_memory_refused(self):
  with patch.object(M,'available',lambda:128<<20),self.assertRaises(SystemExit):self.call('install','tree')
 def test_low_space_refused(self):
  with patch.object(M.os,'statvfs',return_value=types.SimpleNamespace(f_bavail=100,f_frsize=4096)):
   with self.assertRaisesRegex(SystemExit,'256MiB'):self.call('install','tree')
  self.assertFalse(self.calls)
 def test_stats_mount_required(self):
  f=self.root/'proc/mounts';original=f.read_text()
  for bad in ('rw,nosuid,nodev,noexec','ro','ro,nodev,noexec'):
   f.write_text(original.replace('ro,nosuid,nodev,noexec',bad))
   with self.assertRaises(SystemExit):self.call('status')
  f.write_text(original.replace(' tmpfs ',' ext4 '))
  with self.assertRaises(SystemExit):self.call('status')
 def test_options_refused(self):
  for name in ('-v','--help','..'):
   with self.assertRaises(SystemExit):self.call('search',name)
  self.assertEqual(self.calls,[])
 def test_invalid_plan(self):
  for self.size in (None,-1):
   with self.assertRaises(SystemExit):self.call('install','tree')
  self.size=1
  with self.assertRaises(SystemExit):self.call('install','other')
  self.assertFalse(any(x[0]=='add' for x in self.calls))
if __name__=='__main__':unittest.main()
