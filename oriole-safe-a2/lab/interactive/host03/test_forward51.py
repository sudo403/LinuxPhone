"""No root, hardware or host network access."""
import io
from pathlib import Path
import unittest
from unittest.mock import patch, Mock

from . import forward51 as fw, session


class Lease(unittest.TestCase):
    def test_routing(self):
        rules = [dict(priority=p, table=t) for p, t in
                 [(0, 'local'), (32766, 'main'), (32767, 'default')]]
        default = [dict(dst='default', dev='wifi')]
        self.assertEqual(fw.uplink(default, rules), 'wifi')
        self.assertIsNone(fw.uplink(default, rules+[dict(priority=8, table=9)]))
        for rows in ([], default*2, default+[dict(dst='0.0.0.0/1')],
                     [dict(dst='default', dev='a;b')], [dict(dst='default', nexthops=[])]):
            self.assertIsNone(fw.uplink(rows, rules))

    def test_gates(self):
        for port, usb in [('x', 'ncm0'), ('1-2', '../wan'), ('1-2', '-A')]:
            self.assertIsNone(fw.eligible(port, usb, 2))

    def test_partial_pair_rollback(self):
        history = []
        def output(*args):
            history.append(args)
            if '-A' in args and '--dports' in args:
                raise OSError()
            return ''
        with patch.object(fw, 'output', side_effect=output), patch.object(fw.os, 'read',
                side_effect=[b'usb0 12\n', b'']), patch.object(fw.signal, 'signal'), \
                patch.object(fw.select, 'select', return_value=([1],[],[])), \
                patch('sys.stdout', new_callable=io.StringIO) as log:
            fw.supervise('1-2', 1, lambda *args:'wan')
            self.assertEqual(log.getvalue(), 'unavailable\n')
        self.assertEqual([a[3] for a in history], ['-A','-A','-D','-D','-S'])
        self.assertEqual(history[0][4:], history[3][4:])
        self.assertEqual(history[1][4:], history[2][4:])

    def test_runner(self):
        obj = session.Session(Path('/unused'), '1-2', 'gpu', None)
        obj.record, obj.net39 = Mock(), {}
        with patch.object(session.sp, 'Popen') as start, \
             patch.object(session.select, 'select', return_value=([1], [], [])):
            obj.web_lease(('usb0', 2))
            start.assert_not_called()
            obj.owns = obj.direct = obj.public = True
            proc = start.return_value
            proc.stdout.readline.side_effect = [b'web\n', b'closed\n', b'unchanged\n']
            obj.web_lease(('usb0', 2))
            self.assertEqual(obj.net39['forward_lease'], 'web')
            obj.web_lease()
            self.assertEqual(obj.net39['forward_release'], 'closed')
            obj.web_lease(('usb1', 4))
            self.assertEqual(obj.net39['forward_lease'], 'unchanged')
            start.assert_called_once()
            self.assertIn('--bounding-set=-all,+net_admin', start.call_args.args[0])
            self.assertEqual([args.args[0] for args in proc.stdin.write.call_args_list],
                             [b'usb0 2\n',b'-\n',b'usb1 4\n'])

    def test_no_authorization(self):
        obj = session.Session(Path('/unused'), '1-2', 'gpu', None)
        obj.record, obj.net39 = Mock(), {}
        obj.owns = obj.direct = obj.public = True
        with patch.object(session.sp, 'Popen', side_effect=PermissionError):
            obj.web_lease(('usb0', 2))
        self.assertEqual(obj.net39['forward_lease'], 'unavailable')
