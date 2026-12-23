import sys,hashlib,tempfile,os
out=tempfile.mkdtemp(prefix='oriole-comparison-',dir='/tmp')
print(out,flush=True)
h=hashlib.sha256()
n=0
with open(out+'/ranges','xb') as f:
 while b:=sys.stdin.buffer.read(1<<20):
  h.update(b)
  if n<1267000000 or n+len(b)>3713000000:
   f.seek(n);f.write(b)
  n+=len(b)
 if n!=3759340224 or h.hexdigest()!='1257b58e11a666ecb8fe02330bf196a78d57f2bc85c1427b2aa98d68be50c258':sys.exit('bad A1')
print('stream verified',h.hexdigest())
