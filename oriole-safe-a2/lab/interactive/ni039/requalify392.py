"""One immutable historical boundary. Only 03.6.1 can transfer."""
import subprocess as sp
import sys
from . import evidence as ev
from .acm_review import inventory
from safe.installer import require

OLD_HOST='82f579da1260e942f266a55143ecbf80ba9e012d'
OLD_REV='af2a0fe813df907f390711006f50298f7c1fb4aa'
INPUTS='218e42dc26c52c3170766530c4033070e7940734c88ca5d34f84e6b0a88de944'
READ_OLD="""
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from lab.interactive import launcher as app
from lab.interactive.ni039 import suite as s, evidence as ev
from safe.installer import require, Stop
prior=Path(sys.argv[2])
rev=app.check_host()
require(rev==sys.argv[3],'revision')
who=ev.load(app.BASE/'baseline.json')['id']
prefix=s.restore(prior.parent,prior,s.program(app),who,rev)
failed=(prior/'devfreq').resolve(strict=True)
require(len(prefix)==8 and s.history(prior.parent)[-1]==failed,'цепочка NI-03.9.1')
try:
    ev.verify(failed,'devfreq',who,rev)
except Stop as exc:
    require(str(exc)=='нет непрерывного подтверждения policy0','изменение причины STOP')
else:
    raise Stop('не воспроизведён STOP')
last=ev.load(failed/'cpufreq-operations.json')[-3:]
require([(r['policy_id'],r['mono_us'],r['pending_max']) for r in last]==
        [(0,63799113,1803000),(4,63799113,1999000),(6,63799113,1745000)],'другой переход CPUFreq')
"""

def requalify(app,prior,plan,identity,rev):
    from . import suite
    logs=app.P/'logs'
    old=app.V.with_name('oriole-interactive-03.9.1')
    src=app.P/'work/ni0391acm/src/oriole-safe-a2'
    require(prior==suite.recent(logs) and prior and inventory(prior)==INPUTS,'нужен исходный STOP Devfreq NI-03.9.1')
    saved=ev.load(prior/'suite.json')
    require(saved['status']=='STOP' and [saved['steps'][k]['status'] for k in ev.ORDER]==
            ['PASS']*8+['STOP']+['BLOCKED']*4 and saved['program']['kits']['NI-03.6.1']==plan['kits']['NI-03.6.1']
            and all(saved['program'][k]==plan[k] for k in ('baseline','stock')),'смена baseline или истории')
    require(sp.check_output(['git','rev-parse','HEAD'],cwd=src,text=True).strip()==OLD_HOST
            and not sp.check_output(['git','status','--porcelain'],cwd=src),'изменён прежний анализатор')
    sp.run([sys.executable,'-IB','-c',READ_OLD,str(src),str(prior),OLD_REV],stdin=sp.DEVNULL,check=True)
    for name in ('Image','Image.lz4','kernel.config','ram-overlays.img','vendor_boot.img','vendor.cpio.lz4',
                 'gs101-oriole.dtb','bootconfig','checks/modules.builtin','checks/modules.order'):
        require(ev.sha(old/name)==ev.sha(app.V/name),'изменилась аппаратная база '+name)
    for name in ('boot.img','nura.sqfs','init','initramfs'):
        require(ev.sha(old/name)!=ev.sha(app.V/name),'нет нового компонента '+name)
    d=logs/saved['steps']['power361']['run']
    proof=ev.verify(d,'power361',identity,rev)
    require(suite.history(logs)==[d] and ev.chain(logs,identity,rev,'power')==[('power361',d)]
            and inventory(prior)==INPUTS,'новая попытка или изменение источников')
    info=dict(previous=prior.name,previous_status='STOP',previous_host=OLD_HOST,inputs_sha256=INPUTS,
              previous_review='Подтверждён STOP Devfreq с тремя PENDING. Повтор с Power на новом boot и SquashFS.')
    return [('power361',d,proof,prior/'power361.shadow.jsonl')],info
