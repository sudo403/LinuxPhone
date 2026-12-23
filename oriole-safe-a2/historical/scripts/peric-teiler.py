#!/usr/bin/env python3
# peric-teiler.py: USI-Teiler von CMU_PERIC0/1 in der Hardware gegen den Linux-Cache
# (debugfs clk_rate, für Teiler ohne CLK_GET_RATE_NOCACHE nicht neu berechnet).
# Nur lesend; CMU_PERIC0/1 sind im laufenden Betrieb eingeschaltet. Als root.
import mmap, os, struct

fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
seiten = {}


def r(a):
	base = a & ~0xfff
	if base not in seiten:
		seiten[base] = mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ, offset=base)
	return struct.unpack_from("<I", seiten[base], a - base)[0]


def cache(name):
	try:
		return int(open("/sys/kernel/debug/clk/%s/clk_rate" % name).read())
	except OSError:
		return -1


P0, P1 = 0x10800000, 0x10c00000
liste = [
	("peric0_usi0_uart", P0, 0x0620, 0x1804), ("peric0_usi14_usi", P0, 0x0640, 0x180c),
	("peric0_usi1_usi", P0, 0x0650, 0x1810), ("peric0_usi2_usi", P0, 0x0660, 0x1814),
	("peric0_usi3_usi", P0, 0x0670, 0x1820), ("peric0_usi4_usi", P0, 0x0680, 0x1824),
	("peric0_usi5_usi", P0, 0x0690, 0x1828), ("peric0_usi6_usi", P0, 0x06a0, 0x182c),
	("peric0_usi7_usi", P0, 0x06b0, 0x1830), ("peric0_usi8_usi", P0, 0x06c0, 0x1834),
	("peric1_usi0_usi", P1, 0x0620, 0x1804), ("peric1_usi10_usi", P1, 0x0630, 0x1808),
	("peric1_usi11_usi", P1, 0x0640, 0x180c), ("peric1_usi12_usi", P1, 0x0650, 0x1810),
	("peric1_usi13_usi", P1, 0x0660, 0x1814), ("peric1_usi9_usi", P1, 0x0670, 0x1818),
]
for n, b, mux, div in liste:
	m = r(b + mux)
	d = r(b + div)
	quelle = cache("mout_%s_user" % n)
	soll = cache("dout_%s" % n)
	hw = quelle // ((d & 0xf) + 1) if quelle > 0 else -1
	print("%-18s mux %08x div %08x  hw %10d  cache %10d %s" % (
		n, m, d, hw, soll, "" if hw == soll else "<-- ABWEICHUNG"))
