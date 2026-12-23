from pathlib import Path
p=Path('components/oriole-android-parts/oriole_android_parts/cli.py')
s=p.read_text().replace('--prebuilt DIR --out OUTDIR [--key KEY.rsa]','--out OUTDIR --key KEY.rsa').replace('Without --key, a key found in OUTDIR is reused, otherwise a new one is created there.','Keep the signing key outside the repository.').replace('import tarfile','import stat').replace('import tempfile','from contextlib import closing')
s=s[:s.index('def find_key')]+'''def find_key(given):
    path=os.path.abspath(given)
    st=os.lstat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode & 0o077:
        raise BuildError('private signing key required')
    return apk.Key(path)


def cmd_build(a):
    allowed={'firmware-google-oriole-'+s for s in ('wlan','bt','video')}
    wanted=a.package or sorted(allowed)
    if not set(wanted)<=allowed or len(set(wanted))!=len(wanted):
        raise BuildError('isolated or duplicate package')
    pkgs=packages()
    for name in wanted:
        for e in pkgs[name]['entries']:
            if 'generate' in e or 'prebuilt' in e or 'phone' in e:
                raise BuildError('executable input forbidden')
    key=find_key(a.key)
    ident=load('factory.json')
    out=os.path.abspath(a.out)
    arch=os.path.join(out,'aarch64')
    builddate=calendar.timegm(time.strptime(ident['date'],'%Y-%m-%d'))
    with closing(Factory(a.factory,ident)) as factory:
        os.mkdir(out,0o700)
        os.mkdir(arch,0o700)
        with open(os.path.join(out,key.name),'xb') as f:
            f.write(key.public_pem())
        builder=Builder(factory,None)
'''+s[s.index('        for name in wanted:'):]
s=s[:s.index("    print('done in")] + s[s.index("    print('Do not share"):]
s=s[:s.index("    b.add_argument('--prebuilt'")]+s[s.index("    b.add_argument('--out'"):]
s=s.replace("b.add_argument('--key', help='private RSA key (*.rsa) to sign with; default: reuse or create one in --out')","b.add_argument('--key', required=True, help='external private .rsa key, mode 0600')")
p.write_text(s)
p=p.with_name('apk.py')
s=p.read_text().replace('import base64','from pathlib import Path\nimport base64').replace("index_record(open(p, 'rb').read())","index_record(Path(p).read_bytes())").replace("with open(path, 'wb') as f:","with open(path, 'xb') as f:")
p.write_text(s)
