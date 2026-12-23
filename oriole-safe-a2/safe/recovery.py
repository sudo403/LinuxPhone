"""Validate a full, unmodified recovery reference. No executable recovery commands."""
import json
from pathlib import Path
from .installer import STOCK,BL,RADIO,FACTORY,INNER,digest,require,Stop

DYNAMIC=('system','system_ext','product','vendor','vendor_dlkm')
def check_reference(z,stock):
    info=z.read('android-info.txt').decode('ascii').strip().splitlines()
    require(info==['require version-baseband='+RADIO,'require board=slider|whitefin|oriole|raven',
                   'require version-bootloader='+BL],'Android requirements')
    order=z.read('fastboot-info.txt').decode('ascii').strip().splitlines()
    expected=['# fastboot-info for oriole','version 1',
              *['flash '+('--apply-vbmeta ' if k=='vbmeta' else '')+k for k in STOCK],
              'reboot fastboot','update-super',*['flash '+k for k in DYNAMIC],
              'flash --slot-other system system_other.img','if-wipe erase userdata','if-wipe erase metadata']
    require(order==expected,'recovery sequence mismatch')
    names=list(z.names())
    require(len(names)==len(set(names)) and all(k+'.img' in names for k in
            (*STOCK,*DYNAMIC,'super_empty','system_other')),'incomplete recovery')
    for k in STOCK:
        data=z.read(k+'.img')
        require([len(data),digest(data)]==stock[k][:2],'wrong '+k)
    return {'stock_chain':list(STOCK),'dynamic_members':list(DYNAMIC)+['super_empty','system_other'],
            'wipe_in_plan':True,'executable':False}

def reference(path):
    from .compare import Factory,PARTS
    spec=json.loads((PARTS/'manifest/factory.json').read_text())
    require(spec['factory_zip']['sha256']==FACTORY and spec['image_zip']['sha256']==INNER,'recovery pins')
    stock=json.loads((PARTS.parents[1]/'evidence/stock.json').read_text())
    try:
        f=Factory(path,spec)
        try:
            return check_reference(f.zip,stock)
        finally:
            f.close()
    except Stop:
        raise
    except Exception:
        raise Stop('invalid recovery archive') from None
