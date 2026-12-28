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
            (root/'session').write_text('3 7\n')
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
