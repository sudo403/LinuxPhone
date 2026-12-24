#pragma once
// A bounded list of solid spans, vertical gradients and A8 glyphs.
// Numeric values only, never a pointer or a system resource identifier.
#define UI_W 1080
#define UI_H 2400
#define UI_MAX 24576
#define UI_ATLAS (1024 * 1024)
struct piece {
  int x, y, w, h;
  unsigned color;
  int mask, origin; // -1 solid, -2 plot gradient, >=0 glyph byte offset
};
struct layer {
  _Atomic int request, done;
  int count;
  struct piece pieces[UI_MAX];
  unsigned char atlas[UI_ATLAS];
  unsigned pixels[UI_H][UI_W];
};
