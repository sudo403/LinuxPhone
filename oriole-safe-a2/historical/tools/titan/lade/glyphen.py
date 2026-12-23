#!/usr/bin/env python3
"""Erzeugt glyphen.h für ladeanzeige.c: Zeichen der Ladeanzeige (wie oriole-charging-mode: cairo, Schrift „sans“ =
Noto Sans, 110 px für die Prozentzahl, 46 px für die Textzeile) als 8-Bit-Alpha. Einmal ausführen, Ergebnis einchecken."""
import math
import cairo

ZEICHEN = "0123456789% –"
ZEILE = "Phone is starting …"


def rendern(text, groesse):
    s = cairo.ImageSurface(cairo.FORMAT_A8, 4, 4)
    c = cairo.Context(s)
    c.select_font_face("sans")
    c.set_font_size(groesse)
    xb, yb, w, h, xa, _ = c.text_extents(text)
    ox, oy = math.floor(xb) - 1, math.floor(yb) - 1
    W, H = max(1, math.ceil(xb + w) - ox + 2), max(1, math.ceil(yb + h) - oy + 2)
    s = cairo.ImageSurface(cairo.FORMAT_A8, W, H)
    c = cairo.Context(s)
    c.select_font_face("sans")
    c.set_font_size(groesse)
    c.move_to(-ox, -oy)
    c.show_text(text)
    s.flush()
    d, st = bytes(s.get_data()), s.get_stride()
    pix = b"".join(d[i * st:i * st + W] for i in range(H))
    return dict(ox=ox, oy=oy, w=W, h=H, xb=xb, bw=w, adv=xa, pix=pix)


def c_array(name, b):
    zeilen = [", ".join(str(x) for x in b[i:i + 24]) for i in range(0, len(b), 24)]
    return "static const unsigned char %s[%d] = {\n\t%s\n};\n" % (name, len(b), ",\n\t".join(zeilen))


out = ["/* erzeugt von glyphen.py – nicht von Hand ändern */\n",
       "struct glyph { unsigned cp; int ox, oy, w, h; double xb, bw, adv; const unsigned char *pix; };\n"]
eintraege = []
for i, z in enumerate(ZEICHEN):
    g = rendern(z, 110)
    out.append(c_array("g%d" % i, g["pix"]))
    eintraege.append("\t{ 0x%x, %d, %d, %d, %d, %.4f, %.4f, %.4f, g%d }," % (
        ord(z), g["ox"], g["oy"], g["w"], g["h"], g["xb"], g["bw"], g["adv"], i))
out.append("static const struct glyph glyphen[] = {\n%s\n};\n" % "\n".join(eintraege))
g = rendern(ZEILE, 46)
out.append(c_array("zeile_pix", g["pix"]))
out.append("static const struct glyph zeile = { 0, %d, %d, %d, %d, %.4f, %.4f, %.4f, zeile_pix };\n" % (
    g["ox"], g["oy"], g["w"], g["h"], g["xb"], g["bw"], g["adv"]))
open("glyphen.h", "w").write("".join(out))
print("glyphen.h:", len(ZEICHEN), "Zeichen + Zeile")
