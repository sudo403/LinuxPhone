#!/usr/bin/env python3
# fg-lesen.py [n] [abstand_s]: Alarm-Register des Akku-Messchips (MAX77759-FG = MAX1720x-Kern, I²C 0x36) lesen.
# Nur lesend, je Register eine I²C_RDWR-Transaktion (der Kerneltreiber greift parallel zu, siehe CLAUDE.md).
# Zeigt STATUS (Alarmbits), die Schwellen VALRT/TALRT/SALRT/IALRT, CONFIG/CONFIG2 und RepSOC; mit n > 1
# zusätzlich, wie oft der IRQ des Treibers (max170xx_battery in /proc/interrupts) zwischen zwei Lesungen kam.
#
# fg-lesen.py --abzug [--nur-android]: Registerabzug 0x00–0xFF (Schritt 1 in
#   docs/e/2026-12-14-akkumodell-portierungsplan.md), ohne 0x60–0x63 (Befehl/Sperren) und 0x80–0xAF (Kennlinie).
#   Namen aus Androids max_m5_reg.h/max_m5.h/max1720x.h, Umrechnungen aus max1720x_battery.c/.h.
#   Spalte „A“ = Register, das Android beim M5 für gültig hält (max_m5_is_reg, max_m5.c:1557);
#   --nur-android liest nur diese.
# fg-lesen.py --eeprom [ZIEL]: Pack-EEPROM über den Kerneltreiber at24 ganz lesen (nur lesen), roh nach ZIEL
#   (Vorgabe /var/tmp/pack-eeprom.bin) und als Hexdump nach ZIEL.hex, dann BRID/GMSR/CNHS auswerten.
#   Die Dateien enthalten die Pack-Seriennummer – nicht ins Repo.
# fg-lesen.py --eeprom-aus DATEI: einen gespeicherten Abzug auswerten (ohne Gerät).
# Kein Schreibzugriff auf Messchip oder EEPROM, in keiner Betriebsart.
import argparse, ctypes, fcntl, glob, os, sys, time

ADRESSE = 0x36
I2C_RDWR, I2C_M_RD = 0x0707, 0x0001
REGS = [('STATUS', 0x00), ('VALRT', 0x01), ('TALRT', 0x02), ('SALRT', 0x03), ('RepSOC', 0x06),
	('Temp', 0x08), ('Current', 0x0A), ('CONFIG', 0x1D), ('IALRT', 0xB4), ('CONFIG2', 0xBB)]
STATUS_BITS = {1: 'POR', 2: 'Imn', 3: 'Bst', 6: 'Imx', 7: 'dSOCi', 8: 'Vmn', 9: 'Tmn', 10: 'Smn', 11: 'Bi',
	       12: 'Vmx', 13: 'Tmx', 14: 'Smx', 15: 'Br'}

# --- Abzug -----------------------------------------------------------------------------------------------
# Nie lesen: 0x60 Befehl/Zusatzkonfiguration, 0x61 COMMSTAT, 0x62/0x63 Modellsperre, 0x80–0xAF Kennlinie.
GESPERRT = set(range(0x60, 0x64)) | set(range(0x80, 0xB0))
# max_m5_is_reg (max_m5.c:1557–1578) ohne die gesperrten Bereiche; 0xEB = CoTrim.
ANDROID = (set(range(0x00, 0x50)) | set(range(0xB0, 0xC0)) | {0xD0, 0xEB, 0xFB, 0xFF} | set(range(0xDC, 0xE0)))
RSENSE = 500		# maxim,rsense-default, Einheit 10 µΩ = 5 mΩ (gs101-raviole-battery.dtsi)
TASKPERIOD = {0x1680: (1, '175 ms'), 0x2D00: (2, '351 ms')}	# max_m5.c:41–42, max_m5_period2caplsb

