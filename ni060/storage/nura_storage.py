"""NI-06.0, автономный офлайн-стенд. Единственная цель записи — новый обычный файл."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess as sp
import sys
import tempfile

MIB = 1 << 20
DISK = 'userdata.ext4'
SAVE = 'backup/backup.ext4'
SAVE_HASH = 'backup/backup.sha256'
META = '/nura.json'
NAMES = {'rootfs': 'root.sqfs', 'boot': 'boot.img', 'vendor_boot': 'vendor_boot.img', 'modules': 'modules.sqfs'}
SIGNATURE = {'root.sqfs': b'hsqs', 'modules.sqfs': b'hsqs', 'boot.img': b'ANDROID!', 'vendor_boot.img': b'VNDRBOOT'}
SHARED = ('home', 'NetworkManager', 'bluetooth', 'documents')
PLAN = {
    'install': 'Проверить резервные копии. Уничтожить Android и все данные userdata, создать LUKS2/ext4, записать поколение A, проверить и загрузить. Только после отдельного подтверждения.',
    'update': 'Проверить комплект, записать новое поколение в неактивное место, оставить предыдущую базу до проверки нового запуска.',
    'trial': 'Списать попытку до передачи управления новому ядру. При отсутствии подтверждения вернуться к прежнему.',
    'confirm': 'Подтвердить пробную загрузку по результатам проверок.',
    'rollback': 'Сверить предыдущий комплект и вернуть его вместе с соответствующим пользовательским слоем.',
    'backup': 'Сделать автономную резервную копию с проверкой, хранить отдельно от телефона.',
    'restore': 'Сверить копию и совместимость, вернуть том из копии. Утратятся все изменения после копии.',
    'status': 'Сверить геометрию и целостность.',
}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def regular(path):
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_size > 0, f'Требуется обычный файл {path.name}')
    return st.st_size


def digest(path):
    regular(path)
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def run(*cmd, cwd=None):
    r = sp.run(cmd, env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'},
               cwd=cwd, capture_output=True, timeout=900)
    need(not r.returncode, f'{cmd[0]}: {(r.stderr or r.stdout)[-240:].decode(errors="replace")}')
    return r


def diskcmd(img, command, write=False, cwd=None):
    # Команды и имена внутри образа берутся только из закрытого набора.
    r = run('debugfs', *(['-w'] if write else []), '-R', command, img, cwd=cwd)
    need(len(r.stderr.splitlines()) == 1 and r.stderr.startswith(b'debugfs '),
         r.stderr[-240:].decode(errors='replace'))
    return r.stdout


def validate(img, state, slot):
    need(slot in ('A', 'B') and slot in state['slots'], 'Поколение отсутствует')
    files = state['slots'][slot]
    need(isinstance(files, dict) and {'root.sqfs', 'boot.img'} <= files.keys() <= SIGNATURE.keys(),
         'Состав поколения')
    for name, expected in files.items():
        # Потоковая проверка фактически записанных данных через ext4, без распаковки на SSD.
        with sp.Popen(['debugfs', '-R', f'cat /{slot}/{name}', img],
                      stdout=sp.PIPE, stderr=sp.PIPE) as proc:
            actual = hashlib.file_digest(proc.stdout, 'sha256').hexdigest()
            result = proc.stderr.read()
            need(not proc.wait() and len(result.splitlines()) == 1 and actual == expected,
                 f'Повреждён /{slot}/{name}')


def load(img):
    regular(img)
    run('e2fsck', '-fn', img)
    wrapper = json.loads(diskcmd(img, 'cat ' + META))
    data = wrapper['data']
    need(hashlib.sha256(encoded(data)).hexdigest() == wrapper['sha256'], 'Контрольная сумма метаданных')
    need(isinstance(data['slots'], dict)
         and (data['phase']=='stable' or (len(data['slots'])==2 and data.get('fallback') is None))
         and data['format'] == 'ni060-virtual-v1' and data['active'] in ('A','B')
         and data['phase'] in ('stable','pending','spent')
         and data['active'] in data['slots'] and data['slots'].keys() <= {'A','B'}
         and data.get('fallback') in (None, 'A', 'B') and data.get('fallback') != data['active']
         and (data.get('fallback') is None or data['fallback'] in data['slots']),
         'Ошибка формата состояния')
    return data


def encoded(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':')).encode()


def save(tmp, img, state, first):
    if not first:
        diskcmd(img, 'rm '+META, True)
    (tmp/'meta').write_bytes(encoded({'data':state, 'sha256':hashlib.sha256(encoded(state)).hexdigest()}))
    diskcmd(img, 'write meta '+META, True, tmp)
    sync(img)
    need(load(img) == state, 'Ошибка повторного чтения состояния')


def stage(tmp, img, files, slot, state):
    previous = state['slots'].get(slot, {})
    if previous:
        need(files.keys() == previous.keys(), 'Изменился состав комплекта')
        # Reuse a previously booted slot, retaining its exact local changes for
        # offline migration. Rename directories within the SAME parent only, in
        # the unpublished copy. debugfs link/unlink leave link counts untouched.
        archives = state.setdefault('archives', [])
        need(isinstance(archives, list), 'Ошибка формата архива слоёв')
        revision = len(archives) + 1
        for sub in ('upper', 'work'):
            path = f'/{slot}/{sub}'
            diskcmd(img, f'link {path} {path}.{revision}', True)
            diskcmd(img, f'unlink {path}', True)
            diskcmd(img, f'mkdir {path}', True)
        archives.append(dict(slot=slot, revision=revision, files=previous))
    for name, path in files.items():
        if name in previous:
            diskcmd(img, f'rm /{slot}/{name}', True)
        # Без подстановки имени исходного файла в команды debugfs.
        (tmp/name).symlink_to(path)
        diskcmd(img, f'write {name} /{slot}/{name}', True, tmp)
    state['slots'][slot] = {k: digest(v) for k, v in files.items()}
    validate(img, state, slot)


def inspect(args):
    if args.layout:
        here = Path(__file__).resolve().parent
        path = here/'layout.py'
        if not path.is_file():
            path = here.parents[1]/'ni050/storage/layout.py'
        spec = importlib.util.spec_from_file_location('layout', path)
        layout = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(layout)
        need(regular(args.layout) <= 8*MIB, 'Слишком большой журнал')
        with args.layout.open() as f:
            info = layout.parse(f)
        disks = info['disks']
        need(sorted(d['android_exact'] for d in disks) == [[k] for k in layout.android],
             'Группы разделов расходятся с A2')
        data = next(r for d in disks for r in d['rows'] if r['name']=='userdata')
        print(f"Недоверенная карта GPT, {len(disks)} LU, {info['bytes']} Б. userdata {data['bytes']} Б.")
    files = {}
    for option, name in NAMES.items():
        path = getattr(args, option)
        if path is None:
            continue
        need(regular(path) >= 96, 'Слишком короткий образ')
        with path.open('rb') as f:
            need(f.read(len(SIGNATURE[name])) == SIGNATURE[name], 'Ошибка формата '+name)
        files[name] = path.resolve()
    if args.manifest:
        need(regular(args.manifest) < MIB, 'Манифест слишком большой')
        expected = json.loads(args.manifest.read_bytes())
        need(expected == {k: digest(v) for k,v in files.items()}, 'Несогласованный набор образов')
    return files


def operate(args):
    cmd, folder = args.action, args.virtual
    files = inspect(args)
    if folder is None:
        print(PLAN[cmd])
        if cmd == 'install':
            print('Кандидат · userdata целиком в прежних границах. Загрузка · пары boot и vendor_boot '
                  'A/B только после проверки цепочек. Android, приложения, фотографии и файлы на '
                  'userdata будут потеряны. GPT, super, metadata, EFS, калибровки, persist, '
                  'bootloader, radio и devinfo исключены из плана записи.')
        if files:
            print('Подготовленные файлы, байт ·', {k: regular(v) for k, v in files.items()})
        print('BLOCKED · запись на Pixel недоступна. Нужны проверенные GPT четырёх LU, завершённая OTA, '
              'подтверждённые слоты и AVB на A2, проверка Rescue, резервирование, загрузка с LUKS2 и '
              'квалификация переключения A/B. Android, GPT, EFS, persist и devinfo не изменены.')
        return 0 if args.dry_run or cmd=='status' else 2
    need(64 <= args.size_mib <= 32768, 'Недопустимый размер тома')
    if cmd in ('install', 'update'):
        need({'root.sqfs', 'boot.img'} <= files.keys(), 'Укажите --rootfs и --boot')
    else:
        need(not files, 'Образы нужны только для install/update')
    folder = folder.absolute()
    if cmd == 'install':
        need(not os.path.lexists(folder), 'Установка требует нового каталога')
        need(sum(regular(p) for p in files.values()) + 16*MIB < args.size_mib*MIB, 'Недостаточно места на томе')
        if args.dry_run:
            print(f'Только стенд, без записи · {cmd} · {folder}')
            return 0
        # Не оставлять незавершённый каталог, если проверка образа не прошла.
        with tempfile.TemporaryDirectory(dir=folder.parent) as scratch:
            candidate = Path(scratch)/'new'
            candidate.mkdir(mode=0o700)
            (candidate/'.ni060').write_bytes(b'virtual-only-v1')
            sync(candidate/'.ni060')
            transact(candidate, args, files)
            need(not os.path.lexists(folder), 'Цель установки занята')
            os.rename(candidate, folder)
            sync(folder.parent)
        print('VIRTUAL install OK · активное A · stable')
        return 0
    st = folder.lstat()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() and not st.st_mode & 0o077, 'Не личный каталог')
    marker = folder/'.ni060'
    need(regular(marker) == 15 and marker.read_bytes()==b'virtual-only-v1', 'Нет признака стенда')
    with marker.open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        transact(folder, args, files)
    return 0


def transact(folder, args, files):
    cmd = args.action
    target = folder/DISK
    source = folder/SAVE if cmd=='restore' else target
    if cmd=='restore':
        need(stat.S_ISDIR(source.parent.lstat().st_mode), 'Нет каталога копии')
        need(regular(folder/SAVE_HASH) == 64 and digest(source)==(folder/SAVE_HASH).read_text(),
             'Резервная копия не прошла проверку')
        if os.path.lexists(target):
            regular(target)
    if cmd=='install':
        state = dict(format='ni060-virtual-v1', active='A', phase='stable', slots={}, fallback=None)
    else:
        state = load(source)
        active = state['active']
        other = 'B' if active=='A' else 'A'
        if cmd=='rollback' and state['phase']=='stable':
            need(state.get('fallback')==other, 'Нет подтверждённого предыдущего поколения')
            validate(source, state, other)
        else:
            validate(source, state, active)
        if cmd in ('status','backup','restore'):
            for slot in state['slots']:
                if slot!=active:
                    validate(source, state, slot)
        if cmd=='status':
            print(json.dumps(state, sort_keys=True))
            return
        if cmd=='backup':
            need(not os.path.lexists((folder/SAVE).parent), 'Копия уже существует')
        if cmd in ('backup','restore','update'):
            need(state['phase']=='stable', 'Сначала завершите пробную загрузку')
        if cmd=='update':
            need(files.keys()==state['slots'][active].keys(), 'Состав поколения изменился')
        if cmd in ('trial', 'confirm'):
            expected = 'pending' if cmd=='trial' else 'spent'
            need(state['phase']==expected, 'Нет подходящей пробной загрузки')
            validate(source, state, other)
        if args.dry_run:
            print(f'Только стенд, без записи · {cmd} · {folder} · {active} · {state["phase"]}')
            return
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        tmp = Path(temp)
        img = tmp/'disk'
        if cmd=='install':
            with img.open('xb') as f:
                f.truncate(args.size_mib*MIB)
            run('mkfs.ext4','-q','-b','4096','-m','2','-O','^metadata_csum_seed,^orphan_file','-L','NURA-VM',img)
            for d in ['A','B','shared', *['shared/'+x for x in SHARED],
                      *[s+'/'+x for s in 'AB' for x in ('upper','work')]]:
                diskcmd(img, 'mkdir /'+d, True)
            stage(tmp,img,files,'A',state)
        else:
            run('cp','--reflink=auto','--sparse=always',source,img)
            if cmd in ('backup', 'restore'):
                checksum = digest(img)
                need(checksum==digest(source), 'Ошибка копирования')
                if cmd=='backup':
                    # Пара образ + хеш публикуется одной операцией.
                    bundle = tmp/'snapshot'
                    bundle.mkdir()
                    img.rename(bundle/'backup.ext4')
                    (bundle/'backup.sha256').write_text(checksum)
                    sync(bundle/'backup.ext4')
                    sync(bundle/'backup.sha256')
                    sync(bundle)
                    os.rename(bundle, (folder/SAVE).parent)
                    sync(folder)
                    print('VIRTUAL backup OK · проверено чтением')
                    return
            if cmd=='update':
                stage(tmp,img,files,other,state)
                state.update(phase='pending', fallback=None)
            elif cmd=='trial':
                state['phase']='spent'
            elif cmd=='confirm':
                state.update(active=other, phase='stable', fallback=active)
            elif cmd=='rollback':
                if state['phase']=='stable':
                    state.update(active=other, fallback=None)
                state['phase']='stable'
        if cmd!='restore':
            save(tmp,img,state,cmd=='install')
        sync(img)
        os.replace(img, target)
        sync(folder)
        if cmd=='install':
            return
    print(f"VIRTUAL {cmd} OK · активное {state['active']} · {state['phase']}")
    if cmd=='trial':
        print(f'Одна попытка {other} израсходована. Без confirm загрузить {active}.')


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('action', choices=PLAN)
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--virtual', type=Path, metavar='DIR')
    p.add_argument('--size-mib', type=int, default=2048)
    for name in [*NAMES,'layout','manifest']:
        p.add_argument('--'+name.replace('_','-'), type=Path)
    try:
        return operate(p.parse_args())
    except (OSError, ValueError, KeyError, AttributeError, TypeError, sp.TimeoutExpired) as e:
        print('STOP ·', e, file=sys.stderr)
        return 2


if __name__=='__main__':
    sys.exit(main())
