"""Create a local report from a closed allow-list. Never export logs, private VM files or images of storage."""
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from installer import HERE, P, R, regular, sha

DOCS = {
    'INDEPENDENT_AUDIT':'Независимая приёмка',
    'REQUIREMENTS_MATRIX':'Матрица требований',
    'CPUFREQ_AUDIT':'CPUFreq и температура',
    'REGRESSION_REPORT':'Регрессионные испытания',
    'PERSISTENT_STORAGE_REPORT':'Постоянный слой и отказоустойчивость',
    'INSTALLATION_ARCHITECTURE':'Архитектура автономной загрузки',
    'HARDWARE_ROADMAP':'Wi-Fi, Bluetooth и звук',
    'FIRST_TRIAL':'Первая проба владельца',
    'HANDOFF':'Передача разработки',
}

def collect():
    serial=regular(R/'vm/audit/serial').read_text(errors='replace')
    samples=[(int(t),int(m),int(ready)) for t,ready,m in re.findall(
        r'NI03 sample (\d+) ready=(\d) fallback=0 .*?MemAvailable:\s+(\d+)',serial)]
    assert [r[0] for r in samples]==list(range(0,341,10))
    assert min(m for t,m,r in samples)==1889804
    replay=json.loads(regular(R/'checks/replay-final').read_text().splitlines()[-1])
    assert replay['state']=='INCOMPLETE' and replay['records']==93 and len(replay['negatives'])==8
    assert all(isinstance(r,list) and len(r)==4 and all(type(x) is int for x in r[:3])
               and r[3] in ('PENDING','CONFIRMED') for r in replay['negatives'])
    matrix=[row.strip('|').split('|') for row in (HERE/'REQUIREMENTS_MATRIX.md').read_text().splitlines()
            if re.match(r'^\|\d',row)]
    assert len(matrix)>=30 and all(len(row)==5 for row in matrix)
    boots=[]
    for slot,stage,label in [('A',1,'Установка A'),('A',2,'Перезапуск A'),('B',2,'Новая база B')]:
        log=regular(R/f'simulation/{slot}/vm/boot{stage}.private.log').read_text(errors='replace')
        assert 'NI037_SETTINGS_OK' in log
        match=re.search(r'^\[\s*(\d+\.\d+)\] bash\[\d+\]: FULLPERSIST_BOOT'+str(stage)+r'_READY file=PASS',log,re.M)
        if not match:raise ValueError('check measured guest marker '+label)
        boots.append([label,round(float(match[1]),2)])
    return dict(negatives=replay['negatives'],samples=samples,boots=boots,matrix=matrix)

def images():
    for n,c in [('home','Phosh'),('uname','Терминал ARM64'),('files','Файлы'),('settings','Нет NetworkManager'),
                ('firefox-home','Firefox'),('tapped','Сенсорный ввод'),('canvas-touch','Canvas 2D'),
                ('after-pair','Два контакта'),('soak','Ещё через 90 с')]:
        yield 'RAM',n,c,R/f'vm/audit/{n}.png'
    for n,c in [('osk2','Squeekboard'),('webgl-check','Проба WebGL')]:
        yield 'Ввод',n,c,R/f'vm/input-final/{n}.png'
    for n,c in [('boot1','Первая загрузка A'),('boot2','Повторный старт A')]:
        yield 'Диск',n,c,R/f'simulation/A/vm/{n}.png'
    for suffix,c in [('', 'Обновление B'),('-monitor','Обзор'),('-tab2','Задачи'),('-tab3','Тест'),('-tab4','Фон'),('-tab5','Сеть')]:
        yield 'Диск','updated'+suffix,c,R/f'simulation/B/vm/boot2{suffix}.png'
    for n,c in [('webgl','WebGL · llvmpipe'),('osk','Ввод в Firefox')]:
        yield 'Архив 03.6','old-'+n,c,P/f'outputs/oriole-interactive-03.6/screenshots/{n}.png'

def build(dest,revision):
    data=collect()
    data['images']=[]
    assert 'QMP sequence complete' in (R/'checks/input-final.log').read_text()
    assert 'Traceback' not in (R/'checks/input-final.log').read_text()
    dest.mkdir(mode=0o700)
    folder=dest/'screenshots'
    folder.mkdir()
    for group,n,c,src in images():
        target=folder/(n+'.png')
        shutil.copyfile(regular(src),target)
        assert sha(src)==sha(target)
        data['images'].append([group,n,c])
    links=''
    for stem,label in DOCS.items():
        filename=stem+'.md'
        shutil.copyfile(HERE/filename,dest/filename)
        links+=f'<li><a href="{filename}">{html.escape(label)}</a></li>'
    raw=json.dumps(data,ensure_ascii=False,indent=2)
    page=(HERE/'report.html.in').read_text().replace('@@LINKS@@',links).replace('@@DATA@@',raw.replace('<',r'\u003c'))
    (dest/'index.html').write_text(page)
    (dest/'results.json').write_text(raw+'\n')
    (dest/'REVISION').write_text(revision+'\n')
    manifest=''.join(f'{sha(f)}  {f.relative_to(dest)}\n' for f in sorted(dest.rglob('*')) if f.is_file())
    (dest/'SHA256SUMS').write_text(manifest)
    print(len(data['matrix']),'rows',len(data['images']),'images',sha(dest/'SHA256SUMS'))

if __name__=='__main__':
    if len(sys.argv)!=1 or R!=Path.home()/'Apps/LinuxPhone/work/ni037':
        raise SystemExit('fixed local workspace only')
    if subprocess.check_output(['git','status','--porcelain'],cwd=HERE):
        raise SystemExit('commit reviewed research files first')
    rev=subprocess.check_output(['git','rev-parse','HEAD'],cwd=HERE,text=True).strip()
    build(P/'outputs/oriole-interactive-03.7-research',rev)
