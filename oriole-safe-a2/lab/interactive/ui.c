// SPDX-License-Identifier: GPL-2.0-only
#include "atlas.h"
#include "backend.h"
#include "live31.h"
#include <dirent.h>
#include <linux/input.h>
#include <stdarg.h>
#define W 1080
#define H 2400
#define BG 0x090f15
#define CARD 0x121e28
#define DIM 0x9bb3c2
#define FG 0xf1f8fa
#define CY 0x60e6d2
#define SKY 0x70bcff
#define PLUM 0xb8a1ff
#define GOLD 0xffc179
#define EDGE 0x223541
static unsigned canvas[H][W], ink[H][W];
static const char *titles[] = {
    "Nura",           "Система",       "Сенсор",       "Питание",
    "Графика",        "USB",           "Журналы",      "Оборудование",
    "Настройки",      "Возврат",       "Панель NI-03.4.1", "Проверка GPU",
    "Сравнение",      "Поток энергии", "Модель АКБ",   "Температуры",
    "Быстродействие", "Драйверы",      "Экран"};
static const unsigned tint[] = {CY,   SKY,  CY,  GOLD, PLUM, SKY, CY,
                                PLUM, GOLD, RED, CY,   PLUM, SKY, GOLD,
                                GOLD, CY,   SKY, CY,   PLUM};
static struct ui {
  int app, focus, highlight, dim, still, slow, filter, paused, skip, offset,
      edges;
  unsigned paused_at;
  int x, y, down, owner, multi, count;
  uint64_t press, confirm, time, sample, lastshot;
  struct point prev[SLOTS], last;
  int cpu[60], bat[60], heat[60], watts[60], samples;
  uint64_t active_at, entered;
  int prev_app;
} u = {.last = {.id = -1, .p = NA, .z = NA}};
#include "client.h"
#include "record.h"
static unsigned mix(unsigned a, unsigned b, unsigned k) {
  unsigned j = 256 - k;
  return ((((a & 0xff00ff) * j + (b & 0xff00ff) * k) >> 8) & 0xff00ff) |
         ((((a & 0xff00) * j + (b & 0xff00) * k) >> 8) & 0xff00);
}
static int clamp(int v, int a, int b) { return v < a ? a : v > b ? b : v; }
static void span(int x, int y, int w, unsigned c) {
  if (y < 0 || y >= H)
    return;
  int end = clamp(x + w, 0, W);
  int left = clamp(x, 0, W);
  piece02(left, y, end - left, 1, c, -1, 0);
  for (int i = clamp(x, 0, W); i < end; i++)
    canvas[y][i] = c;
}
static void rect(int x, int y, int w, int h, int r, unsigned c) {
  r = clamp(r, 0, (w < h ? w : h) / 2);
  int cut = r;
  for (int i = 0; i < h; i++) {
    int d = i < r ? r - i - 1 : i >= h - r ? i - h + r : 0;
    if (!d)
      cut = 0;
    else {
      while (cut > 0 && (r - cut + 1) * (r - cut + 1) + d * d <= r * r)
        cut--;
      while ((r - cut) * (r - cut) + d * d > r * r)
        cut++;
    }
    span(x + cut, y + i, w - 2 * cut, c);
  }
}
static void dot(int x, int y, int r, unsigned c) {
  rect(x - r, y - r, 2 * r, 2 * r, r, c);
}
static void line(int x, int y, int a, int b, int r, unsigned c) {
  int n = abs(x - a) + abs(y - b);
  if (!n)
    dot(x, y, r, c);
  for (int i = 0; i < n; i++)
    dot(x + (a - x) * i / n, y + (b - y) * i / n, r, c);
}
static const struct glyph *next(const char **p, int sz) {
  const unsigned char *v = (const unsigned char *)*p;
  int c = *v++;
  if (c > 127) {
    int n = c < 224 ? 1 : c < 240 ? 2 : 3;
    c &= 127 >> (n + 1);
    while (n--) {
      if ((*v & 192) != 128) {
        c = '?';
        break;
      }
      c = c * 64 + (*v++ & 63);
    }
  }
  *p = (const char *)v;
  if (c >= 32 && c <= 126 && sz < 4)
    return glyphs[sz] + c - 32;
  for (const struct glyph *g = glyphs[sz]; g->ch; g++)
    if (g->ch == c)
      return g;
  return glyphs[sz];
}
// Negative width right-aligns at x. UTF-8 is always clipped within the field.
static void txt(int x, int base, int width, int sz, unsigned col,
                const char *fmt, ...) __attribute__((format(printf, 6, 7)));
