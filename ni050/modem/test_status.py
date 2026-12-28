"""In-memory synthetic replies only, no radio, filesystem data or network."""
import ipaddress
import runpy
import struct
from pathlib import Path

reply = runpy.run_path(str(Path(__file__).with_name('status.py')))['reply']


def frame(mid, body, error=0):
    return struct.pack('<BBHHIBB',1,0,mid,len(body)+12,42,error,0)+body


def reject(*args, **kwargs):
    try:
        reply(*args,**kwargs)
    except ValueError:
        return 1
    raise AssertionError('unexpected acceptance')


data=bytearray(0x84)
struct.pack_into('<HBBB',data,0,0,1,2,3)
for i,ip in ((5,'192.0.2.2'),(9,'2001:db8::2'),(0x1a,'192.0.2.3'),(0x32,'2001:db8::3')):
    v=ipaddress.ip_address(ip).packed
    data[i:i+len(v)]=v
data[0x19]=3
struct.pack_into('<I',data,0x7f,1430)
pdp=frame(0x600,data)
assert reply(pdp,0x600,42,available_cids=[1]) == dict(response_ok=True,context_active=True,
       rmnet_index=0,mtu=1430,ipv4=True,ipv6=True,dns4=True,dns6=True)
for mode in 1,2:
    assert reply(frame(0x801,struct.pack('<I',mode)),0x801,42)['radio_on']==(mode==2)
for s in range(6):
    result=reply(frame(0x701,bytes([s,0,0,14])),0x701,42)
    assert result['registered']==result['lte']==(s in (1,5)) and result['roaming']==(s==5)
assert not reply(frame(0x701,b'',1),0x701,42)['response_ok']
assert not reply(frame(0x600,b'\1'+data[1:]),0x600,42)['context_active']
n=sum(reject(pdp[:i],0x600,42,available_cids=[1]) for i in range(len(pdp)))
n+=reject(pdp,0x600,43)
n+=reject(pdp,0x701,42)
n+=reject(pdp,0x600,42,available_cids=[2])
n+=reject(frame(0x4602,b''),0x4602,42)
n+=reject(frame(0x701,b'\0'*3),0x701,42)
n+=reject(frame(0x801,b'\0'*4),0x801,42)
for i,v in [(0,2),(1,1),(11,1),(14,0),(15,9),(16,4),(17,127),(12+0x19,4),(12+0x80,0)]:
    z=bytearray(pdp)
    z[i]=v
    n+=reject(z,0x600,42,available_cids=[1])
print(f'PASS SIT offline only, 11 synthetic replies, {n} rejected, no modem I/O')