# Name (max_m5_reg.h, Schreibweise des Datenblatts), Umrechnung:
#   cap  mAh = s16 · 500000/RSense µAh · Faktor (reg_to_micro_amp_h, max1720x_battery.h:33; Faktor 2 bei 351 ms)
#   pct  % = Wert/256 (reg_to_percentage)          temp °C = s16/256 (reg_to_deci_deg_cel)
#   volt mV = Wert · 0,078125 (reg_to_micro_volt)  cur  mA = s16 · 156250/RSense µA (reg_to_micro_amp)
#   zeit s = Wert · 5,625 (reg_to_seconds)
NAMEN = {
	0x00: ('Status', 'status'), 0x01: ('VAlrtTh', 'valrt'), 0x02: ('TAlrtTh', 'talrt'), 0x03: ('SAlrtTh', 'salrt'),
	0x04: ('AtRate', 'cur'), 0x05: ('RepCap', 'cap'), 0x06: ('RepSOC', 'pct'), 0x07: ('Age', 'pct'),
	0x08: ('Temp', 'temp'), 0x09: ('VCell', 'volt'), 0x0A: ('Current', 'cur'), 0x0B: ('AvgCurrent', 'cur'),
	0x0C: ('QResidual', 'cap'), 0x0D: ('MixSOC', 'pct'), 0x0E: ('AvSOC', 'pct'), 0x0F: ('MixCap', 'cap'),
	0x10: ('FullCap', 'cap'), 0x11: ('TTE', 'zeit'), 0x12: ('QRTable00', None), 0x13: ('FullSOCThr', 'pct'),
	0x14: ('RSlow', None), 0x15: ('RFast', None), 0x16: ('AvgTA', 'temp'), 0x17: ('Cycles', 'zyklen'),
	0x18: ('DesignCap', 'cap'), 0x19: ('AvgVCell', 'volt'), 0x1A: ('MaxMinTemp', None), 0x1B: ('MaxMinVolt', None),
	0x1C: ('MaxMinCurr', None), 0x1D: ('Config', 'config'), 0x1E: ('IChgTerm', 'cur'), 0x1F: ('AvCap', 'cap'),
	0x20: ('TTF', 'zeit'), 0x21: ('DevName', None), 0x22: ('QRTable10', None), 0x23: ('FullCapNom', 'cap'),
	0x24: ('TempNom', None), 0x25: ('TempLim', None), 0x26: ('AvgTA0', 'temp'), 0x27: ('AIN0', None),
	0x28: ('LearnCfg', None), 0x29: ('FilterCfg', None), 0x2A: ('RelaxCfg', None), 0x2B: ('MiscCfg', None),
	0x2C: ('TGain', None), 0x2D: ('TOff', None), 0x2E: ('CGain', None), 0x2F: ('COff', None),
	0x30: ('dV_acc', None), 0x31: ('dI_acc', None), 0x32: ('QRTable20', None), 0x33: ('AtTTF', 'zeit'),
	0x34: ('TConvert', None), 0x35: ('FullCapRep', 'cap'), 0x36: ('IAvgEmpty', 'cur'), 0x37: ('FCTC', None),
	0x38: ('RComp0', None), 0x39: ('TempCo', None), 0x3A: ('VEmpty', 'vempty'), 0x3B: ('AvgCurrent0', 'cur'),
	0x3C: ('TaskPeriod', 'taskperiod'), 0x3D: ('FStat', 'fstat'), 0x3E: ('Timer', 'timer'), 0x3F: ('ShdnTimer', None),
	0x40: ('ThmHot', None), 0x41: ('CTESample', None), 0x42: ('QRTable30', None), 0x43: ('ISys', None),
	0x44: ('AvgVCell0', 'volt'), 0x45: ('dQacc', None), 0x46: ('dPacc', None), 0x47: ('RlxSOC', 'pct'),
	0x48: ('VFSOC0', 'pct'), 0x49: ('ConvgCfg', None), 0x4A: ('VFRemCap', 'cap'), 0x4B: ('AvgISys', None),
	0x4C: ('QH0', 'cap'), 0x4D: ('QH', 'cap'), 0x4E: ('QL', None), 0x4F: ('MixAtFull', None),
	0xB0: ('Status2', None), 0xB1: ('VSys', None), 0xB2: ('TAlrtTh2', None), 0xB3: ('VByp', None),
	0xB4: ('IAlrtTh', None), 0xB5: ('TTF_Cfg', None), 0xB6: ('CV_MixCap', 'cap'), 0xB7: ('CV_HalfTime', None),
	0xB8: ('CGTempCo', None), 0xB9: ('Curve', None), 0xBA: ('HibCfg', None), 0xBB: ('Config2', 'config2'),
	0xBC: ('VRipple', None), 0xBD: ('RippleCfg', None), 0xBE: ('TimerH', 'timerh'), 0xBF: ('MaxError', None),
	0xD0: ('IIn', None), 0xDC: ('AtQResidual', 'cap'), 0xDD: ('AtTTE', 'zeit'), 0xDE: ('AtAvSOC', 'pct'),
	0xDF: ('AtAvCap', 'cap'),
	0xEB: ('CoTrim', None),		# max_m5.h:55
	0xFB: ('VFOCV', 'volt'),	# max1720x.h:123
	0xFF: ('VFSOC', 'pct'),		# max_m5.h:43
}
# Bitnamen aus max_m5_reg.h (MAX_M5_STATUS_*, _CONFIG_*, _CONFIG2_*, _FSTAT_*)
M5_STATUS = {0: 'Imn', 1: 'POR', 3: 'Bst', 4: 'IsysMx', 6: 'ThmHot', 7: 'dSOCi', 8: 'Vmn', 9: 'Tmn', 10: 'Smn',
	     11: 'Bi', 12: 'Vmx', 13: 'Tmx', 14: 'Smx', 15: 'Br'}
