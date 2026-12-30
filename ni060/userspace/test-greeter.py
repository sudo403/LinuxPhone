"""Exercise greetd framing and local session policy without real accounts."""
import unittest, runpy, socket, struct, json
from pathlib import Path
from unittest.mock import Mock, patch
client=runpy.run_path(str(Path(__file__).with_name('nura-greeter')))
login=client['login']

class Greeter(unittest.TestCase):
    def test_frames(self):
        for n in (0,2,65537):
            a,b=socket.socketpair()
            with a,b:
                b.sendall(struct.pack('=I',n)+b'{}')
                if n==2:
                    self.assertEqual(client['exchange'](a,'cancel_session'),{})
                    length,=struct.unpack('=I',b.recv(4))
                    self.assertEqual(json.loads(b.recv(length)),dict(type='cancel_session'))
                else:
                    with self.assertRaises(ValueError):
                        client['exchange'](a,'cancel_session')

    def test_login(self):
        secret=dict(type='auth_message',auth_message_type='secret')
        ok=dict(type='success')
        info=dict(type='auth_message',auth_message_type='info')
        for messages,expected in [([secret,ok,ok],True),([info,secret,ok,ok],True),
                                  ([ok,ok],False),([secret,secret,ok],False),
                                  ([secret,dict(type='error'),ok],False)]:
            exchange=Mock(side_effect=messages)
            with patch.dict(login.__globals__,exchange=exchange):
                self.assertEqual(login(None,lambda:'test'),expected)
            calls=exchange.call_args_list
            self.assertEqual(calls[0].kwargs,dict(username='lab'))
            self.assertEqual(calls[-1].args[1],'start_session' if expected else 'cancel_session')
            if expected:
                self.assertEqual(calls[-1].kwargs['cmd'],['/usr/local/bin/nura-session'])

if __name__=='__main__':
    unittest.main()
