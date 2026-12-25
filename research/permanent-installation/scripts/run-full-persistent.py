#!/usr/bin/env python3
"""Two REAL current-root/systemd/Phosh boots; private FILE-only ext4 upper.
Prepare/run ONLY in the explicitly granted VM slot. No handset APIs.
Use a bounded systemd user service to survive foreground-tool TTL.
"""
import argparse,errno,hashlib,json,os,pathlib,secrets,shutil,socket,stat,struct,subprocess,sys,time
P=pathlib.Path
p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--squashfs',required=True);p.add_argument('--expected-sha256',required=True);p.add_argument('--interactive-source',required=True);p.add_argument('--kernel',required=True);p.add_argument('--hostdb',required=True);p.add_argument('--qemu-modules',required=True);p.add_argument('--cc',required=True);p.add_argument('--tree-apk',required=True);p.add_argument('--capture-network',action='store_true');p.add_argument('--reuse-passed-workspace');a=p.parse_args()
w=P(a.workspace).resolve()
if str(w).startswith('/dev/') or w==P('/'):raise SystemExit('regular private workspace only')
os.umask(0o077)
w.mkdir(parents=True,exist_ok=False,mode=0o700)
src=P(__file__).resolve().parent;interactive=P(a.interactive_source).resolve();image=P(a.squashfs).resolve()
def sha(p):
 with P(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
for f in (image,P(a.kernel),P(a.tree_apk)):
 if not stat.S_ISREG(f.stat().st_mode):raise SystemExit('STOP only regular image/input files accepted')
if sha(image)!=a.expected_sha256:raise SystemExit('STOP source image mismatch')
provenance=json.loads((src.parent/'download-provenance.json').read_text());apkhash=sha(a.tree_apk)
if not any(x['name'].startswith('tree-') and x['name'].endswith('.apk') and x['sha256']==apkhash for x in provenance['files']):raise SystemExit('STOP APK provenance mismatch')
# Reuse is admitted ONLY from the immutable successful two-boot FILE proof.
reuse=None
if a.reuse_passed_workspace:
 old=P(a.reuse_passed_workspace).resolve()
 if old==w or str(old).startswith('/dev/'):raise SystemExit('STOP invalid reuse workspace')
 for name in ('full-result.json','disk.img','credential.private'):
  f=old/name
  if f.is_symlink() or not stat.S_ISREG(f.stat().st_mode) or f.stat().st_uid!=os.getuid():raise SystemExit('STOP reuse requires owned regular proof/disk/credential files')
 reuse=json.loads((old/'full-result.json').read_text())
 if reuse.get('passed') is not True or reuse.get('physical_gs101') is not False or len(reuse.get('boots',[]))!=2 or [x.get('stage') for x in reuse['boots']]!=[1,2] or not all(x.get('passed') is True and x.get('orderly_poweroff') is True for x in reuse['boots']):raise SystemExit('STOP source is not a successful full two-boot proof')
 if (old/'qmp.sock').exists():raise SystemExit('STOP source VM may still be active')
 if reuse.get('kernel_sha256')!=sha(a.kernel) or reuse.get('original_handoff_sha256')!=sha(interactive/'handoff.h') or reuse.get('tree_apk_sha256')!=apkhash:raise SystemExit('STOP reuse kernel/header/APK mismatch')
 if reuse.get('root_sha256')==a.expected_sha256:raise SystemExit('STOP lower-update requires a different pinned image')
 if reuse.get('upper_partition_bytes')!=512<<20 or (old/'disk.img').stat().st_size!=(512<<20)+1048576:raise SystemExit('STOP unexpected source disk geometry')
 source_disk_hash=sha(old/'disk.img')
 source_proof_hash=sha(old/'full-result.json')
 pin=(old/'credential.private').read_text().strip()
 if len(pin)!=6 or not pin.isascii() or not pin.isdecimal():raise SystemExit('STOP invalid private synthetic credential')
# EXACT private handoff edits. Production headers are only read.
header=(interactive/'handoff.h').read_text();anchor='CHECK03(mount("tmpfs","/upper","tmpfs",MS_NODEV,"size=1536m,mode=0700,noswap"));'
if header.count(anchor)!=1:raise SystemExit('STOP unexpected source header')
header=header.replace(anchor,'CHECK03(mount("/dev/vdb1","/upper","ext4",MS_NODEV,NULL));')
for name,mode in (('data','0755'),('work','0700')):
 anchor=f'CHECK03(mkdir("/upper/{name}",{mode}));'
 if header.count(anchor)!=1:raise SystemExit('STOP unexpected upper mkdir source')
 header=header.replace(anchor,f'CHECK03((mkdir("/upper/{name}",{mode})==0 || errno==EEXIST)?0:-1);')
(w/'handoff.h').write_text(header)
if reuse is None:pin=str(secrets.randbelow(900000)+100000)
(w/'guest.c').write_text('#define VM_ONLY_PIN "'+pin+'"\n'+(src/'full-persistent-init.c').read_text())
(w/'credential.private').write_text(pin+'\n');os.chmod(w/'credential.private',0o600)
subprocess.run([a.cc,'-static','-O2','-Wall','-Werror','-I',str(w),'-I',str(interactive),str(w/'guest.c'),'-o',str(w/'init')],check=True)
sys.path.insert(0,str(interactive.parents[1]))
from safe.lab_images import cpio
(w/'initrd').write_bytes(cpio({'init':(w/'init').read_bytes(),'fixture.sh':(src/'full-desktop-fixture.sh').read_bytes(),'tree.apk':P(a.tree_apk).read_bytes()}))
size=512<<20
if reuse is not None:
 # cp never opens the source for writing; source hash is checked again afterward.
 subprocess.run(['cp','--reflink=auto','--sparse=always','--',str(old/'disk.img'),str(w/'disk.img')],check=True)
 if sha(w/'disk.img')!=source_disk_hash or sha(old/'disk.img')!=source_disk_hash:raise SystemExit('STOP source/clone integrity mismatch')
else:
 seed=w/'seed';(seed/'data').mkdir(parents=True);(seed/'work').mkdir()
 size=512<<20
 with (w/'partition.ext4').open('xb') as f:f.truncate(size)
 subprocess.run(['mkfs.ext4','-q','-F','-O','^metadata_csum_seed,^orphan_file','-d',str(seed),str(w/'partition.ext4')],check=True)
 mbr=bytearray(1048576);mbr[446:462]=struct.pack('<B3sB3sII',0,b'\0\0\0',0x83,b'\0\0\0',2048,size//512);mbr[510:512]=b'\x55\xaa'
 with (w/'disk.img').open('xb') as dest,(w/'partition.ext4').open('rb') as origin:
  dest.write(mbr);dest.truncate(size+1048576);at=0
  while at<size:
   try:start=os.lseek(origin.fileno(),at,os.SEEK_DATA)
   except OSError as e:
    if e.errno==errno.ENXIO:break
    raise
   end=os.lseek(origin.fileno(),start,os.SEEK_HOLE);origin.seek(start);dest.seek(start+1048576)
   while start<end:
    b=origin.read(min(1<<20,end-start));dest.write(b);start+=len(b)
   at=end
result={'scope':'current NI036 Phosh/systemd + persistent ext4 upper; VM-only','physical_gs101':False,'signed_root_update':False,'root_sha256':a.expected_sha256,'kernel_sha256':sha(a.kernel),'original_handoff_sha256':sha(interactive/'handoff.h'),'tree_apk_sha256':apkhash,'guest_ram_mib':3584,'vcpus':8,'upper_partition_bytes':size,'boots':[]}
if reuse is not None:
  result.update(reused_passed_root_sha256=reuse['root_sha256'],source_disk_sha256=source_disk_hash,source_proof_sha256=source_proof_hash)
def record():(w/'full-result.json').write_text(json.dumps(result,indent=2)+'\n')
record()
class QMP:
 def __init__(self,path):
  self.s=socket.socket(socket.AF_UNIX);self.s.settimeout(15);self.s.connect(str(path));self.f=self.s.makefile('r');json.loads(self.f.readline());self.cmd('qmp_capabilities')
 def cmd(self,c,**kw):
  self.s.sendall(json.dumps({'execute':c,'arguments':kw}).encode()+b'\n')
  while True:
   line=self.f.readline()
   if not line:raise RuntimeError('QMP disconnected')
   d=json.loads(line)
   if 'error' in d:raise RuntimeError(str(d['error']))
   if 'return' in d:return d['return']
 def move(self,x,y):self.cmd('input-send-event',events=[{'type':'abs','data':{'axis':k,'value':int(v*32767)}} for k,v in zip('xy',(x,y))])
 def button(self,b):self.cmd('input-send-event',events=[{'type':'btn','data':{'button':'left','down':b}}])
 def unlock(self):
  self.move(.5,.904);time.sleep(.15);self.button(True)
  for i in range(1,22):self.move(.5,.904-.031*i);time.sleep(.05)
  self.button(False);time.sleep(2)
  for n in pin:self.cmd('send-key',keys=[{'type':'qcode','data':n}]);time.sleep(.45)
  time.sleep(.8);self.cmd('send-key',keys=[{'type':'qcode','data':'ret'}]);time.sleep(7)
 def click(self,x,y):
  self.move(x,y);time.sleep(.1);self.button(True);time.sleep(.18);self.button(False)
 def screenshot(self,stage):
  from PIL import Image
  self.cmd('screendump',filename=f'/tmp/q/boot{stage}.ppm');im=Image.open(w/f'boot{stage}.ppm');im.save(w/f'boot{stage}.png')
 def close(self):self.f.close();self.s.close()
for stage in ((2,) if reuse is not None else (1,2)):
 if sha(image)!=a.expected_sha256:raise SystemExit('STOP image changed between boots')
 serial=w/f'boot{stage}.private.log';sock=w/'qmp.sock'
 if sock.exists():sock.unlink()
 cmd=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv','--ro-bind',a.hostdb,'/','--ro-bind',a.qemu_modules,'/usr/lib/qemu','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',a.kernel,'/tmp/Image','--ro-bind',str(image),'/tmp/root.sqfs','--bind',str(w),'/tmp/q','--setenv','PATH','/usr/bin:/bin','/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-accel','tcg,thread=multi','-smp','8','-m','3584','-nodefaults','-no-reboot','-display','none','-nic','none','-serial',f'file:/tmp/q/{serial.name}','-qmp','unix:/tmp/q/qmp.sock,server=on,wait=off','-device','virtio-gpu-pci,xres=720,yres=1600','-device','virtio-tablet-pci','-device','virtio-keyboard-pci','-device','virtio-rng-pci','-drive','file=/tmp/root.sqfs,if=virtio,format=raw,readonly=on','-drive','file=/tmp/q/disk.img,if=virtio,format=raw','-kernel','/tmp/Image','-initrd','/tmp/q/initrd','-append','console=ttyAMA0 rdinit=/init module.sig_enforce=1 systemd.log_level=info systemd.show_status=1 loglevel=7']
 start=time.monotonic();proc=subprocess.Popen(cmd);ready=False;captured=False;fallback_used=False
 try:
  while proc.poll() is None and time.monotonic()-start<480:
   s=serial.read_text(errors='replace') if serial.exists() else ''
   if 'Out of memory:' in s or 'Kernel panic' in s:raise RuntimeError('STOP guest OOM/panic')
   marker=f'FULLPERSIST_BOOT{stage}_READY'
   if marker in s and not captured:
    ready=True;q=QMP(sock)
    try:
     q.unlock();q.screenshot(stage)
     if a.capture_network:
      q.click(.375,.145);time.sleep(20);q.screenshot(str(stage)+'-monitor')
      q.click(.875,.067);time.sleep(8);q.screenshot(str(stage)+'-network')
    finally:q.close()
    captured=True
   # An operator may request ONE keyboard fallback only after inspecting PNG.
   request=w/'network-fallback.request'
   if captured and a.capture_network and not fallback_used and request.exists():
    if request.read_text().strip()!='tab,right':raise RuntimeError('STOP invalid fallback request')
    fallback_used=True;q=QMP(sock)
    try:
     for key in ('tab','right'):q.cmd('send-key',keys=[{'type':'qcode','data':key}]);time.sleep(.4)
     time.sleep(8);q.screenshot(str(stage)+'-network-fallback')
    finally:q.close()
    request.rename(w/'network-fallback.handled')
   time.sleep(.5)
  if proc.poll() is None:raise RuntimeError('STOP bounded boot wall time')
  s=serial.read_text(errors='replace')
  passed=proc.returncode==0 and ready and captured and 'FULLPERSIST_ORDERLY_POWEROFF' in s and 'Power down' in s and 'Kernel panic' not in s and 'Out of memory:' not in s
  result['boots'].append({'stage':stage,'seconds':round(time.monotonic()-start,3),'functional_marker':ready,'qmp_screenshot':captured,'orderly_poweroff':'Power down' in s,'passed':passed});record()
  print('FULLPERSIST',result['boots'][-1],flush=True)
  if not passed:raise RuntimeError('STOP incomplete guest evidence')
 finally:
  if proc.poll() is None:proc.terminate()
  try:proc.wait(timeout=5)
  except subprocess.TimeoutExpired:proc.kill();proc.wait()
if reuse is not None:
 if sha(old/'disk.img')!=source_disk_hash or sha(old/'full-result.json')!=source_proof_hash:raise SystemExit('STOP source proof changed during lower update')
 result.update(compatible_lower_image_update=True,source_disk_immutable=True)
if sha(image)!=a.expected_sha256:raise SystemExit('STOP image changed during boot')
result['passed']=True;record()
