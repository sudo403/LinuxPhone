#!/usr/bin/env python3
# prime-import-test.py [n]: 5e.3 Schritt 7 ohne Oberfläche – verstreuten Puffer (dma-heap „system“) anlegen,
# per PRIME in gs101-drm importieren und daraus einen Framebuffer (XRGB8888, 1080×2400) machen.
# Ohne SysMMU-Übersetzung scheitert der Import (swiotlb/nicht zusammenhängend), mit Übersetzung muss er gehen.
# Als root (ungebunden authentifiziert). Nur Anlegen/Freigeben, nichts wird angezeigt.
import ctypes, fcntl, glob, os, sys

def IOWR(t, nr, size):
	return (3 << 30) | (size << 16) | (ord(t) << 8) | nr

class HeapAlloc(ctypes.Structure):
	_fields_ = [('len', ctypes.c_uint64), ('fd', ctypes.c_uint32), ('fd_flags', ctypes.c_uint32),
		    ('heap_flags', ctypes.c_uint64)]

class PrimeHandle(ctypes.Structure):
	_fields_ = [('handle', ctypes.c_uint32), ('flags', ctypes.c_uint32), ('fd', ctypes.c_int32)]

class FbCmd2(ctypes.Structure):
	_fields_ = [('fb_id', ctypes.c_uint32), ('width', ctypes.c_uint32), ('height', ctypes.c_uint32),
		    ('pixel_format', ctypes.c_uint32), ('flags', ctypes.c_uint32),
		    ('handles', ctypes.c_uint32 * 4), ('pitches', ctypes.c_uint32 * 4),
		    ('offsets', ctypes.c_uint32 * 4), ('modifier', ctypes.c_uint64 * 4)]

class GemClose(ctypes.Structure):
	_fields_ = [('handle', ctypes.c_uint32), ('pad', ctypes.c_uint32)]

HEAP_ALLOC = IOWR('H', 0, ctypes.sizeof(HeapAlloc))
PRIME_FD_TO_HANDLE = IOWR('d', 0x2e, ctypes.sizeof(PrimeHandle))
ADDFB2 = IOWR('d', 0xb8, ctypes.sizeof(FbCmd2))
RMFB = IOWR('d', 0xaf, 4)
GEM_CLOSE = (1 << 30) | (ctypes.sizeof(GemClose) << 16) | (ord('d') << 8) | 0x09
XR24 = 0x34325258
W, H = 1080, 2400


def karte():
	for c in sorted(glob.glob('/sys/class/drm/card[0-9]')):
		if 'gs101' in os.path.realpath(c + '/device/driver'):
			return '/dev/dri/' + os.path.basename(c)
	sys.exit('gs101-drm nicht gefunden')


def main():
	n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
	heap = os.open('/dev/dma_heap/system', os.O_RDWR)
	drm = os.open(karte(), os.O_RDWR)
	ok = 0
	for i in range(n):
		a = HeapAlloc(len=W * H * 4, fd_flags=os.O_RDWR | os.O_CLOEXEC)
		fcntl.ioctl(heap, HEAP_ALLOC, a)
		p = PrimeHandle(fd=a.fd)
		try:
			fcntl.ioctl(drm, PRIME_FD_TO_HANDLE, p)
		except OSError as e:
			print(f'{i}: PRIME-Import gescheitert: {e}')
			os.close(a.fd)
			continue
		f = FbCmd2(width=W, height=H, pixel_format=XR24)
		f.handles[0], f.pitches[0] = p.handle, W * 4
		try:
			fcntl.ioctl(drm, ADDFB2, f)
			print(f'{i}: Import ok (Handle {p.handle}), Framebuffer {f.fb_id}')
			fcntl.ioctl(drm, RMFB, ctypes.c_uint32(f.fb_id))
			ok += 1
		except OSError as e:
			print(f'{i}: Import ok, ADDFB2 gescheitert: {e}')
		fcntl.ioctl(drm, GEM_CLOSE, GemClose(handle=p.handle))
		os.close(a.fd)
	print(f'{ok}/{n} Framebuffer aus verstreuten Puffern')


main()
