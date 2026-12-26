"""Prepare a disposable copy of the pinned Native root."""
import shutil
import sys
from pathlib import Path

root=Path(sys.argv[1])
src=Path(__file__).resolve().parent
assert root.resolve()==Path.home()/'Apps/LinuxPhone/work/ni0392/final/root'
units=root/'etc/systemd/system'
lib=root/'usr/local/lib/ni039'
lib.mkdir()
def edit(path,old,new):
    content=path.read_text()
    assert content.count(old)==1,(path,old)
    path.write_text(content.replace(old,new))

for file in ['capture.py','shadow.py','topology.py']:
    shutil.copyfile(src.parents[3]/'research/ni038'/file,lib/file)
shutil.copyfile(src/'collect.py',lib/'collect.py')
shutil.copyfile(src/'filter.nft',root/'etc/nura39.nft')
for service in ('collect','filter'):
    shutil.copyfile(src/(service+'.service'),units/('ni039-'+service+'.service'))
for target in ['nura-probe.target','nura-desktop.target']:
    edit(units/target,'[Unit]','[Unit]\nWants=ni039-collect.service')
for name in ['NetworkManager.service','nura-usb.service']:
    drop=units/(name+'.d')
    drop.mkdir(exist_ok=True)
    (drop/'39-filter.conf').write_text('[Unit]\nRequires=ni039-filter.service\nAfter=ni039-filter.service\n')
# Refuse a software renderer after an admitted native GPU launch.
session=root/'usr/local/bin/nura-session'
edit(session,'if [[ -z ${WLR_RENDERER:-} ]]; then',
     'if [[ $mode == gpu || $mode == goff ]];then\n [[ ${WLR_RENDERER:-} == gles2 ]] || { echo 78 >"$ux/status"; exec sleep infinity; }\nfi\nif [[ -z ${WLR_RENDERER:-} ]]; then')
diag=root/'usr/local/bin/nura-diagnostic'
edit(diag,' sleep 18',''' if [[ -e trial39 && $(<trial39) == therm* ]];then
  # Recheck only the existing supervisor feed. Never read a temperature node.
  finish=$((SECONDS+18))
  while ((SECONDS<finish));do
   read -r stamp allowed batt peak busy mw freq limited <metrics
   read -r up _ </proc/uptime
   age=$((10#${up/./} * 10000-stamp))
   if ((allowed!=1 || limited!=0 || age < -10000 || age>=1500000));then
    echo 77 > ux/status; exec sleep infinity
   fi
   sleep .5
  done
 else
  sleep 18
 fi''')
edit(diag,'rc=0','rc=0\nif [[ $mode == probe && -e trial39 && $(<trial39) == devfreq ]];then mode=devfreq;fi')
edit(root/'usr/local/bin/nura-return',"    subprocess.run(['systemctl','reboot'],check=True)", """    # Only Supervisor may commit an attended return.
    import os,time
    with open('/run/nura/ux/return39.tmp','x') as f:
        print(time.monotonic_ns()//1000,file=f)
    os.rename('/run/nura/ux/return39.tmp','/run/nura/ux/return39')
    d.set_sensitive(False)
    d.format_secondary_text("Проверка ограничений CPU и сохранение журнала…")
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(.1)""")
