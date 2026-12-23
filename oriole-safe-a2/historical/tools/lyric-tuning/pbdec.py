import sys,struct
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
        else: raise ValueError('wt %d'%wt)
        out.append((fn,wt,v))
    return out
MSG={};ENUM={}
def load_msg(b,pre):
    f=fields(b);name=[v for n,w,v in f if n==1][0].decode()
    full=pre+'.'+name;fl={}
    for n,w,v in f:
        if n==2:
            ff={};
            for a,_,c in fields(v): ff.setdefault(a,c)
            fl[ff[3]]=(ff[1].decode(),ff.get(5),ff.get(4,1),ff.get(6,b'').decode())
        elif n==3: load_msg(v,full)
        elif n==4: load_enum(v,full)
    MSG[full]=fl
def load_enum(b,pre):
    f=fields(b);name=[v for n,w,v in f if n==1][0].decode();d={}
    for n,w,v in f:
        if n==2:
            ff=dict((a,c) for a,_,c in fields(v));d[ff.get(2,0)]=ff[1].decode()
    ENUM[pre+'.'+name]=d
for _,_,fd in fields(open(sys.argv[1],'rb').read()):
    f=fields(fd);pkg=''
    for n,w,v in f:
        if n==2: pkg=v.decode()
    for n,w,v in f:
        if n==4: load_msg(v,'.'+pkg if pkg else '')
        if n==5: load_enum(v,'.'+pkg if pkg else '')
MAXARR=int(sys.argv[4]) if len(sys.argv)>4 else 12
def sc(t,w,v):
    if t==2: return struct.unpack('<f',v)[0] if w==5 else None
    if t==1: return struct.unpack('<d',v)[0]
    if t in(7,): return struct.unpack('<I',v)[0]
    if t==15: return struct.unpack('<i',v)[0]
    if t in(17,18): return (v>>1)^-(v&1)
    if t in(3,5) and v>=1<<63: return v-(1<<64)
    if t==8: return bool(v)
    return v
def packed(t,v):
    out=[];i=0
    if t==2: return list(struct.unpack('<%df'%(len(v)//4),v))
    if t==1: return list(struct.unpack('<%dd'%(len(v)//8),v))
    if t in(7,15): return list(struct.unpack('<%d%s'%(len(v)//4,'I' if t==7 else 'i'),v))
    while i<len(v):
        x,i=varint(v,i);out.append(sc(t,0,x))
    return out
def fmt(x):
    if isinstance(x,float): return '%.6g'%x
    return str(x)
def dec(b,mt,ind,o):
    fl=MSG.get(mt)
    if fl is None: o.write(ind+'<unbekannt %s %dB>\n'%(mt,len(b)));return
    try: fs=fields(b)
    except Exception as e: o.write(ind+'<parsefehler>\n');return
    if mt=='.google.protobuf.Any':
        d=dict((n,v) for n,w,v in fs);tu=d.get(1,b'').decode();inner='.'+tu.split('/')[-1]
        o.write(ind+'[%s] {\n'%tu.split('/')[-1]);dec(d.get(2,b''),inner,ind+'  ',o);o.write(ind+'}\n');return
    rep={}
    for n,w,v in fs:
        if n not in fl: o.write(ind+'%d: ?\n'%n);continue
        name,t,lab,tn=fl[n]
        if t in(11,10): o.write(ind+name+' {\n');dec(v,tn,ind+'  ',o);o.write(ind+'}\n')
        elif t==9: o.write(ind+'%s: %r\n'%(name,v.decode('utf-8','replace')))
        elif t==12: o.write(ind+'%s: <%d Bytes>\n'%(name,len(v)))
        else:
            vals=packed(t,v) if w==2 else [sc(t,w,v)]
            if t==14: vals=[ENUM.get(tn,{}).get(x,x) for x in vals]
            if lab==3: rep.setdefault(name,[]).extend(vals)
            else: o.write(ind+'%s: %s\n'%(name,fmt(vals[0])))
    for name,vals in rep.items():
        s=' '.join(fmt(x) for x in vals[:MAXARR])
        o.write(ind+'%s[%d]: %s%s\n'%(name,len(vals),s,' …' if len(vals)>MAXARR else ''))
dec(open(sys.argv[3],'rb').read(),sys.argv[2],'',sys.stdout)
