"""Fake client and immutable fixtures only, no host USB access."""
import hashlib
import tempfile
from pathlib import Path
from unittest import TestCase,main
from unittest.mock import patch

import owner


class Checks(TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.pins={}
        self.actions=[]
        for _,name in owner.STEPS:
            (self.root/name).write_bytes(name.encode())
            self.pins[name]=(hashlib.sha256(name.encode()).hexdigest(),len(name))
        self.vars=dict(owner.EXPECTED,serialno='fixture')
        self.vars['max-download-size']='0xf900000'
        mock=patch.object(owner,'client',side_effect=self.client)
        mock.start()
        self.addCleanup(mock.stop)

    def client(self,args,seconds=6):
        if args[1:]==['devices']:
            return 'fixture\tfastboot'
        self.assertEqual(args[1:3],['-s','fixture'])
        op,name=args[3:]
        if op=='getvar':
            return name+': '+self.vars[name]+'\nFinished. Total time: 0.01s'
        self.actions.append((op,Path(name).name))
        return 'Sending OKAY'+ ('\nBooting OKAY' if op=='boot' else '')

    def test_one(self):
        owner.send(self.root,'fixture',self.pins,[])
        self.assertEqual(tuple(self.actions),owner.STEPS)

    def test_gate(self):
        for k in self.vars:
            with self.subTest(k=k),patch.dict(self.vars,{k:'0'}),self.assertRaises(ValueError):
                owner.send(self.root,'fixture',self.pins,[])
        self.assertFalse(self.actions)

    def test_tamper(self):
        (self.root/'boot.img').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            owner.send(self.root,'fixture',self.pins,[])
        self.assertEqual(tuple(self.actions),owner.STEPS[:2])

    def test_multiple(self):
        with patch.object(owner,'client',return_value='fixture fastboot\nx fastboot'),self.assertRaises(ValueError):
            owner.select()


if __name__=='__main__':
    main()
