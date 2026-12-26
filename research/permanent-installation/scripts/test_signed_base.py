"""Local file protocol only. Synthetic bases, volatile keys, no boot or storage APIs."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def atomic(path, data, cut=False):
    tmp = path.with_suffix('.new')
    with tmp.open('wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if cut:
        raise InterruptedError()
    os.replace(tmp, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def manifest(data, generation, schema=1):
    return json.dumps(dict(generation=generation, boot='virt-arm64', schema=schema,
                           size=len(data), sha256=hashlib.sha256(data).hexdigest()),
                      sort_keys=True).encode()


class Store:
    def __init__(self, root, public):
        self.root = root
        self.public = public
        self.index = root/'index'

    def update(self, state, cut=False):
        atomic(self.index, json.dumps(state).encode(), cut)

    def state(self):
        return json.loads(self.index.read_bytes())

    def verify(self, desc, signature, data):
        self.public.verify(signature, desc)
        generation = json.loads(desc)['generation']
        if type(generation) is not int or generation<1 or desc != manifest(data, generation):
            raise ValueError('image/schema')
        return generation

    def base(self, version):
        path = self.root/str(version)
        data = path.read_bytes()
        actual = self.verify(path.with_suffix('.json').read_bytes(),
                             path.with_suffix('.sig').read_bytes(), data)
        if actual != version:
            raise ValueError('wrong generation')
        return data

    def stage(self, data, desc, signature, free, cut=''):
        version = self.verify(desc, signature, data)
        state = self.state()
        if state.get('good'):
            self.base(state['good'])
        if version<=state['good'] or state.get('pending') or state.get('trying'):
            raise ValueError('version or pending')
        if free < len(data)+65536:
            raise OSError('reserve')
        path = self.root/str(version)
        atomic(path, data, cut=='data')
        atomic(path.with_suffix('.json'), desc)
        atomic(path.with_suffix('.sig'), signature)
        self.base(version)
        self.update(dict(state,pending=version), cut=='index')

    def select(self):
        state = self.state()
        good = state['good']
        if good:
            self.base(good)
        candidate = state.get('pending')
        if candidate:
            try:
                self.base(candidate)
            except (InvalidSignature, ValueError, OSError):
                candidate = None
        # Consume the one attempt durably before transferring control.
        self.update(dict(good=good,trying=candidate))
        if not (candidate or good):
            raise ValueError('recovery needed')
        return candidate or good

    def healthy(self, running, cut=False):
        if running != self.state().get('trying') or not running:
            raise ValueError('stale confirmation')
        self.base(running)
        self.update(dict(good=running),cut)


class SignedBase(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.key=Ed25519PrivateKey.generate()
        self.store=Store(self.root,self.key.public_key())
        self.store.update(dict(good=0))
        self.install(1)
        self.store.healthy(self.store.select())
        atomic(self.root/'profile',b'fixture')

    def install(self,n,cut=''):
        data=bytes([n])*4096
        m=manifest(data,n)
        self.store.stage(data,m,self.key.sign(m),100000,cut)

    def test_power_cuts(self):
        for cut in ['data','index']:
            with self.assertRaises(InterruptedError):
                self.install(2,cut)
            self.assertEqual(self.store.select(),1)
        self.install(2)
        self.assertEqual(self.store.select(),2)
        with self.assertRaises(InterruptedError):
            self.store.healthy(2,True)
        restart=Store(self.root,self.key.public_key())
        self.assertEqual(restart.select(),1)
        with self.assertRaises(ValueError):
            restart.healthy(2)
        self.assertEqual((self.root/'profile').read_bytes(),b'fixture')

    def test_commit(self):
        self.install(2)
        self.store.healthy(self.store.select())
        self.assertEqual(self.store.select(),2)
        with self.assertRaises(ValueError):
            self.install(1)

    def test_refusals(self):
        m=manifest(b'x',2)
        bad=manifest(b'x',2,2)
        for body,desc,sig,space in [(b'x',m,bytes(64),100000),(b'x',bad,self.key.sign(bad),100000),
                                    (b'',m,self.key.sign(m),100000),(b'x',m,self.key.sign(m),1)]:
            with self.assertRaises((InvalidSignature,ValueError,OSError)):
                self.store.stage(body,desc,sig,space)
        self.install(2)
        atomic(self.root/'2',b'broken')
        self.assertEqual(self.store.select(),1)
        atomic(self.root/'1',b'broken')
        with self.assertRaises(ValueError):
            self.store.select()


if __name__=='__main__':
    unittest.main()