static void txt(int x, int base, int width, int sz, unsigned col,
                const char *fmt, ...) {
  char str[384];
  va_list va;
  va_start(va, fmt);
  vsnprintf(str, sizeof str, fmt, va);
  va_end(va);
  const char *p = str;
  int len = 0;
  while (*p)
    len += next(&p, sz)->adv;
  if (width < 0) {
    x -= len < -width ? len : -width;
    width = -width;
  }
  int end = x + width;
  p = str;
  while (*p) {
    const struct glyph *g = next(&p, sz);
    if (x + g->adv > end)
      break;
    piece02(x + g->x, base + g->y, g->w, g->h, col, g->off, 0);
    for (int j = 0; j < g->h; j++)
      for (int i = 0; i < g->w; i++) {
        int a = x + g->x + i, b = base + g->y + j;
        if ((unsigned)a < W && (unsigned)b < H) {
          unsigned k = atlas[g->off + j * g->w + i];
          if (k)
            canvas[b][a] = mix(canvas[b][a], col, k + 1);
        }
      }
    x += g->adv;
  }
}
static void center(int y, int sz, unsigned c, const char *s) {
  const char *p = s;
  int w = 0;
  while (*p)
    w += next(&p, sz)->adv;
  txt((W - w) / 2, y, W, sz, c, "%s", s);
}
static void icon(int i, int x, int y, unsigned c) {
#define L(a, b, d, e) line(x + (a), y + (b), x + (d), y + (e), 4, c)
  switch (i) {
  case 0:
    for (int j = 0; j < 3; j++) {
      int h = j * 18 - 13;
      L(-35, h + 13, -12, h - 12);
      L(-12, h - 12, 10, h + 1);
      L(10, h + 1, 34, h - 21);
    }
    break;
  case 1:
    for (int j = -20; j < 30; j += 20) {
      L(j, -33, j, -23);
      L(j, 23, j, 33);
      L(-33, j, -23, j);
      L(23, j, 33, j);
    }
    rect(x - 26, y - 26, 52, 52, 10, c);
    rect(x - 18, y - 18, 36, 36, 5, CARD);
    rect(x - 8, y - 8, 16, 16, 3, c);
    break;
  case 2:
    dot(x - 5, y - 7, 28, c);
    dot(x - 5, y - 7, 21, CARD);
    dot(x - 5, y - 7, 10, c);
    L(-5, -7, 11, 24);
    L(11, 24, 30, 28);
    break;
  case 3:
    L(6, -34, -24, 5);
    L(-24, 5, 4, 5);
    L(4, 5, -7, 34);
    L(-7, 34, 24, -6);
    L(24, -6, -3, -6);
    L(-3, -6, 6, -34);
    break;
  case 4:
    L(-30, -15, 0, -32);
    L(0, -32, 30, -15);
    L(-30, -15, 0, 1);
    L(30, -15, 0, 1);
    L(-30, -15, -30, 16);
    L(30, -15, 30, 16);
    L(0, 1, 0, 34);
    L(-30, 16, 0, 34);
    L(30, 16, 0, 34);
    break;
  case 5:
    L(0, -31, 0, 27);
    L(-9, -22, 0, -32);
    L(0, -32, 9, -22);
    L(0, 14, -23, -3);
    L(-23, -3, -23, -14);
    dot(x - 23, y - 14, 7, c);
    L(0, 7, 22, -7);
    L(22, -7, 22, -17);
    rect(x + 16, y - 22, 13, 13, 1, c);
    dot(x, y + 27, 9, c);
    break;
  case 6:
    L(-29, -20, -8, 0);
    L(-8, 0, -29, 20);
    L(1, 20, 29, 20);
    break;
  case 7:
    for (int a = -1; a <= 1; a += 2)
      for (int b = -1; b <= 1; b += 2)
        rect(x + 17 * a - 13, y + 17 * b - 13, 26, 26, 7, c);
    break;
  case 8:
    for (int a = -1; a <= 1; a++) {
      int h = a * 23;
      L(-31, h, 31, h);
      dot(x + (a ? 13 : -12), y + h, 10, c);
      dot(x + (a ? 13 : -12), y + h, 4, CARD);
    }
    break;
  case 9:
    dot(x, y, 31, c);
    dot(x, y, 24, CARD);
    rect(x - 12, y - 36, 24, 24, 0, CARD);
    L(0, -33, 0, 0);
    break;
  }
#undef L
}
static int average(struct live *l) {
  int n = 0, sum = 0;
  for (int i = 0; i < 8; i++) {
    int a = l->load[i];
    if (a >= 0 && a <= 100) {
      n++;
      sum += a;
    }
  }
  return n ? sum / n : NA;
}
static void history(struct live *l) {
  if (u.time < u.sample)
    return;
  u.sample = u.time + (u.slow ? 3 : 1) * SEC;
  int *lists[] = {u.cpu, u.bat, u.heat, u.watts};
  int v[] = {average(l), l->battery, l->temp, l->p.mw};
  for (int i = 0; i < 4; i++) {
    memmove(lists[i], lists[i] + 1, 59 * sizeof(int));
    lists[i][59] = v[i];
  }
  if (u.samples < 60)
    u.samples++;
}
static void plot(int y, int h, int *a, unsigned c, int min, int max) {
  for (int j = 0; j < 4; j++)
    span(94, y + j * h / 3, 892, EDGE);
  int last = -1;
  for (int i = 60 - u.samples; i < 60; i++) {
    if (a[i] == NA) {
      last = -1;
      continue;
    }
    int x = 98 + i * 15,
        b = y + h - (clamp(a[i], min, max) - min) * h / (max - min);
    if (last >= 0) {
      for (int k = 0; k < 15; k++) {
        int top = last + (b - last) * k / 15;
        piece02(x - 15 + k, top, 1, y + h - top, c, -2, y);
        for (int z = top; z < y + h; z++)
          canvas[z][x - 15 + k] =
              mix(canvas[z][x - 15 + k], c, 55 * (y + h - z) / h);
      }
      line(x - 15, last, x, b, 4, c);
    }
    if (i == 59) {
      dot(x, b, 14, mix(CARD, c, 90));
      dot(x, b, 8, c);
    }
    last = b;
  }
}
static const char *val(int n, const char *suffix) {
  static char b[32][40];
  static unsigned idx;
  char *p = b[idx++ % 32];
  if (n == NA)
    return "N/A";
  snprintf(p, 40, "%d%s", n, suffix);
  return p;
}
static const char *temp(int n) {
  static char b[16][40];
  static unsigned idx;
  char *p = b[idx++ % 16];
  if (n == NA)
    return "N/A";
  snprintf(p, 40, "%.1f °C", n / 10.0);
  return p;
}
static void row(int y, const char *name, const char *value, unsigned c) {
  txt(96, y, 510, 1, DIM, "%s", name);
  txt(984, y, -400, 1, c, "%s", value);
}
static void card(int y, int h) { rect(54, y, 972, h, 44, CARD); }
static void focus(int id, int x, int y, int w, int h, unsigned c) {
  int sel = (u.highlight && id == u.focus) ||
            (u.down && u.x >= x && u.y >= y && u.x < x + w && u.y < y + h);
  rect(x, y, w, h, 38, sel ? c : CARD);
  if (sel)
    rect(x + 5, y + 5, w - 10, h - 10, 34, CARD);
}
static int actions(void) {
  return u.app == 0 || u.app == 10 ? 9
         : u.app == 11             ? 5
         : u.app == 12             ? 5
         : u.app == 18             ? 3
         : u.app == 8              ? 5
         : u.app == 9              ? 2
         : u.app == 6              ? 5
         : u.app == 2              ? 2
                                   : 1;
}
static void go(int a) {
  if (a != u.app) {
    if (lab.cmd != PLAY_GLES || a == 8 || a == 9 || a == 12)
      cancel02();
    u.entered = u.time;
    u.prev_app = u.app;
  }
  u.app = a;
  u.focus = 0;
  u.highlight = 0;
  u.down = 0;
  u.offset = 0;
  u.confirm = a == 9 ? u.time : 0;
}
static void act(struct live *l, int id) {
  if (!u.app) {
    if (id == 0)
      go(10);
    else if (id > 0 && id <= 8)
      go(id);
    return;
  }
  if (id == actions() - 1 && u.app != 9) {
    go(u.app > 10 ? 10 : 0);
    return;
  }
  switch (u.app) {
  case 10:
    go(11 + id);
    break;
  case 11:
    if (id == 0) {
      if (lab.pid)
        cancel02();
      else
        launch(l, CHECK_G78);
    }
    if (id == 1 && !lab.pid && l->g.verified) {
      l->g.mode = (l->g.mode + 1) % 3;
      emit02(&l->g.log, "GPU mode=%d", l->g.mode);
    }
    if (id == 2)
      go(12);
    if (id == 3 && !lab.pid && l->g.mode && l->g.verified) {
      launch(l, PLAY_GLES);
      if (lab.pid)
        go(10);
    }
    break;
  case 12:
    if (id == 2)
      cancel02();
    else if (id == 3 && !lab.pid)
      l->g.target = l->g.target == 60 ? 30 : 60;
    else if (!lab.pid) {
      int cmd = id == 0 ? RUN_CPU : RUN_GLES;
      if (cmd == RUN_GLES && l->g.mode == 2 && !permitted(l, cmd))
        cmd = RUN_CPU;
      launch(l, cmd);
    }
    break;
  case 18:
    if (id == 0)
      u.dim = (u.dim + 1) % 3;
    else
      u.still ^= 1;
    break;
  case 2:
    memset(ink, 0, sizeof ink);
    u.edges = 0;
    break;
  case 6:
    if (id == 0) {
      u.paused ^= 1;
      u.paused_at = 0;
      u.skip = 0;
    } else if (id == 1) {
      u.filter = (u.filter + 1) % 3;
      u.skip = 0;
    } else {
      u.paused = 1;
      u.skip = clamp(u.skip + (id == 2 ? 8 : -8), 0, 2000);
    }
    break;
  case 8:
    if (!id)
      u.dim = (u.dim + 1) % 3;
    else if (id == 1)
      u.still ^= 1;
    else if (id == 2)
      u.slow ^= 1;
    else
      go(9);
    break;
  case 9:
    if (!id)
      go(8);
    else if (u.time >= u.confirm + SEC && u.time < u.confirm + 15 * SEC)
      request(l, CONFIRM);
    break;
  default:
    break;
  }
}
static int hit(int x, int y) {
  if (x < 54 || x > 1026)
    return -1;
  if (u.app != 9 && u.app && y >= 2130 && y <= 2330)
    return actions() - 1;
  if (!u.app && y >= 960 && y < 2120 && (y - 960) % 290 < 258 &&
      (x < 526 || x >= 554))
    return 1 + (y - 960) / 290 * 2 + (x >= 554);
  if (!u.app && y >= 2140 && y < 2335)
    return 0;
  if (u.app == 10 && y >= 360 && y < 360 + 8 * 207 && (y - 360) % 207 < 178)
    return (y - 360) / 207;
  if ((u.app == 11 || u.app == 12) && y >= 1530 && y < 2070 &&
      (y - 1530) % 180 < 155) {
    int r = (y - 1530) / 180;
    if (u.app == 11)
      return r == 2 ? (x < 524 ? 2 : x >= 556 ? 3 : -1) : r;
    return r ? r + 1 : x < 524 ? 0 : x >= 556 ? 1 : -1;
  }
  if (u.app == 18 && y >= 1510 && y < 1682)
    return 0;
  if (u.app == 18 && y >= 1750 && y < 1922)
    return 1;
  if (u.app == 2 && y >= 1870 && y < 2070)
    return 0;
  if (u.app == 6 && y >= 340 && y < 492)
    return x < 540 ? 0 : 1;
  if (u.app == 6 && y >= 1890 && y < 2070)
    return x < 540 ? 2 : 3;
  if (u.app == 8 && y >= 358 && y < 1078)
    return (y - 358) / 240;
  if (u.app == 8 && y >= 1610 && y < 1820)
    return 3;
  if (u.app == 9 && y >= 1350 && y < 1550)
    return 0;
  if (u.app == 9 && y >= 1680 && y < 1880)
    return 1;
  return -1;
}
static void stroke(struct point p, struct point q, int i) {
  unsigned c = tint[1 + i % 8];
  if (p.x < 42)
    u.edges |= 1;
  if (p.x >= 1038)
    u.edges |= 2;
  if (p.y < 60)
    u.edges |= 4;
  if (p.y >= 2340)
    u.edges |= 8;
  if (p.id != q.id)
    q = p;
  int n = 1 + abs(p.x - q.x) + abs(p.y - q.y);
  for (int j = 0; j <= n; j += 3) {
    int x = q.x + (p.x - q.x) * j / n, y = q.y + (p.y - q.y) * j / n;
    for (int b = -8; b <= 8; b++)
      for (int a = -8; a <= 8; a++)
        if (a * a + b * b <= 64 && (unsigned)(x + a) < W &&
            (unsigned)(y + b) < H)
          ink[y + b][x + a] = c;
  }
}
static void handle(struct live *l, const struct event *e) {
  u.active_at = u.time;
  if (e->cancel) {
    u.down = u.count = 0;
    u.multi = 1;
    for (int i = 0; i < SLOTS; i++)
      u.prev[i].id = -1;
    return;
  }
  if (e->key) {
    u.down = 0;
    u.multi = 1;
    if (e->key == KEY_POWER || e->key == KEY_ENTER || e->key == KEY_SPACE) {
      if (u.highlight)
        act(l, u.focus);
      else if (u.app)
        go(0);
      else
        u.highlight = 1;
    } else if (e->key == KEY_ESC || e->key == KEY_BACK)
      go(u.app > 10 ? 10 : 0);
    else {
      int n = actions(), dir = (e->key == KEY_VOLUMEUP || e->key == KEY_UP ||
                                e->key == KEY_LEFT)
                                   ? -1
                                   : 1;
      u.focus = u.highlight ? (u.focus + n + dir) % n : (dir > 0 ? 0 : n - 1);
      u.highlight = 1;
    }
    return;
  }
  int count = 0;
  struct point p = {0};
  for (int i = 0; i < SLOTS; i++) {
    p = e->pts[i];
    if (p.id >= 0) {
      count++;
      u.last = p;
      if (u.app == 2)
        stroke(p, u.prev[i], i);
    }
    u.prev[i] = p;
  }
  p = u.last;
  if (count > 1) {
    u.down = 0;
    u.multi = 1;
  }
  if (count == 1 && !u.count) {
    u.down = 1;
    u.owner = p.id;
    u.x = p.x;
    u.y = p.y;
    u.press = e->t;
    u.multi = 0;
    u.highlight = 0;
  }
  if (count == 1 && u.owner != p.id)
    u.down = 0;
  if (!count && u.down && !u.multi) {
    int dx = p.x - u.x, dy = p.y - u.y, id = hit(u.x, u.y);
    if (abs(dx) < 42 && abs(dy) < 42 && id >= 0 && id == hit(p.x, p.y)) {
      if (e->t - u.press < 700000000)
        act(l, id);
      else if (u.app != 9) {
        u.highlight = 1;
        u.focus = id;
      }
    } else if (u.app == 6 && abs(dy) > 65) {
      u.paused = 1;
      u.skip = clamp(u.skip + dy / 52, 0, 2000);
    } else if (u.app == 1 && abs(dy) > 65) {
      u.offset = clamp(u.offset - dy / 60, 0, 4096);
    } else if (u.app && u.app != 2 && dx > 245 && abs(dy) < 180)
      go(0);
    u.down = 0;
  }
  u.count = count;
}

