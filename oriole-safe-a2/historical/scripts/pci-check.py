#!/usr/bin/env python3
# Phase C.1: PCI-Geräte über sysfs zeigen (auf dem Handy gibt es kein lspci)
# und optional die ChipCommon-ID des BCM4389 über das BAR0-Fenster lesen.
# Auf dem Handy:
#   python3 ~/pci-check.py                          Liste (ohne root)
#   sudo python3 ~/pci-check.py --chipid 0000:01:00.0   Chip-ID (root)
# Für --chipid wird die Speicherdekodierung über „enable“ eingeschaltet
# (pci_enable_device) und danach wieder aus: Ohne sie endet ein MMIO-Lesen
# als Unsupported Request – auf arm64 womöglich ein SError.
import mmap
import os
import struct
import sys

D = "/sys/bus/pci/devices"
BAR0_WINDOW = 0x80            # brcmfmac BRCMF_PCIE_BAR0_WINDOW
CHIPCOMMON = 0x18000000       # SI_ENUM_BASE


def rd(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return "-"


def liste():
    devs = sorted(os.listdir(D))
    if not devs:
        print("keine PCI-Geräte")
    for dev in devs:
        p = f"{D}/{dev}"
        print(f"{dev}  {rd(p + '/vendor')}:{rd(p + '/device')}  Klasse {rd(p + '/class')}  "
              f"Link {rd(p + '/current_link_speed')} x{rd(p + '/current_link_width')}  "
              f"(max {rd(p + '/max_link_speed')} x{rd(p + '/max_link_width')})")
        for i, line in enumerate(rd(p + "/resource").splitlines()[:6]):
            start, end, _ = (int(x, 16) for x in line.split())
            if end:
                print(f"    BAR{i}: 0x{start:08x}–0x{end:08x} ({(end - start + 1) // 1024} KiB)")


def chipid(dev):
    p = f"{D}/{dev}"
    if rd(p + "/vendor") != "0x14e4":
        sys.exit(f"{dev} ist kein Broadcom-Gerät")
    with open(p + "/enable", "w") as f:
        f.write("1")
    try:
        with open(p + "/config", "r+b", buffering=0) as c:
            c.seek(BAR0_WINDOW)
            c.write(struct.pack("<I", CHIPCOMMON))
            c.seek(BAR0_WINDOW)
            win = struct.unpack("<I", c.read(4))[0]
        fd = os.open(p + "/resource0", os.O_RDWR | os.O_SYNC)
        mm = mmap.mmap(fd, mmap.PAGESIZE, mmap.MAP_SHARED, mmap.PROT_READ)
        words = memoryview(mm).cast("I")      # 32-Bit-Zugriff
        val = words[0]
        words.release()
        mm.close()
        os.close(fd)
        print(f"BAR0-Fenster 0x{win:08x}, ChipCommon-ID 0x{val:08x}: "
              f"Chip 0x{val & 0xffff:04x}, Revision {(val >> 16) & 0xf}")
    finally:
        with open(p + "/enable", "w") as f:
            f.write("0")


if len(sys.argv) == 3 and sys.argv[1] == "--chipid":
    chipid(sys.argv[2])
else:
    liste()
