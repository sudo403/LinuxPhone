#!/usr/bin/env python3
"""Offline structural check for the Pixel 6 A2 RAM test. No external programs or device I/O.
AOSP formats: platform/external/avb/{avbtool.py,libavb/avb_{footer,vbmeta_image}.h}.
Checks file structure and factory archive SHA-256, not signing trust or the ABL's runtime path.
"""
import argparse
import hashlib
from pathlib import Path
import struct
import sys
import zipfile

FACTORY = 'oriole-cp3a.261005.002.a2-factory-3213dfd8.zip'
SHA = '3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8'
INNER = 'image-oriole-cp3a.261005.002.a2.zip'
FILES = {'boot':'boot.img', 'vendor_boot':'vendor_boot.img', 'dtbo':'ram-overlays.img'}
LIMIT = 64 * 1024 * 1024

def check(test, why):
    if not test:
        raise ValueError(why)

def metadata(v):
    check(len(v) >= 256 and v[:4] == b'AVB0', 'нет заголовка AVB0')
    auth, aux = struct.unpack_from('>QQ', v, 12)
    off, length, rollback, flags = struct.unpack_from('>QQQI', v, 96)
    base = 256 + auth
    check(base+aux <= len(v) and off+length <= aux, 'границы AVB0')
    pos, end = base+off, base+off+length
    desc = {}
    while pos < end:
        check(pos + 16 <= end, 'короткий дескриптор')
        kind, size = struct.unpack_from('>QQ', v, pos)
        pos += 16
        check(size % 8 == 0 and pos+size <= end, 'длина дескриптора')
        body = v[pos:pos+size]
        pos += size
        if kind == 4:
            loc, n, keylen = struct.unpack_from('>III',body)
            start, extra = 76, keylen
            label = f'CHAIN(location={loc})'
        elif kind == 2:
            n, salt, digest = struct.unpack_from('>III',body,40)
            start, extra = 116, salt+digest
            label = f'HASH(image_size={struct.unpack_from(">Q",body)[0]})'
        else:
            continue
        check(n and start+n+extra <= len(body), 'границы имени раздела')
        name = body[start:start+n].decode('utf-8')
        check(name not in desc, 'дублированный раздел')
        desc[name] = label
    return flags, rollback, desc

def describe(name, data):
    head = data[:8]
    if name == 'boot':
        check(head == b'ANDROID!' and struct.unpack_from('<I',data,40)[0] == 4, 'ожидался boot v4')
        kernel, ramdisk = struct.unpack_from('<II',data,8)
        sig, = struct.unpack_from('<I', data, 1580)
        end = 4096 + sum((x+4095)//4096*4096 for x in (kernel,ramdisk,sig))
        check(end <= len(data), 'boot v4 короче данных заголовка')
        print(f'  v4: kernel={kernel}, ramdisk={ramdisk}, signature_size={sig}, после выравнивания осталось {len(data)-end} байт')
    elif name == 'vendor_boot':
        check(head == b'VNDRBOOT', 'ожидался VNDRBOOT')
    else:
        check(head[:4] == bytes.fromhex('d7b7ab1e'), 'ожидалась таблица DTBO')
    if data[-64:-60] != b'AVBf':
        return 'нет AVBf'
    major, minor, orig, off, length = struct.unpack_from('>IIQQQ', data, len(data)-60)
    check(0 < orig <= off and off+length <= len(data)-64, 'границы AVBf')
    flags, roll, desc = metadata(data[off:off+length])
    return f'AVBf v{major}.{minor}, исходный размер={orig}, flags={flags}, rollback={roll}, {name}={desc.get(name,"нет HASH/CHAIN")}'

def factory_images(path):
    check(path.is_file(), 'нет локального файла '+str(path))
    print('Проверяю SHA-256 заводского ZIP и читаю вложенный архив. Это может занять несколько минут.',flush=True)
    with path.open('rb') as fp:
        h = hashlib.sha256()
        for chunk in iter(lambda:fp.read(4*1024*1024), b''):
            h.update(chunk)
        check(h.hexdigest() == SHA,'SHA-256 не совпадает с A2 из RECOVERY_PLAN.md')
        print('SHA-256 A2 совпал',flush=True)
        fp.seek(0)
        with zipfile.ZipFile(fp) as outer:
            inner, = [x for x in outer.infolist() if Path(x.filename).name == INNER]
            with outer.open(inner) as f, zipfile.ZipFile(f) as z:
                names = {s+'.img' for s in (*FILES,'vbmeta')}
                found = {}
                for x in sorted(z.infolist(),key=lambda a:a.header_offset):
                    if x.filename not in names:
                        continue
                    check(x.filename not in found and 0 < x.file_size <= LIMIT,'размер или дубль '+x.filename)
                    found[x.filename] = z.read(x)
                check(names == set(found), 'нет образов: '+str(names-set(found)))
                return found

def run(stock, folder):
    flags, roll, desc = metadata(stock['vbmeta.img'])
    print(f'vbmeta.img A2: flags={flags}, rollback={roll}')
    for name, filename in FILES.items():
        path = folder / filename
        check(path.is_file() and 0 < path.stat().st_size <= LIMIT, 'нет файла или неверный размер: '+str(path))
        original, probe = stock[name+'.img'], path.read_bytes()
        print(f'\n{name}: родительский дескриптор {desc.get(name,"прямой HASH/CHAIN не найден")}')
        for label,data in [('A2',original),('Проба',probe)]:
            print(f' {label} ({len(data)} байт)')
            print('  '+describe(name,data))
        if (desc.get(name,'').startswith('CHAIN(') and not (flags & 2)
                and probe[-64:-60] != b'AVBf' and original[-64:-60] == b'AVBf'):
            print('  ВАЖНО: A2 ожидает дочерние метаданные, в пробе нет footer.')
            print('  Возможная причина раннего отказа, если ABL проверял именно этот буфер.')
    print('\nПроверена структура файлов. Подписи, фактический путь ABL и состояние телефона не проверялись.')

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project', type=Path, default=Path.home()/'Apps/LinuxPhone')
    p.add_argument('--probe', type=Path, help='каталог с boot.img, vendor_boot.img и ram-overlays.img')
    args = p.parse_args()
    try:
        run(factory_images(args.project/'recovery'/FACTORY),args.probe or args.project/'outputs/oriole-no-ufs')
    except (OSError,ValueError,struct.error,zipfile.BadZipFile,RuntimeError,EOFError) as e:
        sys.exit(f'Проверка остановлена: {e}')
