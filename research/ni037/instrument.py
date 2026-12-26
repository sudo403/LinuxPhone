"""Add assertions to a VM-private fixture. No change to the RAM build."""
from pathlib import Path
import sys
tools=Path(sys.argv[1])
def edit(name,old,new):
    p=tools/name
    s=p.read_text()
    if s.count(old)!=1:raise ValueError(old)
    p.write_text(s.replace(old,new))

sh='full-desktop-fixture.sh'
edit(sh,' lab gsettings set org.gnome.desktop.background picture-uri ',''' lab gsettings set org.gnome.nautilus.preferences click-policy single
 lab gsettings set mobi.phosh.shell quick-silent true
 lab gsettings set org.gnome.desktop.background picture-uri ''')
edit(sh,'if [[ ! -e "$state/initialized" ]];then','''[[ $(cat /proc/sys/kernel/modules_disabled) == 1 ]]
if [[ ! -e "$state/initialized" ]];then''')
for i in (1,2):
    m=f" printf '%s\\n' 'FULLPERSIST_BOOT{i}_READY"
    edit(sh,m,""" [[ $(lab gsettings get org.gnome.nautilus.preferences click-policy) == "'single'" ]]
 [[ $(lab gsettings get mobi.phosh.shell quick-silent) == true ]]
 echo NI037_SETTINGS_OK
 grep -E '^Mem(Available|Total)' /proc/meminfo
 cat /proc/uptime
""" + m)
edit(sh,'sleep 120','sleep 150')
edit('run-full-persistent.py',"q.click(.875,.067);time.sleep(8);q.screenshot(str(stage)+'-network')","""for idx,x in enumerate((.294,.5,.693,.875)):
       q.click(x,.067);time.sleep(9);q.screenshot(str(stage)+'-tab'+str(idx+2))""")
