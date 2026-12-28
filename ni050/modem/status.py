"""Metadata only for individual SIT replies. No device access, writes or dispatch."""
import ipaddress
import struct


def _usable(value):
    address = ipaddress.ip_address(value)
    return not (address.is_multicast or address.is_unspecified or
                address.is_loopback or address.is_link_local or
                int(address) == 0xffffffff)


def reply(packet, expected_id, expected_seq, *, available_cids=()):
    """Conservative subset of GS101 SIT. Reject unsupported and malformed data.

    The caller must match the outstanding transaction exactly and supply the
    context IDs independently derived from already enumerated rmnet devices.
    """
    if not 12 <= len(packet) <= 65535:
        raise ValueError('frame size')
    kind, reserved, mid, size, seq, err, pad = struct.unpack_from('<BBHHIBB',packet)
    if kind != 1 or reserved or pad or size != len(packet) or not seq:
        raise ValueError('frame header')
    if seq != expected_seq or mid != expected_id or mid not in (0x0801,0x0701,0x0600):
        raise ValueError('unexpected transaction')
    if err:
        return dict(response_ok=False)
    data = packet[12:]
    if mid == 0x0801:
        if len(data) != 4:
            raise ValueError('radio state length')
        state, = struct.unpack('<I',data)
        if state not in (1,2):
            raise ValueError('unknown radio state')
        return dict(response_ok=True, radio_on=state==2)
    if mid == 0x0701:
        if len(data) < 4 or data[0] not in range(6):
            raise ValueError('registration')
        registered = data[0] in (1,5) and data[1] == 0
        return dict(response_ok=True,registered=registered,roaming=registered and data[0]==5,
                    lte=registered and data[3]==14)
    if len(data) < 0x84:
        raise ValueError('PDP length')
    status,cid,active,family=struct.unpack_from('<HBBB',data)
    if status or not active:
        return dict(response_ok=True,context_active=False)
    mtu,=struct.unpack_from('<I',data,0x7f)
    dns=data[0x19]
    if not (cid and cid in available_cids and active in (1,2)
            and family in (1,2,3) and not dns & ~3 and 1280 <= mtu <= 1500):
        raise ValueError('unsupported context')
    if ((family & 1 and not _usable(data[5:9])) or (family & 2 and not _usable(data[9:25]))):
        raise ValueError('invalid local address')
    dns4=bool(dns & 1) and any(_usable(data[i:i+4]) for i in (0x1a,0x2e))
    dns6=bool(dns & 2) and any(_usable(data[i:i+16]) for i in (0x1e,0x32))
    return dict(response_ok=True,context_active=True,rmnet_index=cid-1,mtu=mtu,
                ipv4=bool(family & 1),ipv6=bool(family & 2),dns4=dns4,dns6=dns6)
