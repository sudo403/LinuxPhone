#!/bin/sh
# pmu-reg-lesen.sh <offset hex> [...]: einzelne PMU-Register über die SMC-Regmap lesen (als root, nur lesend).
# Der Zeilenindex kommt aus der debugfs-Datei "range" (lesbare Bereiche, ohne Hardwarezugriff); gelesen wird nur
# die Zeile des gewünschten Registers (plus Zeile 0 für die Zeilenbreite). Nur Offsets aus gs101_pmu_rd_registers.
R=/sys/kernel/debug/regmap/17460000.system-controller-pmu_regs
python3 -I - "$R" "$@" <<'PY'
import os, sys
r, offs = sys.argv[1], [int(a, 16) for a in sys.argv[2:]]
bereiche = []
for z in open(r + '/range'):
	a, _, b = z.strip().partition('-')
	bereiche.append((int(a, 16), int(b or a, 16)))
fd = os.open(r + '/registers', os.O_RDONLY)	# ungepuffert: jedes read liest nur die angefragten Zeilen
breite = len(os.read(fd, 40).split(b'\n')[0]) + 1
for off in offs:
	idx = 0
	for a, b in bereiche:
		if a <= off <= b:
			idx += (off - a) // 4; break
		idx += (b - a) // 4 + 1
	else:
		print(f'{off:#x}: nicht lesbar'); continue
	os.lseek(fd, idx * breite, os.SEEK_SET); z = os.read(fd, breite).decode().strip()
	print(z if int(z.split(':')[0], 16) == off else f'{off:#x}: Zeile passt nicht ({z})')
PY
