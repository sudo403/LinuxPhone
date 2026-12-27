# Disposable ARM64 QEMU fixture only. No live Wayland logging on a handset.
lab python3 -u - <<'PY'
import json,os,time,subprocess as sp,statistics,re
from pathlib import Path
def run(label,argv,seconds):
    env=dict(os.environ,WAYLAND_DEBUG='client',GSK_DEBUG='renderer')
    if Path('/usr/lib/ni44-app.so').exists():
        env['LD_PRELOAD']='/usr/lib/ni44-app.so'
    with open('/run/user/10000/gallery44','wb') as log:
        start=time.monotonic()
        p=sp.Popen(argv,env=env,stdout=log,stderr=log)
        rss=active=0
        readers=set()
        first=None
        while time.monotonic()-start<seconds and p.poll() is None:
            seen=0
            for f in Path('/proc').glob('[0-9]*/comm'):
                try:
                    if f.read_text().startswith('glycin'):
                        readers.add(f.parent.name)
                        seen+=1
                except OSError: pass
            active=max(active,seen)
            try:
                rss=max(rss,int(Path(f'/proc/{p.pid}/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')//1024)
            except OSError: pass
            if first is None and b'.commit(' in Path(log.name).read_bytes():
                first=round(time.monotonic()-start,2)
            time.sleep(.18)
        if p.poll() is None:
            p.terminate()
            _,rc,r=os.wait4(p.pid,0)
            p.returncode=os.waitstatus_to_exitcode(rc)
            cpu=round(r.ru_utime+r.ru_stime,3)
        else:cpu=None
        lines=Path(log.name).read_text(errors='replace').splitlines()
        commits=[int(h)*3600+int(m)*60+float(t) for h,m,t in re.findall(r'^\[(\d+):(\d+):([\d.]+)\].*?wl_surface#\d+\.commit\(', '\n'.join(lines),re.M)]
        gaps=[round(1000*(b-a),1) for a,b in zip(commits,commits[1:]) if b>a]
        print('INTERVAL44',label,len(gaps),statistics.median(gaps) if gaps else None,max(gaps,default=None))
        print('GALLERY44',label,json.dumps(dict(cpu_s=cpu,wall_s=round(time.monotonic()-start,2),first_commit_s=first,rss_KiB=rss,loaders_seen=len(readers),max_concurrent=active,commits=sum('.commit(' in s for s in lines),thumbs=len(list(Path.home().glob('.cache/thumbnails/*/*.png'))),rc=p.returncode)))
        for msg in [s for s in lines if 'renderer' in s.lower() or 'failed' in s.lower() or 'error:' in s.lower() or 'NI044' in s][:8]: print('G44',msg[:160])
        if not first:print('G44 empty',str(lines[:2])[:140])
cache=Path.home()/'.cache/thumbnails/large'
def lookup():
    import gi
    gi.require_version('GnomeDesktop','4.0')
    from gi.repository import GnomeDesktop as GD
    factory=GD.DesktopThumbnailFactory.new(GD.DesktopThumbnailSize.LARGE)
    sources=[p for p in Path('/usr/share/backgrounds').rglob('*') if p.is_file()]
    print('CACHE44',sum(bool(factory.lookup(p.as_uri(),int(p.stat().st_mtime))) for p in sources))
try: lookup()
except Exception as exc:print('LOOKUP44',str(exc)[:120])
for i in ('cold','warm'):
    print('START44',i)
    run(i,['gnome-control-center','background'],60)
    time.sleep(3)
run('mobile',['phosh-mobile-settings'],45)
if Path('/usr/lib/ni44-app.so').exists():
    run('nautilus',['nautilus','--new-window'],40)
for f in sorted(cache.glob('*.png')):
    print('CACHEFILE44',f.name)
for fmt,file in [('svg','backgrounds/gnome/blobs-l.svg'),('png','backgrounds/nura/nura-0.png'),('jpeg','phosh/backgrounds/byzantium-abstract-1920x1080.jpg'),('jxl','backgrounds/gnome/adwaita-l.jxl')]:
    src=Path('/usr/share')/file
    dest='/run/user/10000/'+fmt+'.png'
    t=time.monotonic()
    p=sp.Popen(['glycin-thumbnailer','--input',src.as_uri(),'--output',dest,'--size','256'],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    _,rc,r=os.wait4(p.pid,0)
    p.returncode=os.waitstatus_to_exitcode(rc)
    print('GLYCIN44',fmt,p.returncode,round(time.monotonic()-t,3),round(r.ru_utime+r.ru_stime,3),r.ru_maxrss)
    if p.returncode==0:
        import gi
        gi.require_version('GdkPixbuf','2.0')
        from gi.repository import GdkPixbuf
        t=time.monotonic()
        pix=GdkPixbuf.Pixbuf.new_from_file(dest)
        print('PREVIEW44',fmt,pix.get_width(),pix.get_height(),round(time.monotonic()-t,3))
PY
journalctl -b -o cat --no-pager | grep -E '^NI044 app' |head -16 || :
# NETWORK44
curl -4fsS --connect-timeout 4 --noproxy '*' --max-time 7 https://nura.test:8443/ >/dev/null && exit 1 || rc=$?
test "$rc" = 60
echo TLS_BAD_CA_60
echo FULLPERSIST_ORDERLY_POWEROFF
systemctl --no-block poweroff