static void button(int id, int x, int y, int w, int h, const char *label,
                   unsigned c) {
  focus(id, x, y, w, h, c);
  txt(x + 44, y + h / 2 + 14, w - 70, 2, c, "%s", label);
}
static void home(struct shared *s, const char *clock) {
  struct live *l = &s->l;
  icon(0, 97, 211, CY);
  txt(165, 235, 440, 3, FG, "Nura");
  txt(1020, 226, -460, 1, DIM, "Interactive   /   NI-03.4.1");
  for (int i = 0; i < 550; i++) {
    int d = i < 54 ? 54 - i : i >= 496 ? i - 495 : 0, k = 0;
    while ((54 - k) * (54 - k) + d * d > 54 * 54)
      k++;
    span(54 + k, 325 + i, 972 - 2 * k, mix(0x163b40, 0x10212c, i * 256 / 550));
  }
  txt(96, 507, 670, 5, FG, "%s", clock);
  txt(982, 425, -350, 1, CY, "Pixel 6");
  txt(982, 490, -370, 1, DIM, "GS101");
  txt(98, 612, 430, 1, DIM, "CPU   %s", val(average(l), " %"));
  txt(982, 612, -520, 1, DIM, "RAM   %s",
      l->total ? val((l->total - l->avail) / 1024, " МиБ") : "N/A");
  plot(666, 143, u.cpu, CY, 0, 100);
  const char *sub[] = {"Ядра и память", "Мультитач",   "Аккумулятор",
                       "Кадры и цвет",  "Диагностика", "События",
                       "Устройства",    "Параметры"};
  for (int i = 0; i < 8; i++) {
    int x = 54 + (i % 2) * 500, y = 960 + i / 2 * 290;
    focus(i + 1, x, y, 472, 258, tint[i + 1]);
    icon(i + 1, x + 72, y + 67, tint[i + 1]);
    txt(x + 37, y + 161, 414, i == 6 ? 1 : 2, FG, "%s", titles[i + 1]);
    txt(x + 37, y + 219, 410, 0, DIM, "%s", sub[i]);
  }
  button(0, 54, 2140, 972, 195, "Панель NI-03.4.1", CY);
  txt(973, 2250, -465, 0, DIM, "Питание  /  GPU   →");
}
static void system_view(struct live *l) {
  card(338, 340);
  row(416, "Google Pixel 6", "Tensor GS101", FG);
  row(486, "Nura RAM  NI-03.4.1", "Linux 7.3.10", FG);
  row(556, "В работе", val(u.time / SEC, " с"), CY);
  row(626, "Процессоры", val(sysconf(_SC_NPROCESSORS_ONLN), ""), FG);
  card(708, 735);
  txt(96, 790, 660, 2, FG, "Нагрузка CPU");
  txt(979, 790, -310, 2, SKY, "%s", val(average(l), " %"));
  plot(842, 166, u.cpu, SKY, 0, 100);
  for (int i = 0; i < 8; i++) {
    int x = 97 + i % 2 * 462, y = 1095 + i / 2 * 87, a = l->load[i];
    txt(x, y, 220, 0, DIM, "CPU%d   %s", i, val(a, "%"));
    txt(x + 412, y, -193, 0, FG, "%s", val(l->freq[i], " МГц"));
    rect(x, y + 17, 408, 10, 5, EDGE);
    rect(x, y + 17, clamp(a, 0, 100) * 4, 10, 5, SKY);
  }
  card(1470, 232);
  row(1541, "Занято (оценка)", val((l->total - l->avail) / 1024, " МиБ"), CY);
  row(1605, "Свободно", val(l->free / 1024, " МиБ"), FG);
  row(1669, "Всего", val(l->total / 1024, " МиБ"), FG);
  card(1730, 352);
  txt(96, 1805, 900, 2, FG, "Процессы   ·   сдвиг %d", u.offset);
  DIR *d = opendir("/proc");
  if (!d)
    return;
  struct dirent *e;
  int n = 0;
  while ((e = readdir(d)) && n < 4 + u.offset) {
    if (*e->d_name < '0' || *e->d_name > '9')
      continue;
    char path[320], b[80];
    snprintf(path, sizeof path, "/proc/%s/comm", e->d_name);
    FILE *f = fopen(path, "r");
    if (!f)
      continue;
    if (fgets(b, sizeof b, f) && n++ >= u.offset) {
      b[strcspn(b, "\n")] = 0;
      txt(96, 1815 + 56 * (n - u.offset), 880, 0, DIM, "%s     %s", e->d_name,
          b);
    }
    fclose(f);
  }
  closedir(d);
  if (u.offset >= n)
    u.offset = n > 4 ? n - 4 : 0;
}
static void touch_view(struct live *l) {
  card(334, 442);
  row(411, "FTS  /  слоты", l->touch ? val(l->touch, "") : "N/A", CY);
  row(479, "Касания   /   ID", u.last.id < 0 ? "N/A" : val(u.last.id, ""), FG);
  txt(508, 479, 145, 1, CY, "%d", u.count);
  txt(96, 553, 900, 1, FG, "RAW    %d, %d     →     %d, %d", u.last.rx,
      u.last.ry, u.last.x, u.last.y);
  txt(96, 626, 900, 1, DIM, "Нажим  %s     Размер  %s", val(u.last.p, ""),
      val(u.last.z, ""));
  txt(96, 700, 900, 1, DIM, "%d Гц    ·    X %d…%d    Y %d…%d", l->rate, l->x0,
      l->x1, l->y0, l->y1);
  card(805, 1017);
  for (int y = 862; y < 1790; y += 52)
    for (int x = 98; x < 1000; x += 52)
      dot(x, y, 3, 0x344959);
  if (!u.edges && !l->contacts)
    center(1331, 1, DIM, "Проведите пальцем до края");
  for (int y = 0; y < H; y++)
    for (int x = 0; x < W; x++)
      if (ink[y][x])
        canvas[y][x] = ink[y][x];
  for (int i = 0; i < SLOTS; i++)
    if (u.count && u.prev[i].id >= 0) {
      struct point p = u.prev[i];
      dot(p.x, p.y, 53, tint[i % 8 + 1]);
      txt(p.x - 29, p.y + 11, 88, 0, BG, "%d", p.id);
    }
  for (int i = 0; i < 4; i++)
    rect(61 + i * 246, 1835, 220, 12, 6, (u.edges >> i) & 1 ? CY : EDGE);
  button(0, 54, 1870, 972, 184, "Очистить поле", CY);
}
static void power_view(struct live *l) {
  card(338, 520);
  txt(94, 469, 490, 4, GOLD, "%s", val(l->battery, " %"));
  int st = l->charging;
  txt(984, 456, -490, 1, FG, "%s",
      st == 1   ? "Зарядка"
      : st == 2 ? "Заряжен"
      : st == 3 ? "Разряд"
      : st == 0 ? "Без зарядки"
                : "N/A");
  row(568, "Напряжение", val(l->mv, " мВ"), FG);
  row(642, "Ток батареи", val(l->ma, " мА"), FG);
  int mv = l->mv, ma = l->ma;
  row(716, "Мощность АКБ",
      mv == NA || ma == NA ? "N/A" : val(mv * ma / 1000, " мВт"), FG);
  row(790, "Вход MAX77759",
      l->online == 1   ? "USB"
      : l->online == 0 ? "Нет"
                       : "N/A",
      CY);
  card(891, 526);
  row(974, "Аккумулятор", temp(l->temp), GOLD);
  plot(1023, 114, u.heat, GOLD, 0, 500);
  row(1231, "Заряд", val(l->battery, " %"), CY);
  plot(1279, 86, u.bat, CY, 0, 100);
  card(1450, 453);
  txt(96, 1536, 900, 2, FG, "Термозоны ACPM");
  const char *zones[] = {"Big", "Mid", "Little", "GPU", "ISP", "TPU"};
  for (int i = 0; i < 6; i++) {
    int x = 96 + i % 2 * 468, y = 1638 + i / 2 * 89, v = l->zone[i];
    txt(x, y, 180, 1, DIM, "%s", zones[i]);
    txt(x + 410, y, -232, 1, CY, "%s", temp(v == NA ? NA : v / 100));
  }
  txt(62, 1994, 959, 0, l->limited ? GOLD : DIM, "%s",
      l->limited ? "Ограничение FPS · нагрев или нет данных"
                 : "Считывание показаний раз в секунду");
  txt(62, 2050, 959, 0, DIM, "N/A — нет достоверного значения в sysfs");
}
static void graphics(struct shared *s) {
  struct live *l = &s->l;
  card(340, 654);
  row(425, "Дисплей", "1080 × 2400", FG);
  row(500, "Режим по cmdline", "60 Гц", CY);
  row(575, "DRM  /  карты", val(s->drm_cards, ""), FG);
  row(650, "Mali-G78", l->gpu ? val(l->node, "  Panfrost") : "N/A", FG);
  row(725, "Рендеринг", "CPU  /  fbdev", CY);
  row(800, "Принятые кадры", val(l->frames, ""), FG);
  row(875, "Кадров в секунду", val(l->fps10 / 10, " FPS"), CY);
  row(950, "Кадр с выводом", val(l->cost, " мкс"), FG);
  card(1024, 760);
  for (int i = 0; i < 884; i++) {
    unsigned c = mix(PLUM, CY, i * 256 / 884);
    for (int y = 1084; y < 1184; y++)
      canvas[y][98 + i] = c;
  }
  int t = u.still ? 0 : (u.time / 6000000) % 1200;
  if (t > 600)
    t = 1200 - t;
  for (int i = 6; i >= 0; i--) {
    int x = 240 + t - i * 12, y = 1472 + i * 11;
    unsigned c = mix(PLUM, SKY, 40 * i);
    dot(x, y, 129, c);
    dot(x, y, 119, CARD);
  }
  dot(840 - t, 1466, 70, CY);
  const unsigned colors[] = {0xf05255, 0xfcac50, 0xf7eb61, 0x66db74,
                             0x55bfee, 0x535beb, 0xb068df, 0xffffff};
  for (int i = 0; i < 8; i++)
    rect(58 + i * 122, 1826, 106, 134, 20, colors[i]);
  txt(63, 2044, 972, 0, DIM, "Частота панели и ускорение GPU не измерены");
}
static const char *status(int v) {
  return v == 2 ? "Готово" : v == 1 ? "Ожидание" : v == 3 ? "Ошибка" : "N/A";
}
static void usb_view(struct shared *s) {
  const char *a[] = {"Контроллер",   "PHY",
                     "DWC3",         "UDC",
                     "ConfigFS",     "CDC ACM",
                     "Привязка UDC", "Кабель по UDC",
                     "Конфигурация", "Приём ноутбуком"};
  card(340, 1250);
  for (int i = 0; i < 10; i++) {
    int v = s->usb[i + 1];
    row(435 + i * 119, a[i], status(v),
        v == READY    ? CY
        : v == FAILED ? RED
                      : DIM);
  }
  card(1625, 298);
  row(1705, "В очередь", val(s->l.bytes / 1024, " КиБ"), FG);
  row(1795, "Ошибок USB", val(s->l.tx_errors, ""), FG);
  row(1880, "Последний errno", val(s->usb_error, ""), FG);
  txt(64, 2032, 960, 0, DIM, "Канал односторонний · подтверждения нет");
}

