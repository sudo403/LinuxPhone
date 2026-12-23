import re,sys
src=open('quellen/acpm-fw/acpm-dekomp.c').read()
funcs={}
for f in re.split(r'(?=// ===== )',src):
    m=re.match(r'// ===== (\S+) @ (\S+)',f)
    if m: funcs[int(m.group(2),16)]=f
lim=int(sys.argv[1])
for a in sys.argv[2:]:
    a=int(a,16)
    f=funcs.get(a)
    if not f:
        k=max([x for x in funcs if x<=a],default=None)
        print(f'// keine Funktion bei {a:x}; enthaltende evtl. {k:x}'); f=funcs.get(k,'')
    print(f[:lim]); print()
