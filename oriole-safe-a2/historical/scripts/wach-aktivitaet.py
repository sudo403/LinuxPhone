#!/usr/bin/env python3
"""Auswertung der Aktivitäts-Abzüge aus akku-wach.sh: Interrupts/s, Leerlaufanteile je Kern und Zustand,
Weckquellen (aktive Zeit, Ereignisse), CPU-Zeit je Kern. Aufruf: wach-aktivitaet.py VOR NACH"""
import sys, os
v, n = sys.argv[1], sys.argv[2]
rd = lambda d, f: open(os.path.join(d, f)).read() if os.path.exists(os.path.join(d, f)) else ''
dt = float(rd(n, 'uptime').split()[0]) - float(rd(v, 'uptime').split()[0])
print(f'Fenster {dt:.1f} s')

def irq(t):
    r = {}
    for l in t.splitlines()[1:]:
        p = l.split()
        if not p: continue
        k = p[0].rstrip(':'); z = []
        for x in p[1:]:
            if x.isdigit(): z.append(int(x))
            else: break
        r[k] = (sum(z), ' '.join(p[1 + len(z):])[:60])
    return r
a, b = irq(rd(v, 'irq')), irq(rd(n, 'irq'))
d = sorted(((b[k][0] - a.get(k, (0,))[0], k, b[k][1]) for k in b), reverse=True)
print('\nInterrupts/s (Summe aller Kerne):')
tot = 0
for x, k, nm in d:
    tot += x
    if x > 0: print(f'  {x/dt:8.2f}  {k:>6}  {nm}')
print(f'  gesamt {tot/dt:.1f}/s')

def idle(t):
    r = {}
    for l in t.splitlines():
        p = l.split()
        if len(p) >= 5: r[(p[0], p[1])] = (p[2], int(p[3]), int(p[4]))
    return r
a, b = idle(rd(v, 'idle')), idle(rd(n, 'idle'))
print('\nLeerlauf je Kern (Anteil der Zeit, Eintritte/s):')
kerne = sorted({k[0] for k in b}, key=lambda c: int(c[3:]))
for c in kerne:
    s = []
    for (cc, st), (nm, u, t) in sorted(b.items()):
        if cc != c: continue
        au, at = a[(cc, st)][1:]
        s.append(f'{nm} {100*(t-at)/1e6/dt:5.1f} % {(u-au)/dt:6.1f}/s')
    print(f'  {c:6} ' + ' | '.join(s))

def ws(t):
    r = {}
    ls = t.splitlines()
    for l in ls[1:]:
        p = l.split()
        if len(p) >= 7: r[p[0]] = (int(p[2]), int(p[6]))  # wakeup_count?, active_since.. -> nutze event_count, total_time
    return r
def ws2(t):
    r = {}
    ls = t.splitlines()
    if not ls: return r
    hdr = ls[0].split()
    for l in ls[1:]:
        p = l.split()
        if len(p) < len(hdr): continue
        off = len(p) - (len(hdr) - 1)
        name = ' '.join(p[:off + 1 - 1]) if off > 1 else p[0]
        vals = dict(zip(hdr[1:], map(int, p[off:])))
        r[name] = vals
    return r
a, b = ws2(rd(v, 'ws')), ws2(rd(n, 'ws'))
print('\nWeckquellen (aktive Zeit ms / Ereignisse im Fenster):')
z = []
for k, vv in b.items():
    aa = a.get(k, {})
    tt = vv.get('total_time', 0) - aa.get('total_time', 0)
    ev = vv.get('event_count', 0) - aa.get('event_count', 0)
    if tt or ev: z.append((tt, ev, k))
for tt, ev, k in sorted(z, reverse=True)[:25]: print(f'  {tt:8d} ms {ev:5d}  {k}')

def stat(t):
    r = {}
    for l in t.splitlines():
        p = l.split()
        if p and p[0].startswith('cpu') and p[0] != 'cpu': r[p[0]] = list(map(int, p[1:]))
    return r
a, b = stat(rd(v, 'stat')), stat(rd(n, 'stat'))
print('\nCPU belegt je Kern (user+sys+irq+softirq, % des Fensters):')
print('  ' + '  '.join(f'{c}:{100*(sum(b[c][i]-a[c][i] for i in (0,1,2,5,6))/100)/dt:.1f}' for c in sorted(b, key=lambda c:int(c[3:]))))
print('\ncpupm (nach):'); print(rd(n, 'cpupm')[:3000])
