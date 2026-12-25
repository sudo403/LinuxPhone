"""Bounded target ARM64 DNS/TLS using read-only root and host uplink; never NM."""
import json,os,resource,subprocess,sys,time
from pathlib import Path
root=Path(sys.argv[1]).resolve()
assert root!=Path('/') and 'ID="nura"' in (root/'etc/os-release').read_text()
base=Path.home()/'Apps/LinuxPhone/work/ni02/mesa/host'
common=['bwrap','--unshare-user','--unshare-pid','--unshare-ipc','--unshare-uts','--new-session','--die-with-parent','--clearenv','--ro-bind',str(root),'/','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--tmpfs','/run','--dir','/run/systemd/resolve','--ro-bind','/etc/resolv.conf','/run/systemd/resolve/stub-resolv.conf','--tmpfs','/opt','--ro-bind','/usr/lib','/opt/hostlib','--ro-bind',str(base/'usr/lib'),'/opt/extra','--ro-bind',str(base/'usr/bin/qemu-aarch64'),'/opt/qemu','--setenv','PATH','/usr/bin:/bin','/opt/hostlib/ld-linux-x86-64.so.2','--library-path','/opt/extra:/opt/hostlib','/opt/qemu']
result={'target_root_readonly':True,'host_network_config_changed':False,'uses_host_uplink':True,'physical_usb_test':False}
start=time.monotonic();before=resource.getrusage(resource.RUSAGE_CHILDREN)
a=subprocess.run(common+['/usr/bin/getent','hosts','dl-cdn.alpinelinux.org'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=12)
result['dns']=a.returncode==0
b=subprocess.run(common+['/usr/bin/curl','--fail','--silent','--show-error','--head','--connect-timeout','4','--max-time','12','--output','/dev/null','--write-out','%{http_code}','https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/APKINDEX.tar.gz'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=16,text=True)
result.update(https_ca=b.returncode==0,http_status=b.stdout.strip(),curl_exit=b.returncode,wall_s=round(time.monotonic()-start,3))
after=resource.getrusage(resource.RUSAGE_CHILDREN);result['wrapper_cpu_s_lower_bound']=round(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,3)
print(json.dumps(result,indent=2))
if not result['dns'] or not result['https_ca']:
 print('Target DNS/TLS incomplete; no insecure fallback.',file=sys.stderr);sys.exit(1)
