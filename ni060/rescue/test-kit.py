"""Exercise host code using only synthetic USB replies and a virtual disk."""
import importlib.util
from pathlib import Path
import sys
import json
import tempfile
from unittest import TestCase, main
from unittest.mock import patch

sys.path.insert(0,sys.argv.pop(1))
import owner
import stock

# Retain all transport, tampering and cancellation checks from NI-05.2.
base = Path(__file__).resolve().parents[2]/'ni050/rescue/test_owner.py'
spec = importlib.util.spec_from_file_location('legacy',base)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
Checks=legacy.Checks


class Host(TestCase):
    def test_menu(self):
        result=dict(menu=[],samples=[],exit='not received')
        for state in (b'0 0 0 0',b'0 0 0 1',b'3 3 0 1',b'3 3 5 1'):
            owner.receive60(b'NURA60 RESCUE 70 260 45000 3900000 '+state,result)
        for state in (b'99 1 9 1',b'14 0 1 0',b'0 0 0 2'):
            owner.receive60(b'NURA60 RESCUE 70 260 45000 3900000 '+state,result)
        self.assertEqual(len(result['samples']),4)
        self.assertEqual([m['page'] for m in result['menu']],['health','health','bootloader'])
        self.assertEqual(result['exit'],'bootloader')

    def setUp(self):
        self.vars=dict(owner.EXPECTED,**{'battery-soc-ok':'yes','slot-successful:b':'no','slot-unbootable:b':'yes'})
        self.enterContext(patch.object(owner,'connected_pixel',return_value=('port','fixture')))
        self.enterContext(patch.object(owner,'same_port'))
        self.enterContext(patch.object(owner,'select',return_value='fixture'))
        self.enterContext(patch.object(owner,'getvar',side_effect=lambda s,k:self.vars[k]))
        self.enterContext(patch.object(owner,'client',side_effect=AssertionError('No real USB')))
        self.dir=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(Path,'home',return_value=Path(self.dir)))

    def test_gate(self):
        self.assertEqual(stock.probe()[1]['current'],'a')
        for k in self.vars:
            with patch.dict(self.vars,{k:'?'}) ,self.assertRaises(ValueError):
                stock.probe()

    def test_interruptions(self):
        disk=Path(self.dir)/'mock-disk'
        for stop in range(5):
            disk.write_bytes(bytes(4096))
            steps=iter(range(6))
            def user(question):
                seq=next(steps)
                if seq==stop:
                    raise EOFError
                if seq==0:
                    return 'RESTORE ORIOLE A2 ERASE'
                if seq==4:
                    return ''
                with disk.open('r+b') as f:
                    f.seek((seq-1)*512)
                    f.write(bytes([seq])*512)
                return 'OK'
            before=set(Path(self.dir).glob('nura-stock-*/events.jsonl'))
            with patch('builtins.input',side_effect=user),self.assertRaises(EOFError):
                stock.checklist(*stock.probe())
            journal,=set(Path(self.dir).glob('nura-stock-*/events.jsonl')) - before
            data=journal.read_text()
            self.assertNotIn('fixture',data)
            self.assertNotIn('android-verified',data)
            self.assertEqual(data.count('-owner-reported'),max(0,stop-1))
            self.assertEqual(disk.read_bytes()[1536:],bytes(4096-1536))

    def test_complete(self):
        with patch('builtins.input',side_effect=['RESTORE ORIOLE A2 ERASE','OK','OK','OK','']), \
             patch.object(stock,'verify',return_value='a'):
            stock.checklist(*stock.probe())
        data=next(Path(self.dir).glob('nura-stock-*/events.jsonl')).read_text()
        self.assertEqual(json.loads(data.splitlines()[-1])['stage'],'android-verified')


if __name__=='__main__':
    main()
