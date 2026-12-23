#!/usr/bin/env python3
# Liest ausgewählte CMU_TOP-Register (0x1e080000, immer an; nur Adressen aus clk-gs101.c), nur lesend.
import mmap, os, struct
R = [("PLL_CON0_SHARED0",0x100),("PLL_CON3_SHARED0",0x10c),("PLL_CON0_SHARED1",0x140),("PLL_CON3_SHARED1",0x14c),
     ("PLL_CON0_SHARED2",0x180),("PLL_CON3_SHARED2",0x18c),("PLL_CON0_SHARED3",0x1c0),("PLL_CON3_SHARED3",0x1cc),
     ("CONTROLLER_OPTION",0x800),
     ("MUX_CSIS_BUS",0x104c),("DIV_CSIS_BUS",0x1844),("GAT_CSIS_BUS",0x206c),
     ("MUX_DISP_BUS",0x1050),("DIV_DISP_BUS",0x1848),("GAT_DISP_BUS",0x2070),
     ("MUX_DPU_BUS",0x1058),("DIV_DPU_BUS",0x1850),("GAT_DPU_BUS",0x2078),
     ("MUX_PDP_BUS",0x10d4),("DIV_PDP_BUS",0x18cc),("GAT_PDP_BUS",0x20f0),
     ("DIV_SH0_DIV2",0x1900),("DIV_SH0_DIV3",0x1904),("DIV_SH0_DIV4",0x1908),("DIV_SH0_DIV5",0x190c),
     ("DIV_SH1_DIV2",0x1910),("DIV_SH1_DIV3",0x1914),("DIV_SH1_DIV4",0x1918),("DIV_SH2_DIV2",0x191c),("DIV_SH3_DIV2",0x1920)]
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
for name, off in R:
    m = mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x1e080000 + (off & ~0xfff))
    print(f"{name:18s} +0x{off:04x} = 0x{struct.unpack_from('<I', m, off & 0xfff)[0]:08x}"); m.close()
