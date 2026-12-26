"""Laptop side. Consume a copy of existing events.jsonl on stdin, never ACM."""
import base64
import json
import re
import sys
# The wire schema is shared even when no Shadow consumer is installed.
ZONES = ('big','mid','little','g3d','isp','tpu','bat')
GAP = 1_500_000


def beat(line):
    m = dict(re.findall(r'(\w+)=([-0-9,]+)',line))
    def num(key):
        v = int(m.get(key,-99999999))
        return None if v == -99999999 else v
    values={k:num(k) for k in ZONES[:-1]}
    values['bat']=num('dC')*100 if num('dC') is not None else None
    fields='beat gpu_MHz gpu_busy mV mA mW battery charging online available_kB reason'
    data={k:num(k) for k in fields.split()}
    for k in ('MHz','cpu'):
        data[k]=[None if x=='-99999999' else int(x) for x in m[k].split(',')]
        if len(data[k])!=8:
            raise ValueError(k)
    t=int(m['uptime_ms'])*1000
    return dict(us=t,now_us=t,proxy=True,zones=values,unit='mC',linux={'cooling':num('cooling')},
                limited=num('limited'),telemetry=data)


class Decode:
    def __init__(self):
        self.tail=''
        self.frame=None
        self.ops={}
        self.extra=[]
        self.rx=-1

    def finish(self):
        f,self.frame=self.frame,None
        if not f:
            return
        for c in self.ops.values():
            self.extra.append(dict(us=c[0],policy=c[1],request_khz=c[4],readback_khz=c[5],
                cur_khz=c[6],errno=c[7],governor=c[27],format='C351-only'))
        self.ops.clear()
        f['telemetry']['policies']=self.extra
        self.extra=[]
        yield f

    def feed(self, event):
        src=event['source']
        if src=='event' and event['text'].startswith(('connected ','disconnected ')):
            yield from self.finish()
            self.__init__()
            if event['text'].startswith('disconnected '):
                yield {'loss':'silence' if event['text']=='disconnected timeout' else 'USB'}
            return
        if src!='phone':
            return
        rx=event.get('acm_rx_ns',event['monotonic_ns'])
        if type(rx) is not int or not 0<=rx<=event['monotonic_ns']:
            raise ValueError('ACM receive timestamp')
        if self.rx>=0 and (rx<self.rx or rx-self.rx>GAP*1000):
            yield from self.finish()
            self.__init__()
            yield {'loss':'rx_gap'}
        self.rx=rx
        chunk=base64.b64decode(event['raw'],validate=True).decode(errors='replace') if 'raw' in event else event['text']
        lines=(self.tail+chunk).split('\n')
        self.tail=lines.pop()
        if len(self.tail)>65536:
            raise ValueError('fragment')
        for line in lines:
            if line.startswith('NURA NI-0') and ' beat=' in line and ' big=' in line:
                yield from self.finish()
                self.frame=beat(line)
                self.frame['telemetry']['rx_ns']=rx
            elif line.startswith(('C351 ','X352 ','X036 ')):
                tag,*cols=line.split()
                a=list(map(int,cols))
                if len(a)!=(28 if tag=="X352" else 32) or a[1] not in (0,4,6):
                    raise ValueError('policy')
                key=tuple(a[:2])
                if tag=='C351':
                    if len(self.ops)>8:
                        raise ValueError('unpaired')
                    self.ops[key]=a
                else:
                    c=self.ops.pop(key)
                    age=a[11]
                    err=(age<0 or age>2**63-1 or a[18]>a[0] or c[31]>a[0]
                         or (tag=='X036' and (a[31] or a[30]<0)))
                    self.extra.append(dict(us=c[0],policy=c[1],request_khz=c[4],readback_khz=c[5],
                        cur_khz=c[6],errno=c[7],governor=c[27],state=a[10],why=a[17],
                        duration_us=None if err else age,clock_error=bool(err),format=tag))
                    if len(self.extra)>128:
                        raise ValueError('overflow')
            elif line.startswith('L351 '):
                a=list(map(int,line.split()[1:]))
                if self.frame:
                    self.frame['telemetry']['termination']={'us':a[0],'source':a[4],'reason':a[5]}
            elif self.frame and line.startswith('N32 '):
                _,kind,*cols=line.split()
                if kind=='limits':
                    mask,limited,reason,t=map(int,cols)
                    self.frame.update(mask=mask,limited=limited,us=t,proxy=False)
                    self.frame['telemetry']['reason']=reason
                elif kind=='thermal':
                    a=list(map(int,cols))
                    self.frame['nura']=dict(us=a[0],level=a[1],why=a[2],errors=a[3],rate_mC_s=a[4],caps_khz=a[6:9])
                elif kind=='flight':
                    a=list(map(int,cols))
                    rows=self.frame['telemetry'].setdefault('flight',[])
                    if len(a)!=20 or len(rows)>128:
                        raise ValueError('flight')
                    rows.append(a)
                elif kind=='counters':
                    self.frame['telemetry']['jobs_busy_delta']=list(map(int,cols))


def records(lines):
    decoder=Decode()
    for line in lines:
        try:
            yield from decoder.feed(json.loads(line))
        except (KeyError, ValueError, TypeError, IndexError, AttributeError):
            decoder=Decode()
            yield {'loss':'malformed'}
    yield from decoder.finish()
    if decoder.ops or decoder.extra or decoder.tail:
        yield {'loss':'incomplete','trailing_policies':decoder.extra}


if __name__=='__main__':
    for record in records(sys.stdin):
        print(json.dumps(record,separators=(',',':')),flush=True)
