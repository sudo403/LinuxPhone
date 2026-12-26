"""Read-only review of the one known Devfreq STOP. Never grant a PASS."""
import hashlib
import json

from . import display_replay, evidence as ev
from safe.installer import require, Stop

OLD_HOST='c7453782946685be92e78b86abf3caa7d0153b11'
INPUTS='884ddb4e641d9d7574427791244be6ec5d89ea4c844910146dd40f40d2c494d6'
MISSING='Supervisor L351 · нет финального подтверждения · BAD_FINAL_RETURN / CONFIRMED_SOFTWARE_RETURN_MISSING'


def inventory(prior):
    from .suite import sources
    d=(prior/'devfreq').resolve(strict=True)
    require(d.parent==prior.parent and d.name.startswith('ni.'),'каталог Devfreq')
    raw=dict(prefix=display_replay.inventory(prior),sources=sources(d),
             stream=ev.sha(ev.stream(d)),shadow=ev.sha(prior/'devfreq.shadow.jsonl'))
    return hashlib.sha256(json.dumps(raw,sort_keys=True).encode()).hexdigest()


def review(prior,plan,identity):
    from . import suite
    saved=ev.load(prior/'suite.json')
    old=dict(plan,host_revision=OLD_HOST)
    require(prior==suite.recent(prior.parent) and saved['program']==old
            and plan['kits']['NI-03.9.1']['revision']==display_replay.BASE
            and saved['status']=='STOP' and list(saved['steps'])==ev.ORDER
            and [r['status'] for r in saved['steps'].values()]==['PASS']*8+['STOP']+['BLOCKED']*4
            and inventory(prior)==INPUTS,'не исходная программа Devfreq или изменены свидетельства')
    prefix=suite.restore(prior.parent,prior,old,identity,display_replay.BASE)
    failed=(prior/'devfreq').resolve(strict=True)
    require(len(prefix)==8 and suite.history(prior.parent)==[d for _,d,*_ in prefix]+[failed],
            'другая цепочка испытаний')
    try:
        ev.verify(failed,'devfreq',identity,display_replay.BASE)
    except Stop as exc:
        require(str(exc)==MISSING,'неожиданный результат Devfreq · '+str(exc))
    else:
        raise Stop('не воспроизведён исходный STOP Devfreq')
    require(inventory(prior)==INPUTS,'изменения при чтении ACM')
    print('Проверены 8 PASS. Devfreq остаётся STOP · '+MISSING)
    print('Приём ACM отделён от записи журнала. Причина потери на Pixel не установлена.')
    return prefix
