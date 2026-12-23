import os,difflib,hashlib,re
from pathlib import Path
root=Path(os.environ['P'])/'linux-gs101'
pkg=Path('components/pmaports-oriole/device/linux-postmarketos-gs101')
patch=pkg/'0002-touch-sensing-only.patch'
out=''
for name in ['fts.h','fts.c']:
 p='drivers/input/touchscreen/fts_spi/'+name
 s=(root/p).read_text()
 t=s
 if name=='fts.h':
    t=t.replace('#define FTS_FW_UPDATE\n','/* Normal input only. No automatic flash or factory tests. */\n').replace('#define FTS_DEBUG_FS\n','')
 else:
    t=t.replace('bool proc_ok = false;','/* No raw proc channel. */')
    i=t.index('error = fts_get_lockdown_info(info->lockdown_info')
    j=t.index('info->sensor_scan = true;',i)
    t=t[:i]+'''/* Do not log device-specific lockdown bytes or update panel NVM. */
	error = fts_init_sensing(info);
	if (error < OK)
		goto ProbeErrorExit_7;
	'''+t[j:]
    i=t.index('info->attrs.attrs = fts_attr_group;')
    j=t.index('device_init_wakeup(&client->dev, 1);',i)
    t=t[:i]+'''/* No maintenance group or raw commands. */
	'''+t[j:]
    i=t.index('info->tp_lockdown_info_proc = proc_create')
    j=t.index('/*',i)
    t=t[:i]+t[j:]
    t=t.replace('\tif (proc_ok)\n\t\tfts_proc_remove();\n','').replace('\tfts_proc_remove();\n','').replace('\tsysfs_remove_group(&client->dev.kobj, &info->attrs);\n','')
    t=t.replace('static struct attribute *fts_attr_group[]','static struct attribute *fts_attr_group[] __maybe_unused')
    t=re.sub(r'static const struct proc_ops (fts_(?:selftest|lockdown_info|datadump|fw_version)_ops) =',r'static const struct proc_ops \1 __maybe_unused =',t)
    t=t.replace('fts_fw_update() already requests','fts_init_sensing() requests')
    t=t.replace(' via fts_init_sensing():',':')
    t=t.replace('\tif (info->debugfs)\n\t\tdebugfs_remove(info->debugfs);\n','')
 out+=''.join(difflib.unified_diff(s.splitlines(True),t.splitlines(True),'a/'+p,'b/'+p))
patch.write_text(out)
a=pkg/'APKBUILD'
s=re.sub('[a-f0-9]{128}  0002-touch-sensing-only.patch',hashlib.sha512(patch.read_bytes()).hexdigest()+'  '+patch.name,a.read_text())
a.write_text(s)
