"""Payload transport for a preselected channel. No device discovery or boot authority."""
import hashlib, os, select, time

def transfer(ready,fd,files,deadline):
    """Write root, then modules. Receiver verifies both hashes before mounting."""
    if ready.rstrip(b'\r\n')!=b'NI060-READY' or len(files)!=2:
        raise ValueError('unexpected Live handshake')
    if os.get_blocking(fd):
        raise ValueError('bounded non-blocking transport required')
    count=0
    for path,expected in files:
        h=hashlib.sha256()
        with path.open('rb') as src:
            while chunk:=src.read(256*1024):
                h.update(chunk)
                buf=memoryview(chunk)
                while buf:
                    left=deadline-time.monotonic()
                    if left<=0 or not select.select([],[fd],[],left)[1]:
                        raise TimeoutError('Live transfer timed out')
                    try:
                        n=os.write(fd,buf)
                    except BlockingIOError:
                        continue
                    if n<=0:
                        raise BrokenPipeError('Live transport closed')
                    count+=n
                    buf=buf[n:]
        if h.hexdigest()!=expected:
            raise ValueError('Live source changed')
    return count