M5_CONFIG = {0: 'Ber', 1: 'Bei', 2: 'Aen', 3: 'FTHRM', 4: 'ETHRM', 5: 'ICFE', 6: 'I2CSH', 7: 'SHDN', 8: 'Tex',
	     9: 'Ten', 10: 'AINSH', 11: 'FGCC', 12: 'VS', 13: 'TS', 14: 'SS', 15: 'FCFE'}
M5_CONFIG2 = {4: 'OCVQEn', 5: 'LdMdl', 6: 'TAlrtEn', 7: 'dSOCen', 8: 'ThmHotAlrtEn', 9: 'ThmHotEn', 10: 'FCThmHot'}
M5_FSTAT = {0: 'DNR', 1: 'LdMdl', 2: 'WK', 3: 'AccEn', 4: 'xBst', 5: 'TimerStart', 6: 'RelDt2', 7: 'FQ', 8: 'EDet',
	    9: 'RelDt', 10: 'RelCk', 11: 'xBi', 12: 'DeBn', 13: 'TMode', 14: 'RDF', 15: 'xBr'}

# --- EEPROM (google_eeprom.c:19–64, gbms_storage.h:35–55) ---------------------------------------------------
EEPROM_GROESSE = 1024		# 24c08
BRID_ADR = 0x17			# BATT_EEPROM_TAG_BRID_OFFSET, 1 Byte
GMSR_ADR, GMSR_LEN = 0x42, 23	# BATT_EEPROM_TAG_GMSR_OFFSET, GBMS_GMSR_LEN
CNHS_ADR = 0x5A			# BATT_EEPROM_TAG_CNHS_OFFSET, 2 Byte
BRID_NAMEN = {0: 'generisch (maxim,default-a1-0k)', 2: 'Coslight (maxim,cos-a1-2k)', 3: 'Lishen (maxim,lsn-a1-3k)',
	      170: 'Attrappe (DUMMY_BATTERY_ID)'}
# struct model_state_save (max_m5.h:98–111), je u16 Little Endian, danach u8 CRC
GMSR_FELDER = ['RComp0', 'TempCo', 'FullCapRep', 'Cycles', 'FullCapNom', 'QRTable00', 'QRTable10', 'QRTable20',
	       'QRTable30', 'CV_MixCap', 'CV_HalfTime']
DESIGNCAP_DT = 0x08D6		# gs101-oriole-battery-data.dtsi, bei allen drei Zellen gleich
CAP_MAX_RATIO = 110		# MAX_M5_CAP_MAX_RATIO (max_m5.c:655)
# Übrige Felder, nur Lage und Länge (Inhalt wird nicht ausgegeben: Seriennummer u. Ä.)
EEPROM_FELDER = [('MINF', 0x00, 30), ('BGPN/SNUM', 0x03, 10), ('MYMD', 0x0F, 3), ('BRID', 0x17, 1),
		 ('STRD', 0x1E, 12), ('RSOC', 0x2A, 2), ('ACIM', 0x2C, 2), ('BCNT', 0x2E, 20), ('GMSR', 0x42, 23),
		 ('LOTR', 0x59, 1), ('CNHS', 0x5A, 2), ('SELC', 0x5C, 1), ('CELC', 0x5D, 1), ('HIST', 0x5E, 75 * 12),
		 ('AYMD', 0x3E5, 3), ('GCFE', 0x3E8, 2), ('RAVG', 0x3EA, 2), ('RFCN', 0x3EC, 2), ('DINF', 0x3EE, 16),
		 ('THAS', 0x3FE, 2)]


class Msg(ctypes.Structure):
	_fields_ = [('addr', ctypes.c_uint16), ('flags', ctypes.c_uint16),
		    ('len', ctypes.c_uint16), ('buf', ctypes.POINTER(ctypes.c_uint8))]


