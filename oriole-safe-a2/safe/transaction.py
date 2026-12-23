"""In-memory reference transaction. No device I/O and no activation capability."""
from .installer import blockers, digest, encode, require, Stop, plan

class MemoryDevice:
    def __init__(self,facts,fault=None):
        self.facts=facts
        self.storage={}
        self.fault=fault
        self.calls=[]

    def write(self,name,buf):
        require(name in ('boot_b','vendor_boot_b'),'forbidden operation')
        self.calls.append(name)
        if self.fault==(name,'disconnected'):
            raise Stop('disconnected')
        self.storage[name]=bytes(buf)
        if self.fault==(name,'partial'):
            self.storage[name]=buf[:-1]
        if self.fault==(name,'power'):
            raise InterruptedError('power loss')
        if self.fault==(name,'identity'):
            self.facts['id']='changed'
        return None if self.fault==(name,'ambiguous') else 'OKAY'

    def activate(self,*args):
        raise Stop('no qualified slot switch or automatic fallback')

def stage(device,identity,images,hashes,log):
    require(type(device) is MemoryDevice,'unqualified device')
    require(set(images)==set(hashes)=={'boot_b','vendor_boot_b'},'wrong pair')
    start=encode(device.facts)
    def preflight():
        require(not blockers(device.facts,identity) and start==encode(device.facts),'state drift')
        for name,data in images.items():
            require(type(data) is bytes and 0<len(data)<=device.facts['sizes'][name] and
                    digest(data)==hashes[name],'bad candidate')
    preflight()
    log.append('begin',digest(start+encode(hashes)))
    for name in ('boot_b','vendor_boot_b'):
        preflight()
        log.append('intent',name)
        require(device.write(name,images[name])=='OKAY','unknown result')
        preflight()
        require(digest(device.storage[name])==hashes[name],'readback failed')
        log.append('verified',name)
    log.append('staged','inactive only')

def simulate(recovery=False):
    # Synthetic inputs cannot contribute facts to the live policy.
    events=[]
    class Trace:
        def append(self,event,step):
            events.append([event,step])
    if recovery:
        return [['review-only',x] for x in plan(True)]
    from .fixtures import lab_facts
    data={'boot_b':b'fixture:kernel','vendor_boot_b':b'fixture:ramdisk'}
    stage(MemoryDevice(lab_facts()),'fixed',data,{k:digest(v) for k,v in data.items()},Trace())
    return events
