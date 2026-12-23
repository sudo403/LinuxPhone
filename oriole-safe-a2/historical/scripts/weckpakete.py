#!/usr/bin/env python3
# weckpakete.py [stunden] [netz]: netz = wlan0 (Vorgabe) oder rmnet0 (Mobilfunk, ohne Ethernetkopf). Kopfzeilen eingehender Unicast-Rahmen auf wlan0 mitschreiben (nur Kopfdaten, keine
# Nutzdaten; auf rmnet* auch ausgehende), um WLAN-Weckungen (bcmdhd „dhdpcie_host_wake caused by packets“ mit Src_mac) einem Pakettyp
# zuzuordnen. Anlass: 66 Weckungen am Alltagstag 01./02.12., alle Unicast, fast immer drei in 15–20 s.
# Aufeinanderfolgende Rahmen desselben Flusses innerhalb von 2 s werden zu einer Zeile mit Zähler zusammengefasst.
# Als root per systemd-run (hält keinen Schlaf auf). Protokoll /var/tmp/weckpakete.log, bleibt auf dem Handy.
import socket, struct, sys, time

PROTO = {1: "ICMP", 6: "TCP", 17: "UDP", 58: "ICMPv6"}
TCPF = "FSRPAUEC"


def ip4(b):
	return socket.inet_ntop(socket.AF_INET, b)


def ip6(b):
	return socket.inet_ntop(socket.AF_INET6, b)


def l4(proto, d, o):
	if proto in (6, 17) and len(d) >= o + 4:
		sp, dp = struct.unpack("!HH", d[o:o + 4])
		if proto == 6 and len(d) >= o + 14:
			f = d[o + 13]
			return f"{sp}->{dp} [{''.join(c for i, c in enumerate(TCPF) if f >> i & 1)}]"
		return f"{sp}->{dp}"
	if proto in (1, 58) and len(d) >= o + 2:
		return f"Typ {d[o]}/{d[o + 1]}"
	return ""


def beschreibe(d):
	typ = struct.unpack("!H", d[12:14])[0]
	if typ == 0x0806 and len(d) >= 42:
		op = struct.unpack("!H", d[20:22])[0]
		return f"ARP {'Anfrage' if op == 1 else 'Antwort' if op == 2 else op} {ip4(d[28:32])} fragt {ip4(d[38:42])}"
	if typ == 0x0800 and len(d) >= 34:
		ihl = (d[14] & 0xF) * 4
		p = d[23]
		return f"IPv4 {PROTO.get(p, p)} {ip4(d[26:30])} {l4(p, d, 14 + ihl)}"
	if typ == 0x86DD and len(d) >= 54:
		p = d[20]
		return f"IPv6 {PROTO.get(p, p)} {ip6(d[22:38])} {l4(p, d, 54)}"
	if typ == 0x888E:
		return "EAPOL"
	return f"Ethertyp 0x{typ:04x}"


def main():
	stunden = float(sys.argv[1]) if len(sys.argv) > 1 else 24
	s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
	netz = sys.argv[2] if len(sys.argv) > 2 else "wlan0"
	if netz != "rmnet":	# "rmnet" = alle Mobilfunk-Verbindungen (rmnet0 Daten, rmnet1 Anrufe)
		s.bind((netz, 0))
	s.settimeout(60)
	log = open("/var/tmp/weckpakete.log", "a", buffering=1)
	log.write(f"=== {time.strftime('%F %T')} Mitschnitt {stunden} h\n")
	ende = time.time() + stunden * 3600
	letzt, t_letzt, n = None, 0.0, 0
	puffer = bytearray(128)
	while time.time() < ende:
		try:
			laenge, adr = s.recvfrom_into(puffer, 128, socket.MSG_TRUNC)	# MSG_TRUNC: echte Rahmenlänge
		except socket.timeout:
			continue
		d = bytes(puffer[:min(laenge, 128)])
		if netz.startswith("rmnet"):
			d = bytes(12) + struct.pack("!H", adr[1]) + d
		if netz == "rmnet" and not adr[0].startswith("rmnet"):
			continue
		raus = adr[2] == socket.PACKET_OUTGOING
		if (adr[2] != socket.PACKET_HOST and not (raus and netz.startswith("rmnet"))) or len(d) < 14:
			continue
		t = time.time()
		text = f"{adr[0] + ' ' if netz == 'rmnet' else ''}{'raus' if raus else 'von'} ..{d[10]:02x}:{d[11]:02x} {laenge} B {beschreibe(d)}"
		schluessel = text.split(" [")[0]
		if schluessel == letzt and t - t_letzt < 2:
			n += 1
		else:
			if n:
				log.write(f"    … {n} weitere\n")
			ms = int(t % 1 * 1000)
			log.write(f"{time.strftime('%F %T', time.localtime(t))}.{ms:03d} {text}\n")
			letzt, n = schluessel, 0
		t_letzt = t
	log.write(f"=== Ende {time.strftime('%F %T')}\n")


main()