class Rdwr(ctypes.Structure):
	_fields_ = [('msgs', ctypes.POINTER(Msg)), ('nmsgs', ctypes.c_uint32)]


def bus():
	return '/dev/i2c-' + os.path.basename(glob.glob('/sys/bus/i2c/devices/*-0036')[0]).split('-')[0]


def lesen16(fd, reg):
	a, d = (ctypes.c_uint8 * 1)(reg), (ctypes.c_uint8 * 2)()
	msgs = (Msg * 2)(Msg(ADRESSE, 0, 1, a), Msg(ADRESSE, I2C_M_RD, 2, d))
	fcntl.ioctl(fd, I2C_RDWR, Rdwr(msgs, 2))
	return d[0] | d[1] << 8


def irq_zahl():
	for z in open('/proc/interrupts'):
		if 'max170xx_battery' in z:
			return sum(int(x) for x in z.split()[1:9] if x.isdigit())
	return -1


def alarm(n, abstand):
	fd = os.open(bus(), os.O_RDWR)
	alt = irq_zahl()
	for i in range(n):
		w = {name: lesen16(fd, reg) for name, reg in REGS}
		bits = ','.join(t for b, t in STATUS_BITS.items() if w['STATUS'] >> b & 1)
		neu = irq_zahl()
		print(f"{time.strftime('%T')} " + ' '.join(f'{k}=0x{v:04x}' for k, v in w.items())
		      + f" [{bits}] RepSOC {w['RepSOC'] / 256:.2f} % IRQ +{neu - alt}", flush=True)
		alt = neu
		if i + 1 < n:
			time.sleep(abstand)


def s16(v):
	return v - 0x10000 if v & 0x8000 else v


def bitliste(v, namen):
	return ','.join(t if b in namen else f'b{b}' for b in range(16) if v >> b & 1
			for t in [namen.get(b)]) or '-'


def deuten(art, v, faktor):
	"""Umgerechneter Wert nach Androids Formeln; faktor = Kapazitätsfaktor aus TaskPeriod (None = unbekannt)."""
	unsicher = '' if faktor else ' (TaskPeriod unbekannt, Faktor 1 angenommen)'
	f = faktor or 1
	if art == 'cap':
		return f'{s16(v) * 500000 / RSENSE * f / 1000:.0f} mAh{unsicher}'
	if art == 'pct':
		return f'{v / 256:.2f} %'
	if art == 'temp':
		return f'{s16(v) / 256:.1f} °C'
	if art == 'volt':
		return f'{v * 0.078125:.1f} mV'
	if art == 'cur':
		return f'{s16(v) * 156250 / RSENSE / 1000:.1f} mA'
	if art == 'zeit':
		return f'{v * 5.625:.0f} s = {v * 5.625 / 3600:.2f} h'
	if art == 'zyklen':	# reg_to_cycles: 1 Schritt = 1 % eines Zyklus
		return f'{v / 100:.2f} Zyklen'
	if art == 'status':
		return '[' + bitliste(v, M5_STATUS) + ']'
	if art == 'config':
		return '[' + bitliste(v, M5_CONFIG) + ']'
	if art == 'config2':
		return '[' + bitliste(v, M5_CONFIG2) + ']'
	if art == 'fstat':
		return '[' + bitliste(v, M5_FSTAT) + ']'
	if art == 'talrt':	# Modellversion im oberen Byte (max_m5.c:37–39)
		return f'Modellversion {v >> 8} (0x7f = Einschaltwert), Tmin {(v & 0xFF) - (256 if v & 0x80 else 0)} °C'
	if art == 'valrt':	# Datenblatt: 20 mV je Schritt
		return f'max {(v >> 8) * 20} mV, min {(v & 0xFF) * 20} mV'
	if art == 'salrt':
		return f'max {v >> 8} %, min {v & 0xFF} %'
	if art == 'vempty':	# reg_to_vempty/reg_to_vrecovery
		return f'leer {(v >> 7 & 0x1FF) * 10} mV, Erholung {(v & 0x7F) * 40} mV'
	if art == 'taskperiod':
		return TASKPERIOD[v][1] + f', Kapazitätsfaktor {TASKPERIOD[v][0]}' if v in TASKPERIOD else 'unbekannt'
	if art == 'timerh':	# reg_to_time_hr: 3,2 h je Schritt · Faktor
		return f'{v * 3.2 * f:.1f} h = {v * 3.2 * f / 24:.1f} Tage{unsicher}'
	if art == 'timer':	# Datenblatt (nicht aus Androids Quellen): ein Schritt = eine Taktperiode
		return f'{v * 0.17578 * f:.0f} s (Datenblatt){unsicher}'
	return ''


