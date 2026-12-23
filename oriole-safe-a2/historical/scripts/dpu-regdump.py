#!/usr/bin/env python3
# Liest (nur lesend!) die Register der gs101-Anzeigekette aus, wie der Bootloader
# sie hinterlassen hat: DECON, Fenster, DSC, DPU-DMA, DPP, DSIM, D-PHY, SysMMU,
# CMU_DISP. Ausführen auf dem Handy als root:
#   sudo python3 ~/dpu-regdump.py ~/dpu-regs.txt [BLOCK ...]
# Zugriffe sind ausschließlich 32-Bit-Lesezugriffe auf ausgerichtete Adressen.
# FIFO-Register (DSIM PKTHDR/PAYLOAD/RXFIFO) und Secure-Register werden ausgelassen.
# NICHT aufnehmen: PMU (0x1746xxxx) – auf gs101 auch lesend nur per SMC, ein
# direkter Zugriff löst eine Kernel-Panik aus (2026-10-13 passiert).
# Ebenso NICHT: SysMMU DPU0–2 (0x1C10_0000…) und CMU_DISP (0x1C20_0000) – Lesen
# hängt das Gerät auf (2026-10-13).
# Jeder Block wird vor dem Lesen angekündigt und danach per fsync gesichert:
# hängt das Gerät, zeigt die letzte „# BEGIN“-Zeile ohne „# END“ den Schuldigen.
import mmap
import os
import sys

PAGE = 4096

# (Name, Basis, [(von, bis), ...])  bis exklusiv
REGIONS = [
    ("DECON0", 0x1C300000, [(0x0000, 0x0350), (0x0800, 0x0B50)]),
    ("DECON1", 0x1C301000, [(0x0000, 0x0080)]),
    ("DECON2", 0x1C302000, [(0x0000, 0x0080)]),
    ("DECON_WIN", 0x1C310000, [(0x1000 * i, 0x1000 * i + 0x24) for i in range(6)]),
    ("DECON0_WINCON", 0x1C330000, [(0x1000 * i, 0x1000 * i + 0x10) for i in range(6)]),
    ("DECON_SUB", 0x1C320000, [(0x0000, 0x00A0), (0x1000, 0x10A0), (0x8000, 0x8040), (0x9000, 0x9040)]),
    ("DSIM0", 0x1C2C0000, [(0x000, 0x058), (0x064, 0x120)]),
    ("DSIM1", 0x1C2D0000, [(0x000, 0x058), (0x064, 0x120)]),
    ("DCPHY", 0x1C2E0000, [(0x000, 0x800)]),
]
for n in range(6):
    REGIONS.append((f"DPU_DMA_L{n}", 0x1C0B0000 + 0x1000 * n,
                    [(0x000, 0x080), (0x100, 0x150), (0x200, 0x208), (0x300, 0x324),
                     (0x400, 0x480), (0x730, 0x744), (0xF00, 0xF18)]))
    REGIONS.append((f"DPP_L{n}", 0x1C0D0000 + 0x1000 * n, [(0x000, 0x200)]))
# zuletzt: Blöcke, deren Zugriffsschutz am wenigsten sicher ist
REGIONS += [
    ("CMU_DPU", 0x1C000000, [(0x0600, 0x0610), (0x0800, 0x0810), (0x2000, 0x2100)]),
    ("SYSREG_DISP", 0x1C220000, [(0x0000, 0x0010), (0x0100, 0x0110), (0x1000, 0x1010)]),
    ("SYSREG_DPU", 0x1C020000, [(0x0100, 0x0110)]),
    ("DISP_SS", 0x1C221000, [(0x00, 0x10)]),
]


def dump(fd, out, name, base, ranges):
    for start, end in ranges:
        addr = base + start
        pbase = addr & ~(PAGE - 1)
        length = ((base + end - pbase) + PAGE - 1) & ~(PAGE - 1)
        mm = mmap.mmap(fd, length, mmap.MAP_SHARED, mmap.PROT_READ, offset=pbase)
        words = memoryview(mm).cast("I")  # 32-Bit-Zugriffe
        for off in range(start, end, 4):
            val = words[(base + off - pbase) // 4]
            out.write(f"{name:14s} 0x{base + off:08X} +0x{off:04X} = 0x{val:08X}\n")
        words.release()
        mm.close()


def sync(out):
    out.flush()
    os.fsync(out.fileno())


def main():
    path, only = sys.argv[1], set(sys.argv[2:])
    fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
    with open(path, "a") as out:
        for name, base, ranges in REGIONS:
            if only and name not in only:
                continue
            print(f"# {name}", file=sys.stderr, flush=True)
            out.write(f"# BEGIN {name}\n")
            sync(out)
            dump(fd, out, name, base, ranges)
            out.write(f"# END {name}\n")
            sync(out)
    os.close(fd)


if __name__ == "__main__":
    main()
