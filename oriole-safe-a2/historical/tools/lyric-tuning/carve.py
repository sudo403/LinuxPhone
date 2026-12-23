import sys,re
b=open(sys.argv[1],'rb').read();out=sys.argv[2]
def varint(b,i):
    r=0;s=0
    while True:
        c=b[i];i+=1;r|=(c&0x7f)<<s;s+=7
        if not c&0x80: return r,i
for m in re.finditer(rb'\x1a([\x10-\x7f])(ghawb_tuning_[a-z0-9_]+?_color_control)\x2a',b):
    if m.group(1)[0]!=len(m.group(2)): continue
    name=m.group(2).decode();pos=m.start()
    # Kandidat-Starts rückwärts suchen
    found=None
    for s in range(pos-1,max(0,pos-2_000_000),-1):
        if b[s]!=0x0a: continue
        try:
            i=s;ok=True;seen=set()
            while i<pos:
                t,i=varint(b,i);fn,wt=t>>3,t&7
                if wt!=2 or fn not in(1,2,4) or fn in seen: ok=False;break
                seen.add(fn);l,i=varint(b,i);i+=l
            if ok and i==pos and seen>={1,2}:
                found=s;break
        except IndexError: pass
    if found is None: print('nicht gefunden',name);continue
    i=pos
    t,i=varint(b,i);l,i=varint(b,i);i+=l
    if b[i]==0x2a:
        i+=1;l,i=varint(b,i);i+=l
    open(f'{out}/{name}.pb','wb').write(b[found:i]);print(name,hex(found),i-found)