def abzug(nur_android):
	fd = os.open(bus(), os.O_RDWR)
	werte = {}
	for reg in range(0x100):
		if reg in GESPERRT or (nur_android and reg not in ANDROID):
			continue
		try:
			werte[reg] = lesen16(fd, reg)
		except OSError as e:
			werte[reg] = e
	os.close(fd)
	tp = werte.get(0x3C)
	faktor = TASKPERIOD[tp][0] if tp in TASKPERIOD else None
	print(f"# Abzug {time.strftime('%F %T')} {bus()} 0x{ADRESSE:02x}, RSense 5 mΩ, "
	      f"uptime {open('/proc/uptime').read().split()[0]} s; nicht gelesen: 0x60–0x63, 0x80–0xAF")
	for reg, v in werte.items():
		name, art = NAMEN.get(reg, ('-', None))
		a = 'A' if reg in ANDROID else ' '
		if isinstance(v, OSError):
			print(f'0x{reg:02X} {a} {name:<12} = Fehler ({v.strerror})')
			continue
		print(f'0x{reg:02X} {a} {name:<12} = 0x{v:04X}  {deuten(art, v, faktor)}'.rstrip())
	n = sum(1 for v in werte.values() if isinstance(v, OSError))
	print(f'# {len(werte)} Register, {n} Lesefehler')


def crc8(daten, crc=0xFF):
	"""Wie crc8() des Kernels mit crc8_populate_msb(…, 0x07) und CRC8_INIT_VALUE 0xFF (max_m5.c:44, 690–712)."""
	for b in daten:
		crc ^= b
		for _ in range(8):
			crc = (crc << 1 ^ 0x07) & 0xFF if crc & 0x80 else crc << 1 & 0xFF
	return crc


def hexdump(daten):
	zeilen = []
	for i in range(0, len(daten), 16):
		z = daten[i:i + 16]
		zeilen.append(f'{i:04x}  ' + ' '.join(f'{b:02x}' for b in z).ljust(48)
			      + ' ' + ''.join(chr(b) if 32 <= b < 127 else '.' for b in z))
	return '\n'.join(zeilen) + '\n'


def eeprom_lesen(ziel):
	pfade = glob.glob('/sys/bus/i2c/devices/*-0050/eeprom')
	if not pfade:
		sys.exit('kein /sys/bus/i2c/devices/*-0050/eeprom – at24 geladen (modprobe at24)?')
	fd = os.open(pfade[0], os.O_RDONLY)
	daten = b''
	while len(daten) < EEPROM_GROESSE:
		teil = os.read(fd, EEPROM_GROESSE - len(daten))
		if not teil:
			break
		daten += teil
	os.close(fd)
	for pfad, inhalt in ((ziel, daten), (ziel + '.hex', hexdump(daten).encode())):
		aus = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
		os.write(aus, inhalt)
		os.close(aus)
	print(f'# {pfade[0]}: {len(daten)} Byte gelesen → {ziel}, Hexdump {ziel}.hex (Seriennummer darin, nicht ins Repo)')
	return daten