static void logs_view(struct shared *s) {
  button(0, 54, 340, 472, 152, u.paused ? "Продолжить" : "Пауза", CY);
  button(1, 554, 340, 472, 152,
         u.filter == 0   ? "Все уровни"
         : u.filter == 1 ? "До WARN"
                         : "До ERROR",
         GOLD);
  card(526, 1318);
  unsigned len = s->kmsg_len;
  if (u.paused) {
    if (!u.paused_at)
      u.paused_at = len + 1;
    len = u.paused_at - 1;
  }
  char *end = s->kmsg + len;
  int skip = u.skip, y = 1769;
  txt(90, 620, 890, 0, CY, "PID 1   #%u    GUI   %d кадров   рестарты %d",
      s->heartbeat, s->l.frames, s->l.respawns);
  while (end > s->kmsg && y >= 675) {
    char *p = end - 1;
    if (*p == '\n' && p > s->kmsg)
      p--;
    while (p > s->kmsg && p[-1] != '\n')
      p--;
    int n = end - p;
    end = p;
    if (n < 4 || *p < '0' || *p > '9')
      continue;
    int sev = (*p - '0') & 7;
    if ((u.filter == 1 && sev > 4) || (u.filter == 2 && sev > 3))
      continue;
    char *msg = memchr(p, ';', n);
    if (!msg || skip-- > 0)
      continue;
    txt(90, y, 895, 0,
        sev < 4    ? RED
        : sev == 4 ? GOLD
                   : FG,
        "%d   %.*s", sev, (int)(p + n - msg - 2), msg + 1);
    y -= 58;
  }
  if (skip > 0)
    u.skip -= skip;
  button(2, 54, 1890, 472, 170, "Раньше", SKY);
  button(3, 554, 1890, 472, 170, "Позже", SKY);
}
static int any(const char *path, const char *prefix) {
  DIR *d = opendir(path);
  if (!d)
    return 0;
  int n = 0;
  struct dirent *e;
  while ((e = readdir(d)))
    if (e->d_name[0] != '.' && !strncmp(e->d_name, prefix, strlen(prefix)))
      n++;
  closedir(d);
  return n;
}
static void hardware(struct shared *s) {
  struct live *l = &s->l;
  const char *items[] = {"CPU",       "GPU",   "Дисплей",        "Сенсор",
                         "Кнопки",    "USB",   "Аккумулятор",    "Wi-Fi",
                         "Bluetooth", "Аудио", "Видео / камеры", "Датчики",
                         "Шина I²C"};
  int state[] = {4,
                 l->gpu ? 3 : any("/sys/bus/platform/devices", "1c500000.gpu"),
                 s->screen == READY ? 3 : !!s->fb_driver,
                 l->contacts ? 4
                 : l->touch  ? 3
                             : 0,
                 l->keys ? 3 : 0,
                 s->usb[9] == READY   ? 3
                 : s->usb[3] == READY ? 2
                                      : !!s->usb[1],
                 l->battery != NA ? 3 : 0,
                 !!any("/sys/class/ieee80211", "phy"),
                 !!any("/sys/class/bluetooth", "hci"),
                 !!any("/sys/class/sound", "card"),
                 !!any("/sys/class/video4linux", "video"),
                 !!any("/sys/bus/iio/devices", "iio:device"),
                 !!any("/sys/bus/i2c/devices", "")};
  const char *state_label[] = {"Недоступно", "Обнаружено", "Есть драйвер",
                               "Инициализация OK", "Проверено"};
  card(338, 1510);
  for (int i = 0; i < 13; i++)
    row(430 + i * 110, items[i], state_label[state[i]],
        state[i] >= 3 ? CY
        : state[i]    ? SKY
                      : DIM);
  txt(64, 1956, 972, 0, DIM, "Проверено — есть фактические события");
  txt(64, 2017, 972, 0, DIM, "Узлы устройств не гарантируют работу");
}
static void settings(void) {
  const char *a[] = {"Яркость UI", "Анимации", "Статистика"};
  const char *b[] = {u.dim == 0   ? "100 %"
                     : u.dim == 1 ? "70 %"
                                  : "40 %",
                     u.still ? "Выкл" : "Вкл", u.slow ? "3 с" : "1 с"};
  for (int i = 0; i < 3; i++) {
    focus(i, 54, 358 + i * 240, 972, 214, CY);
    row(485 + i * 240, a[i], b[i], CY);
  }
  card(1120, 440);
  row(1216, "Язык", "Русский", FG);
  row(1316, "Сборка", "NI-03.4.1", FG);
  row(1416, "Хранение", "Только RAM", CY);
  row(1516, "Остановка", "Громкость ±", GOLD);
  button(3, 54, 1610, 972, 210, "Перезагрузить в Android", RED);
  txt(60, 1948, 960, 1, DIM, "Обе кнопки громкости вместе 3 с");
  txt(60, 2020, 960, 0, DIM, "Аварийный выход без подтверждения");
}
#include "panels.h"
static void paint(struct shared *s) {
  struct live *l = &s->l;
  history(l);
  for (int i = 0; i < H; i++)
    span(0, i, W, BG);
  char clock[16];
  time_t t = time(NULL);
  struct tm date = {0};
  gmtime_r(&t, &date);
  strftime(clock, sizeof clock, "%H:%M", &date);
  txt(64, 90, 430, 0, FG, "%s UTC", clock);
  txt(1016, 90, -426, 0, FG, "%s     %s", s->usb[9] == READY ? "USB" : "RAM",
      val(l->battery, " %"));
  txt(249, 90, 236, 0, l->g.eco ? CY : SKY, "%s %s",
      l->g.backend ? "GLES" : "CPU", l->g.eco ? "ECO" : "");
  txt(604, 90, 197, 0, l->limited ? GOLD : DIM, "%s", temp(l->temp));
  if (u.app == 9 && u.time > u.confirm + 15 * SEC)
    go(8);
  l->app = u.app;
  if (!u.app)
    home(s, clock);
  else {
    icon(u.app >= 10 ? 4 : u.app, 103, 226, tint[u.app]);
    txt(176, 250, 850, 3, FG, "%s", titles[u.app]);
    switch (u.app) {
    default:
      view02(s);
      break;
    case 1:
      system_view(l);
      break;
    case 2:
      touch_view(l);
      break;
    case 3:
      power_view(l);
      break;
    case 4:
      graphics(s);
      break;
    case 5:
      usb_view(s);
      break;
    case 6:
      logs_view(s);
      break;
    case 7:
      hardware(s);
      break;
    case 8:
      settings();
      break;
    case 9:
      card(471, 763);
      icon(9, 540, 665, RED);
      center(848, 3, FG, "Вернуться в Android?");
      center(990, 1, DIM, "Рисунок и настройки исчезнут.");
      center(1060, 1, DIM, "Журналы останутся на ноутбуке.");
      button(0, 54, 1350, 972, 200, "Остаться в Nura", CY);
      button(1, 54, 1680, 972, 200, "Подтвердить возврат",
             u.time >= u.confirm + SEC ? RED : DIM);
      break;
    }
    if (u.app != 9) {
      button(actions() - 1, 54, 2130, 972, 200,
             u.app > 10 ? "←   Панель" : "←   Домой", CY);
      txt(976, 2247, -565, 0, l->limited ? GOLD : DIM, "%s",
          l->limited ? "Щадящий режим" : "Nura    /    RAM");
    }
  }
  rect(390, 2365, 300, 10, 5, DIM);
  if (u.dim)
    for (int y = 0; y < H; y++)
      for (int x = 0; x < W; x++)
        canvas[y][x] = mix(0, canvas[y][x], u.dim == 1 ? 179 : 102);
}
static int hide31;
static int cover31(struct shared*s){
 return s->latest31&&!u.app&&(!hide31||(s->fault31&&hide31==1));
}
static void panel31(struct shared*s){
 unsigned n=s->fault31?s->fault31:s->latest31;
 struct event31*e=&s->events31[n-1];
 int failed=!!s->fault31,p=e->stage;
 unsigned accent=failed?RED:p==COOL31?GOLD:CY;
 char b[112];
 rect(0,160,W,2210,0,BG);
 center(265,2,accent,"Nura Live   /   NI-03.4.1");
 center(430,2,FG,names31[p]);
 int percent=failed?e->pct:s->progress;if(percent<0)percent=0;
 rect(90,560,900,22,10,CARD);
 if(percent>=3)rect(90,560,9*percent,22,10,accent);
 snprintf(b,sizeof b,"%u MiB    %d %%    %u.%u MiB/s",s->received31>>20,percent,s->rate31/1024,(s->rate31%1024)*10/1024);
 center(672,1,FG,b);
 snprintf(b,sizeof b,"CPU %d C     RAM %d MiB     limit %d",s->l.peak/1000,s->l.avail/1024,s->l.limited);
 center(770,1,DIM,b);
 if(failed){
  card(870,880);
  center(980,2,RED,"Запуск остановлен");
  snprintf(b,sizeof b,"%s   /   %d   errno %d",e->why,e->line,e->error);center(1090,1,FG,b);
  const char*why=!strcmp(e->why,"Sensors")?"Нет достоверных датчиков":
    !strcmp(e->why,"LowRAM")?"Недостаточно памяти":
    strstr(e->why,"Hash")?"Повреждён образ системы":
    p==COOL31?"Нет устойчивого охлаждения":
    p==LOOP31?"Ошибка устройства loop":
    p==SQ31||p==OV31?"Ошибка монтирования":
    p>=INIT31?"Сбой запуска окружения":"Ошибка доставки образа";
  center(1230,1,FG,why);snprintf(b,sizeof b,"%s   /   %llu ms",e->fn,(unsigned long long)e->at);
  center(1360,1,FG,b);
  snprintf(b,sizeof b,"%u B    RAM %u MiB",e->bytes,e->ram/1024);
  center(1470,1,DIM,b);
  center(1620,1,DIM,"Подробности в desktop.log");
 }else{
  for(int j=RX31;j<=UP31;j++){
   if(j==COOL31&&p!=COOL31)continue;
   int y=860+j*102;
   rect(110,y-19,18,18,8,j==p?accent:j<p?CY:CARD);
   txt(172,y,845,1,j==p?accent:j<p?FG:DIM,"%s",names31[j]);
  }
  if(p==COOL31)center(2000,1,GOLD,"Охлаждение до 45 секунд");
 }
 center(2180,1,accent,"Коснитесь для диагностики");
 center(2290,1,DIM,"Обе кнопки громкости 3 с — выход");
}
static void update(struct shared *s, uint64_t now) {
  struct live *l = &s->l;
  u.time = now;
  if (!u.active_at)
    u.active_at = now;
  for (unsigned i = 0; i < QUEUE && l->out != l->in; i++) {
    unsigned n = l->out;
    struct event e = l->queue[n % QUEUE];
    l->out = n + 1;
    if (now > e.t + SEC) {
      u.down = u.count = 0;
      continue;
    }
    if(cover31(s)){
      if(e.key||!e.cancel)hide31=s->fault31?2:1;
      u.down=u.count=0;continue;
    }
    handle(l, &e);
  }
}
static bool draw(struct frame *f, struct shared *s, uint64_t now) {
  if (f->w != W || f->h != H || !bounds(f, 0, 0, W, H))
    return false;
  update(s, now);
  collect02(&s->l, now);
  s->l.g.eco = !lab.pid && !u.down && now >= u.active_at + 5 * SEC;
  record02(&s->l);
  paint(s);
  adopt02(&s->l);
  if(cover31(s))panel31(s);
  if (!u.still && u.entered && now >= u.entered &&
      now - u.entered < 140000000) {
    unsigned shift = 48 - (now - u.entered) * 48 / 140000000;
    for (int y = 310; y < 2338; y++) {
      memmove(&canvas[y][shift], canvas[y], (W - shift) * 4);
      span(0, y, shift, BG);
    }
  }
  for (int y = 0; y < H; y++) {
    unsigned char *row = f->pixels + f->offset + y * f->pitch;
    if (f->step == 4 && f->r.offset == 16 && f->g.offset == 8 && !f->b.offset &&
        f->r.length == 8 && f->g.length == 8 && f->b.length == 8 &&
        !f->a.length) {
      memcpy(row, canvas[y], W * 4);
      continue;
    }
    for (int x = 0; x < W; x++) {
      unsigned c = canvas[y][x], v = bits(c >> 16, f->r) | bits(c >> 8, f->g) |
                                     bits(c, f->b) | bits(255, f->a);
      memcpy(row + x * f->step, &v, f->step);
    }
  }
  return true;
}
static void present(struct shared *s, uint64_t now, unsigned seq) {
  (void)seq;
  static uint64_t since;
  static unsigned frames;
  struct live *l = &s->l;
  l->frames++;

  if (layer_used) {
    lab.shown = 1;
    l->g.backend = 1;
  }
  if (lab.pid && lab.cmd != PLAY_GLES && lab.app == u.app && lab.got) {
    lab.shown = 1;
    l->g.backend = lab.cmd != RUN_CPU && !lab.stopping;
  }
  frames++;
  uint64_t end = mono_ns();
  l->cost = (end - now) / 1000;
  if (!since)
    since = now;
  if (end - since >= SEC) {
    l->fps10 = frames * 10 * SEC / (end - since);
    frames = 0;
    since = end;
  }
  if (s->usb[9] == READY && l->shot == l->acked &&
      now >= u.lastshot + 7 * SEC) {
    for (int y = 0; y < 400; y++)
      for (int x = 0; x < 180; x++) {
        unsigned r = 0, g = 0, b = 0;
        for (int i = 0; i < 6; i++)
          for (int j = 0; j < 6; j++) {
            unsigned c = canvas[y * 6 + i][x * 6 + j];
            r += c >> 16;
            g += (c >> 8) & 255;
            b += c & 255;
          }
        l->img[y * 180 + x] =
            ((r / 36) & 224) | (((g / 36) >> 3) & 28) | ((b / 36) >> 6);
      }
    l->crc = crc32_rows(l->img, SHOT, 1, SHOT);
    l->shot = l->acked + 1;
    u.lastshot = now;
  }
}
static uint64_t interval(struct shared *s) {
  if (s->l.g.eco)
    return u.slow || u.app == 8 || u.app == 10 || u.app == 18 ? 3 * SEC : SEC;
  if (s->l.limited)
    return SEC / 4;
  if (lab.pid) {
    if (lab.cmd == PLAY_GLES)
      return SEC / (s->l.g.target == 60 ? 60 : 30);
    return SEC / 20;
  }
  if (!u.still && u.entered && u.time < u.entered + 140000000)
    return SEC / 20;
  if (!u.down && u.time > u.active_at + SEC && u.app != 4 && u.app != 9)
    return SEC / 3;
  if (u.app == 2 || (!u.still && u.app == 4))
    return SEC / 20;
  return SEC / 9;
}
static void wait_frame(struct shared *s, uint64_t next) {
  struct live *l = &s->l;
  // Never let high-rate evdev bypass the active frame ceiling. In eco
  // mode wait only for that floor, then wake on input until the next sample.
  {
    uint64_t floor =
        u.time + SEC / (l->limited ? 4
                        : lab.pid && lab.cmd == PLAY_GLES && l->g.target == 60
                            ? 60
                            : 30);
    if (floor > next)
      floor = next;
    struct timespec end = {floor / SEC, floor % SEC};
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &end, NULL) ==
           EINTR) {
    }
  }
  unsigned expected = l->out;
  uint64_t now = mono_ns();
  if (next > now && expected == l->in) {
    uint64_t delta = next - now;
    struct timespec rel = {delta / SEC, delta % SEC};
    syscall(__NR_futex, &l->in, FUTEX_WAIT, expected, &rel, NULL, 0);
  }
}
#include "worker.h"
