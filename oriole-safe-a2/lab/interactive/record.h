static struct layer *recording;
static int layer_used;
static void piece02(int x, int y, int w, int h, unsigned col, int mask,
                    int origin) {
  struct layer *p = recording;
  if (!p || w <= 0 || h <= 0)
    return;
  if (p->count && mask == -1) {
    struct piece *a = &p->pieces[p->count - 1];
    if (a->mask == -1 && a->x == x && a->w == w && a->color == col &&
        a->y + a->h == y) {
      a->h += h;
      return;
    }
  }
  if (p->count >= UI_MAX) {
    recording = NULL;
    return;
  }
  p->pieces[p->count++] = (struct piece){x, y, w, h, col, mask, origin};
}
static int layer_page(int app) {
  // Never submit emergency choices, arbitrary kernel strings, or ink via GLES.
  return app == 0 || app == 1 || app == 3 || app == 5 || app == 7 ||
         app == 10 || (app >= 13 && app <= 18);
}
static void record02(struct live *l) {
  recording = NULL;
  layer_used = 0;
  if (!lab.pid || lab.cmd != PLAY_GLES)
    return;
  if (!lab.stopping && !lab.ready && lab.p->stage == 6 && layer_page(u.app) &&
      !u.dim && permitted(l, PLAY_GLES)) {
    struct layer *p = &lab.p->ui;
    if (p->done == p->request) {
      recording = p;
      p->count = 0;
      return;
    }
  }
  l->g.backend = 0;
}
// Reject stale, corrupt, incomplete or late UI data. The control path keeps
// its independent CPU pixels until every colour channel has been checked.
static int match02(struct layer *p) {
  for (int y = 0; y < UI_H; y++)
    for (int x = 0; x < UI_W; x++) {
      unsigned a = p->pixels[y][x], b = canvas[y][x];
      if ((a & 0xffffff) == b)
        continue;
      for (int k = 0; k < 24; k += 8)
        if (abs((int)((a >> k) & 255) - (int)((b >> k) & 255)) > 4)
          return 0;
    }
  return 1;
}
static void adopt02(struct live *l) {
  struct layer *p = recording;
  recording = NULL;
  if (!p) {
    if (lab.pid && lab.cmd == PLAY_GLES)
      l->g.backend = 0;
    return;
  }
  int seq = p->request + 1;
  p->request = seq;
  syscall(__NR_futex, &p->request, FUTEX_WAKE, 1, NULL, NULL, 0);
  // Absolute upper bound even if a GPU job stalls. Never display an older
  // frame.
  struct timespec wait = {0, seq == 1 ? 180000000 : 80000000};
  if (p->done != seq)
    syscall(__NR_futex, &p->done, FUTEX_WAIT, seq - 1, &wait, NULL, 0);
  if (p->done != seq || !match02(p) || !permitted(l, PLAY_GLES)) {
    emit02(&l->g.log, "GPU UI fallback seq=%d reason=%s", seq,
           p->done == seq ? "validation_or_policy" : "deadline");
    l->g.backend = 0;
    cancel02();
    return;
  }
  for (int y = 0; y < UI_H; y++)
    for (int x = 0; x < UI_W; x++)
      canvas[y][x] = p->pixels[y][x] & 0xffffff;
  layer_used = 1;
}