def eeprom_auswerten(d):
	if len(d) < CNHS_ADR + 2:
		sys.exit(f'Abzug zu kurz ({len(d)} Byte)')
	if len(d) != EEPROM_GROESSE:
		print(f'# Achtung: {len(d)} statt {EEPROM_GROESSE} Byte')
	if all(b == 0xFF for b in d) or all(b == 0 for b in d):
		print('# Achtung: Abzug ist ganz 0xFF bzw. 0x00 – EEPROM leer oder Lesefehler')

	brid = d[BRID_ADR]
	print(f"BRID 0x{BRID_ADR:02X} = {brid} → {BRID_NAMEN.get(brid, 'unbekannt – kein Modell im DT')}")

	g = d[GMSR_ADR:GMSR_ADR + GMSR_LEN]
	print(f'GMSR 0x{GMSR_ADR:02X}, {GMSR_LEN} Byte: {g.hex(" ")}')
	w = {n: g[2 * i] | g[2 * i + 1] << 8 for i, n in enumerate(GMSR_FELDER)}
	ist, soll = g[22], crc8(g[:22])
	for n, v in w.items():
		art = {'FullCapRep': 'cap', 'FullCapNom': 'cap', 'CV_MixCap': 'cap', 'Cycles': 'zyklen'}.get(n)
		# Kapazitäten im Stand von Androids Modell (TaskPeriod 0x2D00, Faktor 2)
		print(f'  {n:<12} = 0x{v:04X}  {deuten(art, v, 2)}'.rstrip())
	print(f"  CRC8         = 0x{ist:02X}, gerechnet 0x{soll:02X} → {'stimmt' if ist == soll else 'FALSCH'}")
	# max_m5_check_state_data (max_m5.c:656–685), Reihenfolge wie dort
	max_cap = DESIGNCAP_DT * CAP_MAX_RATIO // 100
	if all(b == 0xFF for b in g):
		urteil = 'leer (alles 0xFF, -ENODATA)'
	elif w['RComp0'] == 0xFF:
		urteil = 'verworfen: RComp0 = 0xFF'
	elif w['TempCo'] == 0xFFFF:
		urteil = 'verworfen: TempCo = 0xFFFF'
	elif all(w[f'QRTable{i}0'] == 0xFFFF for i in range(4)):
		urteil = 'verworfen: alle QRTable 0xFFFF'
	elif w['FullCapRep'] > max_cap:
		urteil = f'verworfen: FullCapRep > 110 % DesignCap (0x{max_cap:04X})'
	elif w['FullCapNom'] > max_cap:
		urteil = f'verworfen: FullCapNom > 110 % DesignCap (0x{max_cap:04X})'
	elif ist != soll:
		urteil = 'verworfen: CRC falsch'
	else:
		urteil = 'gültig – Android setzte RComp0, TempCo, FullCapRep/Nom, QRTable ein'
	print(f'  Androids Prüfung (DesignCap 0x{DESIGNCAP_DT:04X}): {urteil}')

	c = d[CNHS_ADR] | d[CNHS_ADR + 1] << 8
	if c == 0xFFFF:
		print(f'CNHS 0x{CNHS_ADR:02X} = 0xFFFF → leer')
	else:
		# max1720x_restore_battery_cycle (max1720x_battery.c:1503–1555): halber Registerwert, Bit 15 = +655 Zyklen
		reg, ueber = c << 1 & 0xFFFF, 655 if c & 0x8000 else 0
		print(f'CNHS 0x{CNHS_ADR:02X} = 0x{c:04X} → Register Cycles 0x{reg:04X} = {reg / 100:.2f} Zyklen'
		      + (f' + Überlauf {ueber} = {reg / 100 + ueber:.2f} Zyklen' if ueber else ''))

	print('Feldlagen (google_eeprom.c), Inhalt nur als „belegt/leer“:')
	for name, adr, n in EEPROM_FELDER:
		teil = d[adr:adr + n]
		stand = 'fehlt' if len(teil) < n else 'leer (0xFF)' if all(b == 0xFF for b in teil) else 'belegt'
		print(f'  {name:<10} 0x{adr:03X} +{n:<4} {stand}')


def main():
	p = argparse.ArgumentParser(description='Akku-Messchip MAX77759-FG und Pack-EEPROM lesen (nur lesend)')
	p.add_argument('n', nargs='?', type=int, default=1, help='Anzahl Alarm-Lesungen (Vorgabe 1)')
	p.add_argument('abstand', nargs='?', type=float, default=2, help='Abstand in s (Vorgabe 2)')
	p.add_argument('--abzug', action='store_true', help='Registerabzug 0x00–0xFF ohne 0x60–0x63 und 0x80–0xAF')
	p.add_argument('--nur-android', action='store_true',
		       help='mit --abzug: nur die Register, die Android beim M5 für gültig hält')
	p.add_argument('--eeprom', nargs='?', const='/var/tmp/pack-eeprom.bin', metavar='ZIEL',
		       help='Pack-EEPROM über at24 lesen, nach ZIEL und ZIEL.hex sichern, auswerten')
	p.add_argument('--eeprom-aus', metavar='DATEI', help='gespeicherten EEPROM-Abzug auswerten')
	a = p.parse_args()
	if a.abzug:
		abzug(a.nur_android)
	if a.eeprom:
		eeprom_auswerten(eeprom_lesen(a.eeprom))
	if a.eeprom_aus:
		eeprom_auswerten(open(a.eeprom_aus, 'rb').read())
	if not (a.abzug or a.eeprom or a.eeprom_aus):
		alarm(a.n, a.abstand)


main()
