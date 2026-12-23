"""Read-only protocol harness, no TIPC, block device or RPMB access."""
import struct
READ, GET_SIZE = 8, 12
OK, ACCESS, NOT_VALID = 0, 5, 2

class Snapshot:
    """Only caller-supplied non-secret fixtures, no live secure-storage handles."""
    def __init__(self, fixtures):
        self.files = {n: bytes(b) for n,b in fixtures.items()
                      if type(n) is int and type(b) is bytes}

    def handle(self,cmd,payload):
        if cmd not in (READ, GET_SIZE):
            return ACCESS,b''
        if len(payload)!=(4 if cmd==GET_SIZE else 16):
            return NOT_VALID,b''
        if cmd==GET_SIZE:
            handle,=struct.unpack('<I',payload)
            if handle not in self.files:
                return ACCESS,b''
            return OK,struct.pack('<Q',len(self.files[handle]))
        handle,size,off=struct.unpack('<IIQ',payload)
        if size>4096:
            return NOT_VALID,b''
        if handle not in self.files:
            return ACCESS,b''
        return OK,self.files[handle][off:off+size]

if __name__=='__main__':
    raise SystemExit(77)
