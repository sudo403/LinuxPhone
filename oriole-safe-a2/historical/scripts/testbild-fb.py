#!/usr/bin/env python3
# Farbtestbild für /dev/fb0 (fbdev-Emulation von gs101-drm, XRGB8888):
# von oben Rot, Grün, Blau, Weiß, Schwarz, Grau. Das vierte Byte ist
# absichtlich 0: Wertet die Hardware es als Alpha, wird das Bild schwarz
# statt farbig – genau das soll der Formattest erkennen (Aufgabe 5).
stride = int(open('/sys/class/graphics/fb0/stride').read())
w, h = (int(x) for x in open('/sys/class/graphics/fb0/virtual_size').read().split(','))
h = min(h, 2400)
bands = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255), (0, 0, 0), (128, 128, 128)]
out = bytearray()
for y in range(h):
    r, g, b = bands[min(y * len(bands) // h, len(bands) - 1)]
    line = bytes((b, g, r, 0)) * w
    out += line + bytes(stride - len(line))
with open('/dev/fb0', 'wb') as f:
    f.write(out)
