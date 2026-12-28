"""Read numerical GNOME and sysfs state. No device access except on an owner launch."""
import json
from pathlib import Path
import subprocess as sp


def value(path):
    try:
        v=int(path.read_text().strip())
        return v if -(1<<31)<=v<(1<<31) else None
    except (ValueError,OSError):
        return None


def run(*args):
    try:
        return sp.check_output(args,stdin=sp.DEVNULL,stderr=sp.DEVNULL,timeout=2,text=True).strip()
    except (sp.SubprocessError,OSError):
        return ''


def switch(schema,key):
    return {'true':True,'false':False}.get(run('gsettings','get',schema,key))


def measure(root):
    panel=root/'class/backlight/s6e3fc3'
    bat=root/'class/power_supply/max170xx_battery'
    out={k:value(bat/k) for k in ('charge_full_design','charge_full','charge_now','capacity',
                                  'cycle_count','voltage_now','current_now','temp')}
    out.update(brightness=value(panel/'brightness'),brightness_max=value(panel/'max_brightness'))
    names=run('busctl','--system','--acquired','--no-pager','--no-legend','list')
    active=set(s.split()[0] for s in names.splitlines() if s.strip())
    out['upower']='org.freedesktop.UPower' in active
    out['sensor_proxy']='net.hadess.SensorProxy' in active
    if out['upower']:
        rows=run('busctl','--system','--list','tree','org.freedesktop.UPower')
        out['battery_exported']=any('/devices/battery_' in s for s in rows.splitlines())
    out['rotate_lock']=switch('org.gnome.settings-daemon.peripherals.touchscreen','orientation-lock')
    out['ambient']=switch('org.gnome.settings-daemon.plugins.power','ambient-enabled')
    paths=list((root/'bus/iio/devices').glob('iio:device*'))
    out['iio']=len(paths)
    for channel in ('accel','anglvel','illuminance','magn','pressure'):
        out[channel]=any(list(d.glob('in_'+channel+'*')) for d in paths)
    return {k:v for k,v in out.items() if v is not None}


if __name__=='__main__':
    print(json.dumps(measure(Path('/sys'))))
