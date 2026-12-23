# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks that need no factory image: python3 -m unittest discover tests"""
import glob
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from oriole_android_parts import apk  # noqa: E402
from oriole_android_parts.tuning import gn1  # noqa: E402

KINDS = {'copy', 'slice', 'tree', 'edit', 'props', 'text', 'file', 'phone', 'prebuilt', 'generate', 'link', 'dir',
         'links'}


def manifests():
    for p in sorted(glob.glob(os.path.join(HERE, 'manifest', 'packages', '*.json'))):
        with open(p) as f:
            yield json.load(f)


class Manifest(unittest.TestCase):
    def test_entries(self):
        with open(os.path.join(HERE, 'manifest', 'prebuilt.json')) as f:
            prebuilt = json.load(f)['files']
        with open(os.path.join(HERE, 'manifest', 'factory.json')) as f:
            sources = json.load(f)['sources']
        names = set()
        for m in manifests():
            names.add(m['name'])
            paths = set()
            for e in m['entries']:
                kinds = KINDS & set(e)
                self.assertEqual(len(kinds), 1, e)
                kind = kinds.pop()
                self.assertFalse(e['path'].startswith('/') or e['path'].endswith('/'), e)
                self.assertNotIn(e['path'], paths)
                paths.add(e['path'])
                ref = e.get(kind) if kind in ('copy', 'slice', 'tree', 'edit', 'props') else None
                if ref:
                    self.assertIn(ref.split(':')[0], sources, e)
                if kind == 'prebuilt':
                    self.assertIn(e['prebuilt'], prebuilt, e)
                if kind in ('file', 'links', 'phone'):
                    base = ('oriole_android_parts', 'phone') if kind == 'phone' else ('data',)
                    with open(os.path.join(HERE, *base, e[kind]), 'rb') as f:
                        data = f.read()
                    if 'sha256' in e:
                        self.assertEqual(hashlib.sha256(data).hexdigest(), e['sha256'], e)
                if kind == 'text':
                    self.assertEqual(hashlib.sha256(e['text'].encode()).hexdigest(), e['sha256'], e)
                if kind not in ('link', 'dir', 'links', 'prebuilt'):
                    self.assertIn('mode', e)
                    self.assertTrue(kind == 'tree' or len(e.get('sha256', '')) == 64, e)
        self.assertEqual(len(names), 11)
        self.assertIn('fvsam', prebuilt)


class Packaging(unittest.TestCase):
    def test_package_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            key = apk.Key.create(d, 'test-00000000')
            meta = {'name': 'demo', 'pkgver': '1', 'pkgrel': 2, 'pkgdesc': 'demo', 'url': 'https://example.org',
                    'arch': 'aarch64', 'license': 'proprietary', 'depends': ['other'], 'provides': ['x=1-r0'],
                    'replaces': ['y']}
            entries = {'usr': ('dir', 0o755), 'usr/a': ('file', 0o644, b'hello\n'), 'usr/b': ('link', 'a')}
            data = apk.build_package(meta, entries, key, 1700000000, 'test')
            info, _ = apk.read_pkginfo(data)
            self.assertEqual(info['pkgver'], ['1-r2'])
            self.assertEqual(info['depend'], ['other'])
            streams = apk.gzip_streams(data)
            self.assertEqual(len(streams), 3)
            t = tarfile.open(fileobj=io.BytesIO(apk.gzip.decompress(streams[2])))
            a = t.getmember('usr/a')
            self.assertEqual(a.pax_headers['APK-TOOLS.checksum.SHA1'], hashlib.sha1(b'hello\n').hexdigest())
            self.assertEqual(t.getmember('usr/b').linkname, 'a')
            name, rec = apk.index_record(data)
            self.assertEqual(name, 'demo')
            self.assertIn('D:other', rec)


class Gn1(unittest.TestCase):
    def test_calibrate(self):
        af = dict.fromkeys(['range', 'macro_logical', 'infinity_logical', 'hyperfocal_logical', 'flat_curve_ratio',
                            'macro_distance', 'search_min', 'search_max', 'start', 'centre', 'coarse_from',
                            'coarse_step', 'fine_step'], 1)
        text = '\n'.join(gn1.blocks(af)) + '\n'
        out = gn1.calibrate(text, 400, 3400, [100.0] * 48, [-1.5] * 48)
        self.assertIn('      infinity: 400\n      macro: 3400\n', out)
        self.assertIn('        dccOffset: [ -1.5,', out)
        self.assertNotIn('@CALIBRATION', out)
        with self.assertRaises(ValueError):
            gn1.calibrate(out, 400, 3400, [100.0] * 48, [-1.5] * 48)


if __name__ == '__main__':
    unittest.main()
