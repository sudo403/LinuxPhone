"""No system services or credentials required."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import developer as dev


class Access(unittest.TestCase):
    def test_gate(self):
        session = 'Name=nura\nActive=yes\nLockedHint=no\nRemote=no\nSeat=seat0'
        link = dict(ifindex=7, address='02:77:03:00:00:02',flags=['LOWER_UP'],
                    addr_info=[dict(local='10.77.0.2',prefixlen=29,family='inet')])
        with patch.object(dev,'output',side_effect=[session,json.dumps([link])]):
            self.assertTrue(dev.permitted('3',7))
        for key in ['Active=yes','LockedHint=no','Remote=no','Seat=seat0','Name=nura']:
            with patch.object(dev,'output',return_value=session.replace(key,key+'x')):
                self.assertFalse(dev.permitted('3',7))
        for altered in (dict(ifindex=9),dict(flags=[]),dict(address=''),dict(addr_info=[])):
            with patch.object(dev,'output',side_effect=[session,json.dumps([link|altered])]):
                self.assertFalse(dev.permitted('3',7))
        self.assertFalse(dev.permitted('../',7))

    def test_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'session').write_text('3 7 1\n')
            (root/'trusted').touch()
            worker = Mock()
            worker.poll.return_value = None
            with patch.multiple(dev, STORE=root, RUNTIME=root, CONSENT=root/'session',
                                output=Mock(return_value=''), key_info=Mock(return_value=('test','fp')),
                                permitted=Mock(side_effect=[True,False]),write=Mock()), \
                 patch.object(dev.sp,'Popen') as start, patch.object(dev.sp,'run'):
                start.return_value.__enter__.return_value = worker
                dev.serve()
                worker.terminate.assert_called_once()

    def test_invalid_public_key(self):
        for key in ('', 'ssh-rsa data', 'command=foo ssh-ed25519 data', 'ssh-ed25519 invalid'):
            with self.assertRaises(ValueError):
                dev.key_info(key)

    def test_journal(self):
        rows = [dict(PRIORITY='3',MESSAGE='unused'),dict(PRIORITY='4',_BOOT_ID='unused')]
        block = '\n'.join(map(json.dumps,rows))
        with patch.object(dev,'output',return_value=block):
            self.assertEqual(dev.journal_summary(),dict(errors=1,warnings=1))
        with patch.object(dev,'output',return_value='malformed'):
            self.assertIsNone(dev.journal_summary())

    def test_slots_and_restart(self):
        self.assertEqual(len(set(dev.trusted(x) for x in '1234')),4)
        for slot in ('5','0','../','1;other'):
            with self.assertRaises(ValueError):
                dev.trusted(slot)
        with patch.multiple(dev, permitted=Mock(return_value=True),interface_index=Mock(return_value=7),
                            CONSENT=Mock(exists=Mock(return_value=False))),patch.object(dev.sp,'run') as action:
            with self.assertRaises(PermissionError):
                dev.restart_local('3','sshd.service')
            action.assert_not_called()
            dev.restart_local('3','systemd-resolved.service')
            action.assert_called_once_with(['/usr/bin/systemctl','try-restart','systemd-resolved.service'],
                                           check=True,timeout=25)
