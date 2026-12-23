# AoC-Spike Stufe 1 (Wegwerf): CS35L41-Register über spidev nur lesen.
# Aufruf: python3 spi-cs35l41.py /dev/spidevB.C [reg ...]  (Standard: DEVID 0x0, REVID 0x4)
# Protokoll wie Mainline cs35l41_regmap_spi: 32-Bit-Adresse (Lese-Bit 0x80 im ersten Byte),
# 16 Füllbits, 32-Bit-Wert, alles big-endian; Modus 0, 1 MHz.
import ctypes, fcntl, os, struct, sys

SPI_IOC_MESSAGE_1 = 0x40206b00  # _IOW('k', 0, struct spi_ioc_transfer[1]), 32 Byte

def lesen(fd, reg):
    tx = bytes([0x80 | ((reg >> 24) & 0x7f), (reg >> 16) & 0xff, (reg >> 8) & 0xff, reg & 0xff]) + bytes(6)
    txb = ctypes.create_string_buffer(tx, len(tx))
    rxb = ctypes.create_string_buffer(len(tx))
    xfer = struct.pack('<QQIIHBBBBBB', ctypes.addressof(txb), ctypes.addressof(rxb), len(tx),
                       1000000, 0, 8, 0, 0, 0, 0, 0)
    fcntl.ioctl(fd, SPI_IOC_MESSAGE_1, xfer)
    return int.from_bytes(rxb.raw[6:10], 'big'), rxb.raw.hex()

geraet = sys.argv[1]
regs = [int(r, 0) for r in sys.argv[2:]] or [0x0, 0x4]
fd = os.open(geraet, os.O_RDWR)
for r in regs:
    wert, roh = lesen(fd, r)
    print(f'{geraet} reg 0x{r:08x} = 0x{wert:08x}  (roh {roh})')
os.close(fd)
