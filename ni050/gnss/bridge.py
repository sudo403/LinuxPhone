"""One private liblog datagram to a connected, authorised GeoClue peer.

No device opens, public sockets, last-position cache or log output. The supervisor
must supply dedicated Unix endpoints and the verified uid and pid on each end.
"""
import re
import socket
import struct

_CREDS = struct.Struct('3i')
_FORMAT = re.compile(rb'GL_NMEA\[[0-9]\]\[(\$G[NP]GGA,[0-9.,A-Z-]+\*[0-9A-Fa-f]{2})(?=[\r\n\]]|$)')


def _coordinate(token, width, limit):
    return (re.fullmatch(rb'[0-9]{%d}(?:\.[0-9]{1,9})?' % width, token)
            and int(token[width-2:width]) < 60 and float(token) <= limit)


def gga(datagram):
    if not 20 <= len(datagram) <= 4096:
        return None
    channel, _, _, ns, level = struct.unpack_from('<BHIIB', datagram)
    if channel not in (0, 3) or not 2 <= level <= 7 or ns >= 10**9:
        return None
    tag, _, raw = datagram[12:].partition(b'\0')
    if tag != b'gpsd' or b'\0' in raw[:-1]:
        return None
    match = _FORMAT.search(raw.removesuffix(b'\0'))
    if not match or raw.count(b'GL_NMEA[') != 1:
        return None
    line = match[1]
    if len(line) > 100:
        return None
    checksum = 0
    for b in line[1:-3]:
        checksum ^= b
    f = line[:-3].split(b',')
    if checksum != int(line[-2:], 16) or len(f) != 15:
        return None
    if not (re.fullmatch(rb'(?:[01][0-9]|2[0-3])[0-5][0-9][0-5][0-9](?:\.[0-9]+)?', f[1])
            and _coordinate(f[2],4,9000) and f[3] in (b'N',b'S')
            and _coordinate(f[4],5,18000) and f[5] in (b'W',b'E')
            and f[6] in (b'1',b'2',b'4',b'5')
            and re.fullmatch(rb'[0-9]{1,2}',f[7]) and int(f[7])
            and re.fullmatch(rb'[0-9]+(?:\.[0-9]+)?',f[8]) and 0 < float(f[8]) < 100
            and all(re.fullmatch(rb'-?[0-9]+(?:\.[0-9]+)?',f[i]) for i in (9,11))
            and f[10] == f[12] == b'M'
            and re.fullmatch(rb'(?:[0-9]+(?:\.[0-9]+)?)?',f[13])
            and re.fullmatch(rb'[0-9]{0,4}',f[14])):
        return None
    return line + b'\r\n'


def forward_one(source, receiver, producer, consumer):
    """Reject truncation and foreign senders. Close session on a write error."""
    for sock, kind in ((source, socket.SOCK_DGRAM),(receiver, socket.SOCK_STREAM)):
        if sock.family != socket.AF_UNIX or sock.type != kind:
            raise ValueError('private Unix sockets required')
    if not source.getsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED):
        raise ValueError('missing sender credentials')
    peer = receiver.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,_CREDS.size)
    if _CREDS.unpack(peer)[:2] != consumer:
        raise PermissionError('wrong consumer')
    packet, controls, flags, _ = source.recvmsg(4096, socket.CMSG_SPACE(_CREDS.size))
    if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        return False
    creds = [value for level,key,value in controls
             if level == socket.SOL_SOCKET and key == socket.SCM_CREDENTIALS]
    if len(creds) != 1 or _CREDS.unpack(creds[0])[:2] != producer:
        return False
    sentence = gga(packet)
    if not sentence:
        return False
    receiver.sendall(sentence)
    return True
