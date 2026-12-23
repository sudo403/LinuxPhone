import sys
def varint(b,i):
    r=0;s=0
    while True:
        c=b[i];i+=1;r|=(c&0x7f)<<s;s+=7
        if not c&0x80: return r,i
def fields(b):
    i=0;out=[]
    while i<len(b):
        t,i=varint(b,i);fn,wt=t>>3,t&7
        if wt==0: v,i=varint(b,i)
        elif wt==2:
            l,i=varint(b,i);v=b[i:i+l];i+=l
        elif wt==5: v=b[i:i+4];i+=4
        elif wt==1: v=b[i:i+8];i+=8
        else: raise ValueError(wt)
        out.append((fn,v))
    return out
TYPES={1:'double',2:'float',3:'int64',4:'uint64',5:'int32',6:'fixed64',7:'fixed32',8:'bool',9:'string',10:'group',11:'msg',12:'bytes',13:'uint32',14:'enum',15:'sfixed32',16:'sfixed64',17:'sint32',18:'sint64'}
LAB={1:'',2:'required ',3:'repeated '}
def msg(b,ind,pre):
    f=fields(b);name=[v for n,v in f if n==1][0].decode('utf-8','replace')
    full=pre+'.'+name
    print(f'{ind}message {full} {{')
    for n,v in f:
        if n==2:
            ff=dict();
            for a,c in fields(v): ff.setdefault(a,c)
            ty=TYPES.get(ff.get(5),'?')
            if ff.get(5) in (11,14): ty=ff[6].decode('utf-8','replace')
            print(f'{ind}  {LAB.get(ff.get(4),"")}{ty} {ff[1].decode('utf-8','replace')} = {ff[3]};')
        elif n==3: msg(v,ind+'  ',full)
        elif n==4: enum(v,ind+'  ',full)
    print(f'{ind}}}')
def enum(b,ind,pre):
    f=fields(b);name=[v for n,v in f if n==1][0].decode('utf-8','replace')
    vals=[]
    for n,v in f:
        if n==2:
            ff=dict(fields(v));vals.append(f'{ff[1].decode('utf-8','replace')}={ff.get(2,0)}')
    print(f'{ind}enum {pre}.{name} {{ '+' '.join(vals)+' }')
b=open(sys.argv[1],'rb').read()
for n,v in fields(b):
  try:
    f=fields(v);d=dict((a,c) for a,c in f if a in (1,2))
    pkg=d.get(2,b'').decode('utf-8','replace')
    print(f'// file {d[1].decode('utf-8','replace')} package {pkg}')
    for a,c in f:
        if a==3: print(f'//   import {c.decode('utf-8','replace')}')
        if a==4: msg(c,'','.'+pkg if pkg else '')
        if a==5: enum(c,'','.'+pkg if pkg else '')
  except Exception as e: print('// FEHLER',e)
