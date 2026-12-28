"""Source-level consistency of GS101 PKTPROC descriptors. No MMIO or CPIF."""
from pathlib import Path
import re
import sys


def check(source):
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)

    def values(name):
        [words] = re.findall(r'^\s*'+re.escape(name)+r'\s*=\s*<([^>]+)>;',text,re.M)
        return [int(word,0) for word in words.split()]

    def scalar(name):
        [value] = values(name)
        return value

    def require(ok):
        if not ok:
            raise ValueError('inconsistent CP shared memory map')

    windows = {}
    for node,body in re.findall(r'\b(cp(?:_msi)?_rmem(?:_[12])?):\s*[^{}]*\{([^{}]+)\}',text):
        words,=re.findall(r'reg\s*=\s*<([^>]+)>;',body)
        high,base,size=map(lambda x:int(x,0), words.split())
        require(not high and size>0 and node not in windows)
        windows[node]=(base,size)
    require(windows==dict(cp_rmem_1=(0xe8000000,28<<20),cp_rmem_2=(0xee000000,4<<20),
                          cp_rmem=(0xf0000000,8<<20),cp_msi_rmem=(0xf6200000,4096)))
    expected=[('IPC','cp_rmem',4<<20),('MSI','cp_msi_rmem',4096),
              ('PKTPROC','cp_rmem_1',28<<20),('PKTPROC_UL','cp_rmem_2',4<<20)]
    for index,(label,node,length) in enumerate(expected):
        [body]=re.findall(r'region,name\s*=\s*"'+label+r'";([^{}]+)',text)
        for prop,value in [('rmem',index),('offset',0),('size',length)]:
            [item]=re.findall('region,'+prop+r'\s*=\s*<([^>]+)>;',body)
            require(int(item,0)==value)
        require(length<=windows[node][1])
    ordered=sorted(windows.values())
    for (base,size),(next_base,_) in zip(ordered,ordered[1:]):
        require(base+size <= next_base)
    for side,index,num in (('dl',1,1),('ul',2,2)):
        base,size=windows[f'cp_rmem_{index}']
        name=f'pktproc_{side}_'
        require(scalar(name+'num_queue') == num and scalar(name+'max_packet_size')==2048)
        require(scalar(name+'use_hw_iocc')==1 and scalar(name+'support')==1)
        cursor=base
        for region in ('info','desc','buff'):
            prefix=name+region+'_rgn_'
            begin=windows['cp_rmem_1'][0]+scalar(prefix+'offset')
            length=scalar(prefix+'size')
            require(begin==cursor and length>0 and scalar(prefix+'cached')==1)
            cursor=begin+length
        require(cursor==base+size)


if __name__=='__main__':
    source=Path(sys.argv[1]).read_text()
    check(source)
    for old,new in [('0x3df000','0x3df001'),('0x100000','0x100001'),('0xee000000','0xe8000000')]:
        try:
            check(source.replace(old,new))
        except ValueError:
            continue
        raise AssertionError('bad map accepted')
    print('PASS CPIF source map, 4 windows and 6 regions, 3 negative tests, bus isolation NOT TESTED')
