"""NI-03.8. No device APIs. Input and output are newline-delimited JSON."""
import json
import math
import sys
from collections import deque

ZONES = ('big', 'mid', 'little', 'g3d', 'isp', 'tpu', 'bat')
WINDOWS = (1, 3, 5, 10, 30, 60)
GAP = 1_500_000


class Series:
    def __init__(self):
        self.samples = deque(maxlen=2048)
        self.since = self.clear = None
        self.latched = False
        self.ema = None

    def step(self, t, v, threshold):
        q = self.samples
        dt = (t-q[-1][0])/1e6 if q else None
        rate = (v-q[-1][1])/dt if dt and dt > .05 else None
        self.ema = v if not dt else self.ema + (v-self.ema)*(-math.expm1(-dt/3))
        q.append((t, v))
        while len(q) > 1 and q[1][0] <= t-60_000_000:
            q.popleft()
        # Time weights are a statistic (backward interval assigned to the
        # sample at its end). No observations inserted, no padding across gaps.
        mean, peak = {}, {}
        for w in WINDOWS:
            left = t-w*1_000_000
            if q[0][0] > left:
                continue
            area, high, last, val = 0, v, t, v
            it = reversed(q)
            next(it)
            for stamp, x in it:
                high = max(high, val)
                area += (last-max(left, stamp))*val
                if stamp <= left:
                    break
                last, val = stamp, x
            mean[w], peak[w] = round(area/(w*1e6), 4), high
        if v >= threshold:
            self.since = self.since if self.since is not None else t
            self.latched = True
        else:
            self.since = None
        if v < threshold-3:
            if self.clear is None:
                self.clear = t
            if t-self.clear >= 3_000_000:
                self.latched = False
        else:
            self.clear = None
        return dict(C=v, mean=mean, maximum=peak, ema=round(self.ema, 4),
                    dC_s=round(rate, 4) if rate is not None else None,
                    cooling_C_s=round(max(0, -rate), 4) if rate is not None else None,
                    span_us=t-self.since if self.since is not None else None,
                    latched=self.latched, threshold_C=threshold)


class Shadow:
    def __init__(self):
        self.last = self.now = -1
        self.series = {}
        self.previous = None

    def step(self, frame):
        # Never mix host receipt time with device uptime.
        t, now = frame['us'], frame['now_us']
        if any(type(x) is not int or not 0 <= x < 2**63 for x in (t, now)):
            raise ValueError('clock')
        errors = []
        # A new heartbeat may carry the same sensor batch on shutdown.
        # Reuse statistics, never advance integration, extrema or dwell time.
        repeat=(t==self.last and self.previous is not None and now>self.now and
                frame.get('proxy') is False and frame.get('unit')=='mC' and
                frame['zones']==self.previous and
                all(type(frame['zones'].get(k)) is int for k in ZONES))
        if t < self.last or (t==self.last and not repeat) or now < self.now or now < t:
            errors.append('chronology')
        if now-t > GAP:
            errors.append('stale')
        if self.last >= 0 and t-self.last > GAP:
            errors.append('gap')
        if frame.get('unit') != 'mC':
            errors.append('units')
        if errors:
            self.previous=None
            self.series.clear()
        valid_time = not {'chronology', 'stale', 'units'}.intersection(errors)
        if valid_time:
            self.last, self.now = t, now
        values, hot, slow, fast, hard = {}, [], [], [], []
        for name in ZONES:
            v = frame['zones'].get(name)
            lo, hi, threshold = (-40000, 100000, 42) if name == 'bat' else (0, 200000, 70)
            if type(v) is not int or not lo <= v <= hi:
                errors.append('invalid:'+name)
                self.series.pop(name, None)
                continue
            x = v/1000
            if frame.get('unit') == 'mC' and x >= (46 if name == 'bat' else 90):
                hard.append(name)
            if not valid_time:
                continue
            if repeat:
                s=dict(self.cached[name])
            else:
                s=self.series.setdefault(name, Series()).step(t, x, threshold)
            s['age_us'] = None if frame.get('proxy') else now-t
            values[name] = s
            if s['latched']:
                hot.append(name)
            if (s['span_us'] or 0) >= 2_000_000 or s['mean'].get(10, -100) >= (38 if name == 'bat' else 55):
                slow.append(name)
            if (s['dC_s'] or 0) >= 6:
                fast.append(name)
        if not errors and frame.get('proxy') is False:
            self.previous=dict(frame['zones'])
            self.cached={k:dict(v) for k,v in values.items()}
        else:
            self.previous=None
        # Clock domain of logged worker decisions is independent of the batch.
        nura = frame.get('nura')
        if nura:
            nura = dict(nura, relative_us=now-nura['us'])
        action = ('STOP' if hard else 'INVALID' if errors else 'SUSTAINED' if slow
                  else 'HOLD' if hot or frame.get('limited') else 'WATCH' if fast else 'NATIVE')
        if repeat and not errors and not hard and not frame.get('limited'):
            action='REPEAT'
        return dict(us=t, now_us=now, action=action, faults=errors, repeated=repeat and not errors,
                    clock='heartbeat-proxy' if frame.get('proxy') else 'batch',
                    hard=hard, hot=hot, slow=slow, fast=fast,
                    limited=frame.get('limited'), zones=values,
                    nura=nura, linux=frame.get('linux'),
                    telemetry=frame.get('telemetry'))


def stream():
    observer = Shadow()
    for line in sys.stdin:
        try:
            result = observer.step(json.loads(line))
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            observer = Shadow()
            result = dict(action='INVALID', faults=['malformed'])
        print(json.dumps(result, separators=(',', ':'), allow_nan=False), flush=True)


if __name__ == '__main__':
    stream()
