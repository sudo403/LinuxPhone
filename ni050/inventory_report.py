"""Generate the local evidence index from selected stock-only queries."""
import json
from pathlib import Path
import re

w=Path(__file__).resolve().parents[2]
out=w.parents[1]/'outputs/oriole-interactive-05.1'
i=w/'inventory'
d=json.loads((i/'android.json').read_text())
links=(i/'links.txt').read_text().splitlines()
d['wlan_class']=links[0]
d['lu_paths']=links[1:5]
d['by_name']={k:v.split('/')[-1] for k,v in (x.split() for x in links if ' /dev/block/' in x)}
camera=(i/'camera.txt').read_text().splitlines()
d['camera_static_first_formats']=[l.strip() for l in camera if l.startswith(('== Camera',' '))]
d['gnss_transport']='/dev/ttyBCM' if '/dev/ttyBCM' in camera else None
assert d['platform'][0]=='ro.product.device oriole' and d['wlan_class']=='ROW'
assert all(re.fullmatch(r'sd[a-d]\d*',v) for v in d['by_name'].values())
assert '14700000.ufs exynos-ufs' in d['bindings']
d['unavailable']=['LU model, manufacturer and block geometry','firmware directory','PCI revision','live GIC mapping','OTA merge progress']
d["sensors_and_drivers"]=[x for x in (i/"sensors.txt").read_text().splitlines() if x and x!="0"]
d['source']='Android A2, ADB shell read-only, 2026-12-28'
(out/'HARDWARE_INVENTORY.json').write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n')
for filename,heading,fields in [
    ('HARDWARE_INVENTORY','Инвентаризация Pixel 6 · Android A2',
      ['platform','storage','lu_paths','by_name','pci','power','display','media','camera_static_first_formats','unavailable']),
    ('DRIVER_BINDINGS','Привязки драйверов и отдельный список модулей',['bindings','modules','services','sensors_and_drivers']),
    ('FIRMWARE_INVENTORY','Имена файлов и порты Android',['firmware','wlan_class','gnss_transport'])]:
    text=['# '+heading,'Снято через ADB в режиме чтения. Указаны только доступные технические поля. Имя модуля само по себе не подтверждает привязку. Для каждого профиля камер сохранён первый формат из статической таблицы HAL.\n']
    for field in fields:
        value=d[field]
        if isinstance(value,dict):value=[f'{k} → {v}' for k,v in value.items()]
        text.extend(['## '+field,'~~~',*(value if isinstance(value,list) else [value]),'~~~',''])
    if filename=='FIRMWARE_INVENTORY':
        text+=['Каталог /vendor/firmware закрыт для shell. Следующие сведения относятся к локальным заводским материалам, загрузка этих файлов в Nura не проверена. См. WIFI.md и BLUETOOTH.md.','',
               'WLAN — fw_bcmdhd.bin, bcmdhd.cal, bcmdhd.cal_ROW, bcmdhd_clm.blob и bcmdhd_clm.blob_ROW. Для BT см. проверку HCD в wifi/profiles.py. Индивидуальные калибровки не извлекались.']
    (out/(filename+'.md')).write_text('\n'.join(text)+'\n')
