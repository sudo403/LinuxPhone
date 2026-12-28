"""Synthetic credential and failure checks. No bus, interface or host profile."""
import json
from pathlib import Path
import secrets
import io
import tempfile
from contextlib import redirect_stdout
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import guest52 as g
import wlan52 as h


def require(value):
    if not value:
        raise AssertionError('fixture mismatch')


class Test(unittest.TestCase):
    def setUp(self):
        self.profile = h.Selection(':1.2', '/active', '/settings', 'u', b'Case \" X', 'wpa-psk', 2)
        self.session = Mock()
        self.session.target.return_value = 'lab@10.77.0.2'
        self.session.options.return_value = []
        self.con = Mock()
        self.con.GetSecrets.return_value = {h.SECURITY: {'psk': secrets.token_hex(16)}}

    def test_no_selection(self):
        self.assertEqual(h.provision(None, self.session), {'profile':'MANUAL'})
        self.session.target.assert_not_called()

    def test_no_device(self):
        with patch.object(h, '_ssh', return_value=b'UNAVAILABLE\n'), patch.object(h,'_connection') as pick:
            self.assertEqual(h._send(self.profile, self.session), 'NO_ADAPTER')
            pick.assert_not_called()

    def test_wrong_receiver(self):
        self.session.target.return_value = 'wrong'
        with patch.object(h, '_connection') as pick:
            with self.assertRaises(ValueError):
                h._send(self.profile, self.session)
            pick.assert_not_called()

    def test_changed(self):
        with patch.object(h, '_ssh', return_value=b'READY\n'), patch.object(h, '_connection',return_value=(None,self.con)):
            self.assertEqual(h._send(self.profile, self.session), 'CHANGED')
            self.con.GetSecrets.assert_not_called()

    def test_changed_during_authorization(self):
        with patch.object(h, '_ssh', return_value=b'READY\n') as ssh, patch.object(h, '_connection', side_effect=[(self.profile,self.con),(None,self.con)]):
            self.assertEqual(h._send(self.profile, self.session), 'CHANGED')
            self.con.GetSecrets.assert_called_once_with(h.SECURITY,timeout=25)
            ssh.assert_called_once_with(self.session, 'present')

    def test_pipe_to_gvariant(self):
        def channel(argv, **options):
            if argv[-1].endswith(' present'):
                return Mock(stdout=b'READY\n')
            require(argv[-1]=='/usr/local/bin/nura-wlan52 import')
            payload = options.pop('input')
            require(json.loads(payload)[3] not in repr([argv, options]))
            profile = g.settings(payload)
            require(profile[g.SECURITY]['psk'].unpack()==json.loads(payload)[3])
            require(bytes(profile[g.WIFI]['ssid'].unpack())==self.profile.ssid)
            require(profile[g.WIFI]['assigned-mac-address'].unpack()=='preserve')
            require(profile['connection']['autoconnect'].unpack())
            return Mock(stdout=b'ACCEPTED\n')

        with patch.object(h.sp, 'run', side_effect=channel), patch.object(h, '_connection',return_value=(self.profile,self.con)):
            self.assertEqual(h._send(self.profile,self.session),'SAVED_RAM')
            self.con.GetSecrets.assert_called_once_with(h.SECURITY,timeout=25)

    def test_sae_and_invalid(self):
        msg=[self.profile.ssid.hex(), 'sae', 0, secrets.token_hex(16)]
        self.assertEqual(g.settings(json.dumps(msg))[g.SECURITY]['pmf'].unpack(),3)
        for i, val in [(0,'00'), (0,'20'), (1,'open'), (2,4), (2,True), (3,'')]:
            data=msg[:]
            data[i]=val
            with self.assertRaises(ValueError):
                g.settings(json.dumps(data))

    def test_receiver_one_shot(self):
        with tempfile.TemporaryDirectory() as d:
            marker=Path(d)/'used'
            def file_path(name):
                require(name=='/run/nura-wlan52.used')
                return marker
            def create(name,mode):
                require(mode=='xb')
                return file_path(name).open(mode)
            activation=Mock()
            with patch.multiple(g,Path=file_path,hardware=Mock(),read_profile=Mock(return_value=b'fixture'),
                                activate=activation), patch.object(g.os,'geteuid',return_value=0), \
                 patch.object(g,'open',create,create=True), redirect_stdout(io.StringIO()) as out:
                g.accept()
                with self.assertRaises(ValueError):
                    g.accept()
                activation.assert_called_once_with(b'fixture')
                self.assertEqual(out.getvalue(),'ACCEPTED\n')

    def test_receiver_length(self):
        for content in (b'',b'x'*2049):
            with patch.object(g.sys,'stdin',Mock(buffer=io.BytesIO(content))):
                with self.assertRaises(ValueError):
                    g.read_profile()

    def test_reject_diagnostic_data(self):
        row=dict.fromkeys(h.FIELDS, True)
        for data in [dict(row,diagnostics='other'),dict(row,ok='yes'),{},dict(row,irq=False)]:
            with patch.object(h,'_ssh',return_value=json.dumps(data).encode()):
                result=h.probe(self.session)
                self.assertEqual(set(result),h.FIELDS)
                self.assertTrue(all(type(v) is bool for v in result.values()))
                self.assertFalse(result['ok'])


if __name__=='__main__':
    unittest.main()
