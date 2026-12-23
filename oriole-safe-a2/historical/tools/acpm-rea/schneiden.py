#!/usr/bin/env python3
# Schneidet die ACPM-Firmware aus dem Bootloader-Abbild (FBPK, Teil bl2):
# SRAM-Offset 0 = Dateioffset 0x2f800, Länge 0x40000.
# Aufruf: schneiden.py stock/oriole-cp3a.261005.002.a1/bootloader-oriole-slider-17.0-15681480.img quellen/acpm-fw/acpm-sram.bin
import sys
d = open(sys.argv[1], "rb").read()
fw = d[0x2F800:0x2F800 + 0x40000]
assert fw[0x24920:0x2492B] == b"FLEXPMU_DBG", "anderes Bootloader-Abbild? Offset prüfen"
open(sys.argv[2], "wb").write(fw)
print(len(fw), "Byte geschrieben")
