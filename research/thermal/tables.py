"""Produce numeric, non-identifying tables from the same rows as the plots."""
from statistics import fmean


def fmt(v):
    return '—' if v is None else f'{v:.2f}'.rstrip('0').rstrip('.')


def group(items):
    return ' / '.join(map(fmt,items))


def report(data):
    out=['# Измерения и результаты расчёта','',
         'Источник — числовые поля событий NI. [Метод и причины возврата](PHYSICAL_THERMAL_ANALYSIS.md) · [Сценарии](THERMAL_POLICY_COMPARISON.md). Прочерк означает отсутствие данных или события. Время в секундах, округление только при выводе.','']
    def table(title,caption,headers,fn):
        out.extend(['## '+title,'',caption,'','|'+headers+'|','|'+'---|'*(1+headers.count('|'))])
        for r in data:
            out.append('|'+r['id']+'|'+'|'.join(map(str,fn(r,r['s'])))+'|')
        out.append('')

    def temps(r,s):
        return [r['version']+' '+r['mode'],f"{r['n']} / {len(s)} / {sum('sensor' in b for b in s)}",
                group([s[0]['t'],s[-1]['t']]),group(max(b[k] for b in s) for k in 'big mid little g3d isp tpu'.split()),
                group([min(b['bat'] for b in s),max(b['bat'] for b in s)]),group(r['android']),r['end']]
    table('Термозоны','Максимумы по основному ряду в °C могут относиться к разным моментам. Android до и после — отдельные снимки без синхронизации.',
          'ni.*|NI и режим|beat / уник. / с sensor_us|начало / конец|Big / Mid / Little / GPU / ISP / TPU|АКБ min / max|Android АКБ до / после|reason',temps)

    def cpu(r,s):
        def ext(k,fn=max):
            return fn((b[k] for b in s if b[k] is not None),default=None)
        return [group(max(b['freq'][j] for b in s) for j in (0,4,6)),
                group(fmean(b['load'][j] for b in s if b['load'][j] is not None) for j in range(3)),
                group(max(b['load'][j] for b in s if b['load'][j] is not None) for j in range(3)),
                sum(b['freq'][6]==2802 for b in s),group([ext('gpu_MHz'),ext('gpu_busy')]),
                group([ext('mW',min),ext('mW')]), sum(b['charging']==1 for b in s),
                sum(b['cooling']==1 for b in s) if ext('cooling') is not None else '—',
                len(r['ops'])]
    table('Нагрузка и питание','CPU в порядке L/M/B. Частоты — срез CPU0/4/6 в МГц. Загрузка — среднее по ядрам кластера, затем статистика по доступным срезам в %. Счётчики не равны длительности. P — знаковая оценка на клеммах АКБ, мВт. C351 — число записей по policy, включая повторные проверки.',
          'ni.*|max МГц|средняя %|max %|X1 2802, n|GPU max МГц / busy %|P min / max|Charging, n|cooling=1, n|C351',cpu)

    def rise(r,s):
        rates=[x['db'] for x in s if 'db' in x]
        hot=[x for x in s if x['p']>=70]
        imax=max(range(len(s)),key=lambda i:s[i]['big'])
        nxt=s[imax+1] if imax+1<len(s) else {}
        return [group([min(rates),max(rates)]),fmt(s[imax]['t']),fmt(nxt.get('db')),len(hot),
                fmt(max((x['span'] for x in hot),default=None)),sum(x['limited'] for x in s),
                group([sum(x[1]=='big' for x in r['detail']),max((x[2] for x in r['detail'] if x[1]=='big'),default=None)]),
                len(r['flight']),group([r['runtime'].count('active'),r['runtime'].count('suspended')])]
    table('Динамика Big и дополнительные чтения','Скорости в °C/с. Спад — разность на следующем интервале за первым максимумом. P здесь максимум шести зон. Размах серии ≥70 — наибольший интервал от первого до последнего подряд сработавшего отсчёта. 0 означает одиночные точки. DETAIL имеет отдельную шкалу приёма.',
          'ni.*|min / max dBig/dt|t max|спад|P≥70 n|размах, с|limited n|DETAIL Big n / max °C|flight n|GPU active / suspended n',rise)

    def windows(r,s):
        b=max(s,key=lambda b:b['p'])
        return [group([b['t'],b['p']]),group(b.get('m'+str(w)) for w in (1,3,5,10,30,60)),
                fmt(b['ema']),group(max((x.get('m'+str(w)) for x in s if 'm'+str(w) in x),default=None) for w in (1,3,5,10,30,60)),
                group([max(x['ema'] for x in s),max(x['dp'] for x in s if 'dp' in x)])]
    table('Сглаживание максимума шести зон','В окнах 1 / 3 / 5 / 10 / 30 / 60 с использованы только попавшие в окно точки. EMA с τ=3 с. Все температуры в °C, производная в °C/с.',
          'ni.*|t / Pmax|средние в момент Pmax|EMA в этот момент|max средних за сеанс|max EMA / max dP/dt',windows)

    def detail(r,s):
        v=[(t,x) for t,k,x in r['detail'] if k=='big' and x is not None]
        if not v:
            return ['—']*3
        t,high=max(v,key=lambda a:a[1])
        return [group([t,high]),group(fmean(x for tt,x in v if t-w<tt<=t)
                if v[0][0]<=t-w else None for w in (1,3,5,10,30,60)),
                fmt(max((y[0]-x[0] for x,y in zip(v,v[1:])),default=None))]
    table('Проверка на отдельном ряду DETAIL','Только Big, шкала приёмника. Окна по тем же шести длительностям на первом максимуме. Не смешивать с секундными максимумами зон.',
          'ni.*|t приёма / Big max|средние Big, °C|максимальный интервал приёма, с',detail)

    def marker(r,s):
        def first(k):
            return next((b['t'] for b in s if b[k]),None)
        def levels(k):
            return group(sum(b[k]==i for b in s) for i in range(4))
        return [levels('A'),levels('C'),group(first(k) for k in ('B','D','hotD')),
                group(first(k) for k in ('gpuStop','hard','Cstop')),
                sum(b['freq'][6]>b['cap'][2] for b in s)]
    table('Повторное воспроизведение','Расчёт по всем точкам, включая загрузку и данные после первого условного события. A и C — число срезов по уровням 0…3. B и D — первое достижение входа в PI. D тёплый — условие активного hint. A GPU моделирует чувствительную фазу на всём интервале. Сравнение с cap не является проверкой соблюдения лимита.',
          'ni.*|A, n|C, n|вход B / D / D тёплый|стоп A GPU / общий / C|CPU6 выше расчётного A, n',marker)
    return '\n'.join(out)
