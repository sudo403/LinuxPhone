# SPDX-License-Identifier: GPL-3.0-or-later
"""oriole-android-parts: build the private Android packages of the Pixel 6 port from Google's factory image.

  oriole-android-parts build --factory FACTORY.zip --out OUTDIR --key KEY.rsa

OUTDIR becomes a local apk repository: OUTDIR/aarch64/*.apk, OUTDIR/aarch64/APKINDEX.tar.gz and the public key
OUTDIR/<key name>.rsa.pub. Keep the signing key outside the repository.
"""
import argparse
import calendar
import glob
import hashlib
import io
import json
import os
import subprocess
import sys
import stat
from contextlib import closing
import time


from . import apk
from .build import BuildError, Builder, sha256
from .factory import Factory, FactoryError

VERSION = '1.3.0'
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(HERE, 'manifest')


def load(name):
    with open(os.path.join(MANIFEST, name)) as f:
        return json.load(f)


def packages():
    out = {}
    for p in sorted(glob.glob(os.path.join(MANIFEST, 'packages', '*.json'))):
        with open(p) as f:
            m = json.load(f)
        out[m['name']] = m
    return out


class Prebuilt:
    """Read local, source-rebuilt helpers. No downloads or warning-only checks."""
    def __init__(self, where, manifest, workdir, log=print):
        if '://' in where or not os.path.isdir(where):
            raise BuildError('only a local helper directory is accepted')
        self.expected = manifest['files']
        self.dir = os.path.realpath(where)
        self.verified = {}
        for name in self.expected:
            path = os.path.realpath(os.path.join(self.dir, name))
            if not path.startswith(self.dir + os.sep) or not os.path.isfile(path):
                raise BuildError('invalid helper path')
            with open(path, 'rb') as f:
                data = f.read(16 << 20)
            self.check(name, data)
            self.verified[name] = data

    def check(self, name, data):
        if sha256(data) != self.expected[name]['sha256']:
            raise BuildError('helper mismatch: ' + name)

    def get(self, name):
        return self.verified[name]


def find_key(given):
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
        for name in wanted:
            m = pkgs[name]
            print('== %s-%s-r%d' % (name, m['pkgver'], m['pkgrel']))
            entries = builder.package(m)
            data = apk.build_package(m, entries, key, builddate, 'oriole-android-parts ' + VERSION)
            path = os.path.join(arch, '%s-%s-r%d.apk' % (name, m['pkgver'], m['pkgrel']))
            with open(path, 'xb') as f:
                f.write(data)
            print('   %d entries, %.1f MB -> %s' % (len(entries), len(data) / 1e6, os.path.relpath(path, out)))
    names = apk.write_index(os.path.join(arch, 'APKINDEX.tar.gz'), sorted(glob.glob(os.path.join(arch, '*.apk'))),
                            'oriole-android-parts (local, private)', key, builddate)
    print('index: %d packages, signed with %s' % (len(names), key.name))
    print('Do not share these packages: they contain Google\'s files.')


def main(argv=None):
    p = argparse.ArgumentParser(prog='oriole-android-parts', description=__doc__.split('\n\n')[0])
    p.add_argument('--version', action='version', version=VERSION)
    sub = p.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build', help='build the packages into a local apk repository')
    b.add_argument('--factory', required=True, help='Google factory image zip of oriole CP3A.261005.002.A2 '
                   '(or the image-oriole-*.zip inside it)')
    b.add_argument('--out', required=True, help='output directory (becomes a local apk repository)')
    b.add_argument('--key', required=True, help='external private .rsa key, mode 0600')
    b.add_argument('--package', action='append', help='build only this package (repeatable)')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'build':
            cmd_build(a)
    except ImportError as e:
        print('error: %s (numpy is needed for the HDRnet weights)' % e, file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as e:
        print('error: %s failed: %s' % (e.cmd[0], (e.stderr or b'').decode(errors='replace').strip()),
              file=sys.stderr)
        return 1
    except (BuildError, FactoryError, OSError, ValueError) as e:
        print('error: %s' % e, file=sys.stderr)
        return 1
    return 0
