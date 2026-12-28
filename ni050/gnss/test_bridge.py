import os
import runpy
import socket
import struct
from contextlib import ExitStack
from pathlib import Path

bridge = runpy.run_path(str(Path(__file__).with_name('bridge.py')))
payload = b'GNGGA,143124.0,0000.1,N,00000.2,E,1,07,1.1,2.0,M,-1.0,M,,'
header = struct.pack('<BHIIB',0,1,1,1,4) + b'gpsd\0GL_NMEA[0]['


def make(line):
    crc=0
    for b in line:
        crc ^= b
    return header + b'$' + line + b'*%02X]\0' % crc


with ExitStack() as context:
    def pair(kind):
        a,b = socket.socketpair(socket.AF_UNIX,kind)
        for sock in a,b:
            context.enter_context(sock)
            sock.settimeout(1)
        return a,b

    sender,source = pair(socket.SOCK_DGRAM)
    receiver,client = pair(socket.SOCK_STREAM)
    source.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
    identity = os.getpid(),os.getuid()
    def relay(data,producer=identity,consumer=identity):
        sender.send(data)
        return bridge['forward_one'](source,receiver,producer,consumer)

    for talker in b'GN',b'GP':
        valid = make(talker+payload[2:])
        assert relay(valid)
        assert client.recv(120) == valid[len(header):-2] + b'\r\n'
    bad=[make(payload.replace(a,b)) for a,b in (
        (b'143124',b'246060'),(b'GNGGA',b'GLGGA'),(b'0000.1',b'0060.0'),(b',N,',b',W,'),
        (b'00000.2',b'18000.1'),(b',1,07',b',0,07'),(b',1,07',b',1,00'),(b'1.1',b'0.0'),
        (b'-1.0',b'FOO'),(b'M,,',b'M,,' + b'12345'))]
    bad += [b'X',valid[:30],valid.replace(b'gpsd',b'fake'),valid.replace(b'07',b'08'),
            valid+valid,valid+b'X'*4096,b'\x02'+valid[1:]]
    for item in bad:
        assert not relay(item)
    assert not relay(valid,producer=(-1,-1))
    try:
        relay(valid,consumer=(-1,-1))
    except PermissionError:
        pass
    else:
        raise AssertionError('peer check')
    receiver.close()
    assert client.recv(1024) == b''
    print(f'PASS synthetic logdw to local Unix stream, 2 forwarded, {len(bad)+2} blocked, GNSS hardware NOT TESTED')
