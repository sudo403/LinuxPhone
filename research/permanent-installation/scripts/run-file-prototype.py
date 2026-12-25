#!/usr/bin/env python3
"""Only synthetic regular-file MBR/ext4 images. No loop devices or handset APIs."""
import argparse, json, os, pathlib, shutil, struct, subprocess, sys, time
p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--root-reference',required=True);p.add_argument('--kernel',required=True);p.add_argument('--hostdb',required=True);p.add_argument('--qemu-modules',required=True);p.add_argument('--cc',required=True);a=p.parse_args()
w=pathlib.Path(a.workspace).resolve();w.mkdir(parents=True,exist_ok=True)
if w==pathlib.Path('/') or str(w).startswith('/dev/'):raise SystemExit('regular workspace only')
root=pathlib.Path(a.root_reference);src=pathlib.Path(__file__).resolve().parent
for n in ('disk.img','partition.ext4'):
 if (w/n).exists():raise SystemExit('refuse overwrite existing image: '+n)
tools=w/'seed'/'tools';(tools/'usr/bin').mkdir(parents=True);(tools/'sbin').mkdir();(tools/'lib').mkdir();(tools/'packages').mkdir();(tools/'target/etc/apk/keys').mkdir(parents=True)
for n in ('libapk.so.3.0.0','libssl.so.3','libcrypto.so.3','libz.so.1','libc.musl-aarch64.so.1','ld-musl-aarch64.so.1'):
 shutil.copy2((root/'lib'/n).resolve(),tools/'lib'/n)
shutil.copy2(root/'sbin/apk',tools/'sbin/apk');shutil.copy2(root/'usr/bin/busybox',tools/'usr/bin/busybox')
(tools/'target/usr/share/backgrounds/nura').mkdir(parents=True)
shutil.copy2(root/'usr/share/backgrounds/nura/nura-0.png',tools/'target/usr/share/backgrounds/nura/nura-0.png')
for key in (root/'etc/apk/keys').glob('*.pub'):shutil.copy2(key,tools/'target/etc/apk/keys'/key.name)
for name in ('musl','tree'):
 n=(w/'downloads'/(name+'.filename')).read_text();shutil.copy2(w/'downloads'/n,tools/'packages'/(name+'.apk'))
subprocess.run([a.cc,'-static','-O2','-Wall','-Werror',str(src/'persistent-init.c'),'-o',str(w/'init')],check=True)
sys.path.insert(0,str(src.parents[2]/'oriole-safe-a2'))
from safe.lab_images import cpio
(w/'initrd').write_bytes(cpio({'init':(w/'init').read_bytes()}))
with (w/'partition.ext4').open('xb') as f:f.truncate(64*1024*1024)
subprocess.run(['mkfs.ext4','-q','-F','-O','^metadata_csum_seed,^orphan_file','-d',str(w/'seed'),str(w/'partition.ext4')],check=True)
mbr=bytearray(1048576);mbr[446:462]=struct.pack('<B3sB3sII',0,b'\0\0\0',0x83,b'\0\0\0',2048,64*1024*1024//512);mbr[510:512]=b'\x55\xaa'
with (w/'disk.img').open('xb') as f:
 f.write(mbr)
 with (w/'partition.ext4').open('rb') as g:shutil.copyfileobj(g,f)
summary={'virtual_only':True,'physical_gs101':False,'disk_bytes':(w/'disk.img').stat().st_size,'ram_mib':512,'boots':[]}
for stage in range(1,4):
 serial=w/f'boot{stage}.private.log'
 cmd=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv','--ro-bind',a.hostdb,'/','--ro-bind',a.qemu_modules,'/usr/lib/qemu','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',a.kernel,'/tmp/Image','--bind',str(w),'/tmp/vm','--setenv','PATH','/usr/bin:/bin','/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-accel','tcg,thread=single','-smp','1','-m','512','-nodefaults','-display','none','-nic','none','-serial',f'file:/tmp/vm/{serial.name}','-drive','file=/tmp/vm/disk.img,if=virtio,format=raw,cache=writeback','-kernel','/tmp/Image','-initrd','/tmp/vm/initrd','-append','console=ttyAMA0 rdinit=/init loglevel=4']
 t=time.monotonic();proc=subprocess.Popen(cmd)
 try:
  while proc.poll() is None and time.monotonic()-t<45:
   if stage==2 and serial.exists() and 'PERSIST BOOT2 CRASH_READY' in serial.read_text(errors='replace'):proc.kill();break
   time.sleep(.2)
  if proc.poll() is None:proc.kill()
  proc.wait(timeout=3)
 finally:
  if proc.poll() is None:proc.kill();proc.wait()
 s=serial.read_text(errors='replace');expected=f'PERSIST BOOT{stage} '+('CRASH_READY' if stage==2 else 'PASS')
 record={'stage':stage,'seconds':round(time.monotonic()-t,3),'passed':expected in s,'forced_process_kill':stage==2,'journal_recovery':'recovery complete' in s.lower()};summary['boots'].append(record)
 (w/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(record,flush=True)
 if not record['passed']:raise SystemExit('guest failed; inspect private log')
summary['wallpaper_uri_persisted']=True;summary['wallpaper_gui_rendered']=False;summary['passed']=True;(w/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
