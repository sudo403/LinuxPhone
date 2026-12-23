#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Acceptance test: compare the generated packages with reference packages (not needed by normal users).

  tests/compare-with-reference.py --out OUTDIR --reference DIR [--reference DIR ...] [--apk apk.static]

For every package in OUTDIR/aarch64 the reference package with the same name and version (searched in the
--reference directories) must exist. Compared are the data trees (paths, types, symlink targets, modes, sha256 of
the contents) and the package metadata (name, version, arch, depends, provides, replaces, license, install
scripts). Every difference must be listed in tests/expected-differences.json, and every listed difference must
occur. With --apk (a static apk-tools 2), each package and the index are verified against the public key in OUTDIR,
`apk index` must list all packages, and its records must agree with OUTDIR/aarch64/APKINDEX.tar.gz.
"""
import argparse
import glob
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
META = ('pkgname', 'pkgver', 'arch', 'depend', 'provides', 'replaces', 'license', 'install_if')


def streams(data):
    out, pos = [], 0
    while pos < len(data):
        d = zlib.decompressobj(wbits=31)
        d.decompress(data[pos:])
        end = len(data) - len(d.unused_data)
        out.append(data[pos:end])
        pos = end
    return out


def read_apk(path):
    s = streams(open(path, 'rb').read())
    control = tarfile.open(fileobj=io.BytesIO(gzip.decompress(s[-2])))
    info, scripts = {}, {}
    for m in control.getmembers():
        data = control.extractfile(m).read()
        if m.name == '.PKGINFO':
            for line in data.decode().splitlines():
                if ' = ' in line and not line.startswith('#'):
                    k, v = line.split(' = ', 1)
                    info.setdefault(k, []).append(v)
        else:
            scripts[m.name] = hashlib.sha256(data).hexdigest()
    tree = {}
    t = tarfile.open(fileobj=io.BytesIO(gzip.decompress(s[-1])))
    for m in t.getmembers():
        if m.isdir():
            tree[m.name] = ('dir', oct(m.mode))
        elif m.issym():
            tree[m.name] = ('link', m.linkname)
        elif m.isfile():
            tree[m.name] = ('file', oct(m.mode), hashlib.sha256(t.extractfile(m).read()).hexdigest())
        else:
            tree[m.name] = ('other', m.type)
    return info, scripts, tree


def compare(name, gen, ref):
    diffs = []
    gi, gs, gt = gen
    ri, rs, rt = ref
    for k in META:
        if sorted(gi.get(k, [])) != sorted(ri.get(k, [])):
            diffs.append({'package': name, 'path': '.PKGINFO:' + k, 'kind': 'metadata',
                          'got': gi.get(k, []), 'reference': ri.get(k, [])})
    if gs != rs:
        diffs.append({'package': name, 'path': '.install scripts', 'kind': 'metadata'})
    for p in sorted(set(gt) | set(rt)):
        if p not in rt:
            diffs.append({'package': name, 'path': p, 'kind': 'added'})
        elif p not in gt:
            diffs.append({'package': name, 'path': p, 'kind': 'missing'})
        elif gt[p] != rt[p]:
            kind = 'content' if gt[p][:2] == rt[p][:2] and gt[p][0] == 'file' else 'type/mode/target'
            diffs.append({'package': name, 'path': p, 'kind': kind, 'got': list(gt[p]), 'reference': list(rt[p])})
    return diffs


def apk_checks(apk, out, names):
    problems = []
    keys = tempfile.mkdtemp(prefix='apk-keys-')
    try:
        for k in glob.glob(os.path.join(out, '*.rsa.pub')):
            shutil.copy(k, keys)
        arch = os.path.join(out, 'aarch64')
        files = sorted(glob.glob(os.path.join(arch, '*.apk')))
        for f in files + [os.path.join(arch, 'APKINDEX.tar.gz')]:
            r = subprocess.run([apk, 'verify', '--keys-dir', keys, f], capture_output=True, text=True)
            ok = r.returncode == 0
            print('apk verify %-55s %s' % (os.path.basename(f), 'OK' if ok else 'FAILED'))
            if not ok:
                problems.append('apk verify failed: %s %s' % (f, r.stdout + r.stderr))
        idx = os.path.join(keys, 'APKINDEX.tar.gz')
        r = subprocess.run([apk, 'index', '--keys-dir', keys, '-d', 'check', '-o', idx] + files,
                           capture_output=True, text=True)
        if r.returncode:
            problems.append('apk index failed: ' + r.stdout + r.stderr)
            return problems
        theirs = tarfile.open(idx).extractfile('APKINDEX').read().decode()
        ours = tarfile.open(fileobj=io.BytesIO(gzip.decompress(streams(
            open(os.path.join(arch, 'APKINDEX.tar.gz'), 'rb').read())[-1]))).extractfile('APKINDEX').read().decode()
        listed = sorted(line[2:] for line in theirs.splitlines() if line.startswith('P:'))
        print('apk index lists %d packages: %s' % (len(listed), ' '.join(listed)))
        if listed != sorted(names):
            problems.append('apk index lists %s, expected %s' % (listed, sorted(names)))

        def records(text):
            return sorted(sorted(line for line in rec.splitlines() if not line.startswith('c:'))
                          for rec in text.strip().split('\n\n'))
        if records(theirs) != records(ours):
            problems.append('APKINDEX of the tool differs from `apk index`:\n' + ours + '\n---\n' + theirs)
        else:
            print('APKINDEX.tar.gz agrees with `apk index`')
    finally:
        shutil.rmtree(keys)
    return problems


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    a.add_argument('--out', required=True)
    a.add_argument('--reference', action='append', required=True)
    a.add_argument('--apk', help='static apk-tools 2 binary for verify/index checks')
    a.add_argument('--expect', default=os.path.join(HERE, 'expected-differences.json'))
    o = a.parse_args()
    expected = json.load(open(o.expect))['differences']
    refs = {}
    for d in o.reference:
        for p in glob.glob(os.path.join(d, '*.apk')):
            refs[os.path.basename(p)] = p
    found, problems, names = [], [], []
    for p in sorted(glob.glob(os.path.join(o.out, 'aarch64', '*.apk'))):
        base = os.path.basename(p)
        gen = read_apk(p)
        name = gen[0]['pkgname'][0]
        names.append(name)
        if base not in refs:
            problems.append('no reference package ' + base)
            continue
        diffs = compare(name, gen, read_apk(refs[base]))
        n_files = sum(1 for v in gen[2].values() if v[0] != 'dir')
        print('%-48s %5d entries, %d difference(s)' % (base, n_files, len(diffs)))
        found += diffs
    keyset = {(e['package'], e['path'], e['kind']) for e in expected}
    for d in found:
        if (d['package'], d['path'], d['kind']) not in keyset:
            problems.append('unexpected difference: ' + json.dumps(d))
    seen = {(d['package'], d['path'], d['kind']) for d in found}
    for e in expected:
        if (e['package'], e['path'], e['kind']) not in seen:
            problems.append('expected difference did not occur: ' + json.dumps(e))
    print('\n%d differences, all listed in %s:' % (len(found), os.path.relpath(o.expect)) if not [
        p for p in problems if p.startswith('unexpected')] else '\ndifferences:')
    for d in found:
        print('  %-28s %-9s %s' % (d['package'], d['kind'], d['path']))
    if o.apk:
        problems += apk_checks(o.apk, o.out, names)
    if problems:
        print('\nFAILED:\n' + '\n'.join(problems))
        return 1
    print('\nPASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
