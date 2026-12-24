// Host-only injection through the production protocol-B decoder and renderer.
#include "input.c"
#include "ui.c"
#include <assert.h>
static struct shared s;
static struct live *l = &s.l;
static struct reader r = {.n = 10, .fd = -1}, k = {.fd = -1};
static void ev(int type, int code, int v) {
  feed(l, type == EV_KEY ? &k : &r,
       (struct input_event){.type = type, .code = code, .value = v});
}
static void pt(int slot, int id, int x, int y) {
  ev(EV_ABS, ABS_MT_SLOT, slot);
  if (id != -2)
    ev(EV_ABS, ABS_MT_TRACKING_ID, id);
  if (id != -1) {
    ev(EV_ABS, ABS_MT_POSITION_X, x);
    ev(EV_ABS, ABS_MT_POSITION_Y, y);
    ev(EV_ABS, ABS_MT_TOUCH_MAJOR, 28);
  }
}
static void syncpt(void) {
  ev(EV_SYN, SYN_REPORT, 0);
  update(&s, mono_ns());
}
static void tap(int x, int y) {
  pt(0, 11, x, y);
  syncpt();
  pt(0, -1, 0, 0);
  syncpt();
}
static void key(int code) {
  ev(EV_KEY, code, 1);
  ev(EV_KEY, code, 0);
  update(&s, mono_ns());
}
static void snap(int id) {
  assert(u.app == id);
  static struct layer layer;
  char path[80];
  layer.count = 0;
  recording = layer_page(id) ? &layer : NULL;
  paint(&s);
  if (layer_page(id)) {
    assert(recording && layer.count > 0);
    memcpy(layer.atlas, atlas, ATLAS_BYTES);
    snprintf(path, sizeof path, "%02d.scene", id);
    FILE *file = fopen(path, "wb");
    assert(file && fwrite(&layer, 1, sizeof layer, file) == sizeof layer);
    fclose(file);
    recording = NULL;
  }
  snprintf(path, sizeof path, "%02d.raw", id);
  FILE *f = fopen(path, "wb");
  assert(f && fwrite(canvas, 1, sizeof canvas, f) == sizeof canvas);
  fclose(f);
}
int main(void) {
  reset(&r);
  reset(&k);
  r.blocked = k.blocked = 0;
  l->touch = 10;
  l->keys = 1;
  l->x1 = 1079;
  l->y1 = 2399;
  l->battery = 96;
  l->mv = 4293;
  l->ma = -227;
  l->temp = 258;
  l->online = 1;
  l->charging = 1;
  for (int i = 0; i < 6; i++)
    l->zone[i] = 34000 + i * 1200;
  assert(policy(l) == NONE && !l->limited);
  l->temp = NA;
  assert(!policy(l) && l->limited);
  l->temp = 420;
  assert(!policy(l) && l->limited);
  l->temp = 460;
  assert(policy(l) == BATTERY_HOT);
  l->temp = 258;
  l->peak = 90000;
  assert(policy(l) == SOC_HOT);
  l->peak = 40100;
  l->battery = 12;
  assert(policy(l) == EMPTY);
  l->battery = 96;
  assert(!policy(l));
  l->avail = 5750000;
  l->free = 5100000;
  l->total = 7420000;
  l->frames = 218;
  l->cost = 31242;
  l->fps10 = 192;
  l->gpu = 1;
  l->node = 128;
  s.screen = READY;
  s.drm_cards = 2;
  for (int i = 1; i < 10; i++)
    s.usb[i] = READY;
  l->bytes = 340000;
  for (int i = 0; i < 30; i++)
    s.kmsg_len += sprintf(s.kmsg + s.kmsg_len, "%d,%d,0,-;fixture  /  %s  %d\n",
                          i % 7, i, i % 2 ? "DRM frame" : "input report", i);
  for (int i = 0; i < 60; i++) {
    for (int j = 0; j < 8; j++) {
      l->load[j] = 10 + (i * 27 % 39) + (i / 10 % 3) * 9 + j;
      l->freq[j] = 584 + j * 140;
    }
    l->battery = 99 - i / 18;
    l->temp = 248 + i / 5;
    u.time = i * SEC;
    history(l);
  }
  u.time = mono_ns();
  l->p.mw = -975;
  l->p.avg[0] = -1012;
  l->p.avg[1] = -1037;
  l->p.avg[2] = -1035;
  l->p.fg[0] = -19;
  l->p.fg[1] = l->p.fg[2] = l->p.fg[3] = l->p.fg[4] = l->p.fg[6] = NA;
  l->p.loss10 = NA;
  l->p.aafv = 90;
  l->p.rem = l->p.full = NA;
  l->p.jobs = -1;
  l->g.target = 30;
  snap(0);
  tap(302, 2240);
  snap(10);
  for (int i = 0; i < 8; i++) {
    tap(143, 410 + i * 207);
    snap(11 + i);
    if (!i) {
      tap(200, 1580);
      assert(!lab.pid && l->g.state == 3);
    }
    tap(220, 2200);
    assert(u.app == 10);
  }
  tap(220, 2200);
  assert(u.app == 0);
  for (int i = 1; i <= 8; i++) {
    tap(188 + ((i - 1) % 2) * 500, 1050 + (i - 1) / 2 * 290);
    if (i == 2) {
      for (int j = 0; j < 60; j++) {
        pt(0, j ? -2 : 4, 130 + j * 13, 950 + j * 11);
        pt(1, j ? -2 : 9, 240 + j * 9, 1690 - j * 13);
        syncpt();
      }
      assert(u.count == 2 && l->active == 2);
      snap(i);
      ev(EV_SYN, SYN_DROPPED, 0);
      syncpt();
      assert(!u.down && !u.count && l->drops == 1);
      r.blocked = 0;
      tap(200, 1980);
      assert(!ink[950][130]);
    } else
      snap(i);
    if (i == 6) {
      pt(0, 2, 500, 920);
      syncpt();
      pt(0, -2, 500, 1400);
      syncpt();
      pt(0, -1, 0, 0);
      syncpt();
      assert(u.paused && u.skip > 0);
      tap(776, 420);
      assert(u.filter);
    }
    if (i == 8)
      break;
    tap(200, 2230);
    assert(!u.app);
  }
  tap(100, 453);
  assert(u.dim == 1);
  tap(100, 453);
  tap(100, 453);
  tap(400, 1700);
  snap(9);
  tap(400, 1790);
  assert(!l->reason);
  tap(200, 1400);
  assert(u.app == 8);
  go(0);
  pt(0, 17, 150, 1000);
  syncpt();
  u.press -= SEC;
  pt(0, -1, 0, 0);
  syncpt();
  assert(u.highlight && u.app == 0);
  l->touch = 0;
  // Exercise the public UI actions without creating a helper or using DRM.
  go(0);
  key(KEY_RIGHT);
  key(KEY_ENTER);
  assert(u.app == 10);
  key(KEY_DOWN);
  key(KEY_SPACE);
  assert(u.app == 11);
  assert(hit(328, 1940) == 2 && hit(785, 1940) == 3 && hit(538, 1940) == -1);
  act(l, 1);
  act(l, 3);
  assert(l->g.mode == 0 && !lab.pid);
  l->sensors = mono_ns();
  l->p.jobs = 0;
  assert(!l->limited && permitted(l, CHECK_G78));
  assert(!permitted(l, RUN_GLES) && !permitted(l, PLAY_GLES));
  l->g.verified = 1;
  act(l, 1);
  assert(l->g.mode == 1 && permitted(l, RUN_GLES) && permitted(l, PLAY_GLES));
  act(l, 1);
  assert(l->g.mode == 2);
  l->temp = 400;
  assert(!permitted(l, RUN_GLES) && !permitted(l, RUN_CPU));
  l->temp = 399;
  l->peak = 65000;
  assert(!permitted(l, PLAY_GLES));
  l->peak = 64999;
  l->battery = 20;
  assert(!permitted(l, CHECK_G78));
  l->battery = 21;
  l->avail = 524287;
  assert(!permitted(l, RUN_CPU));
  l->avail = 524288;
  assert(permitted(l, RUN_GLES));
  l->sensors = mono_ns() - 4 * SEC;
  assert(!permitted(l, CHECK_G78));
  l->sensors = mono_ns();
  l->p.jobs = -1;
  assert(!permitted(l, CHECK_G78));
  l->p.jobs = 12;
  l->g.fault = 1;
  collect02(l, mono_ns());
  assert(!permitted(l, CHECK_G78) && !l->g.mode && !l->g.verified &&
         !l->g.backend);
  key(KEY_ESC);
  assert(u.app == 10);
  key(KEY_BACK);
  assert(!u.app);
  // Exact tolerance and an old tile at the last pixel.
  static struct layer frame;
  memset(canvas, 0, sizeof canvas);
  frame.pixels[UI_H - 1][UI_W - 1] = 0x040404;
  assert(match02(&frame));
  frame.pixels[UI_H - 1][UI_W - 1] = 0x040504;
  assert(!match02(&frame));
  assert(!layer_page(9) && !layer_page(8) && !layer_page(6) && !layer_page(2));
  frame.count = UI_MAX;
  recording = &frame;
  piece02(1, 1, 1, 1, 1, 1, 1);
  assert(!recording);
  puts("PASS keyboard, GPU admission, stale telemetry, fault lockout, pixel "
       "limits, scene overflow");
  go(0);
  key(KEY_VOLUMEUP);
  key(KEY_POWER);
  assert(u.app == 8);
  key(KEY_VOLUMEUP);
  key(KEY_VOLUMEUP);
  key(KEY_POWER);
  assert(u.app == 9);
  u.confirm -= 2 * SEC;
  key(KEY_VOLUMEUP);
  key(KEY_POWER);
  assert(l->reason == CONFIRM);
  assert(norm(8720, 0, 8720, 2400) == 2399);
  ev(EV_ABS, ABS_MT_SLOT, 19);
  assert(l->errors > 0);
  for (int i = 0; i < 100000; i++) {
    key(KEY_VOLUMEDOWN);
    assert(l->in == l->out);
  }
  puts("PASS navigation, multitouch, hold, swipe, dropped sync, invalid slot, "
       "hardware keys, safety and confirmation, 100000 queue cycles");
  reset(&r);r.blocked=0;go(0);l->reason=0;l->peak=72000;l->limited=1;
  s.progress=56;s.rate31=22875;s.received31=675749888;
  EMIT31(&s,COOL31);
  for(int j=0;j<2;j++){
    if(j)FAIL31(&s,SHA31,"DiskHash",0);
    assert(cover31(&s));
    paint(&s);panel31(&s);
    FILE*shot=fopen(j?"20.raw":"19.raw","wb");
    assert(shot&&fwrite(canvas,1,sizeof canvas,shot)==sizeof canvas);fclose(shot);
    tap(300,800);assert(!cover31(&s)&&!u.app);
  }
  puts("PASS cooling, terminal error, tap to diagnostics");
}
