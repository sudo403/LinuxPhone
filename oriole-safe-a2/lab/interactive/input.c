#include "diag.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/futex.h>
#include <linux/input.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <unistd.h>

struct reader {
  int fd, slot, n, drop, pending, mask, chord, blocked, ready;
  uint64_t held;
  struct event e;
};
static void reset(struct reader *r) {
  r->mask = r->chord = r->held = r->slot = 0;
  r->blocked = 1;
  r->ready = 0;
  for (int i = 0; i < SLOTS; i++)
    r->e.pts[i] = (struct point){.id = -1, .p = NA, .z = NA};
}
static void publish(struct live *l, struct reader *r, int key, int cancel) {
  unsigned i = l->in;
  if (i - l->out >= QUEUE) {
    l->errors++;
    r->pending = 1;
    return;
  }
  r->e.t = mono_ns();
  r->e.key = key;
  r->e.cancel = cancel || r->pending;
  r->pending = 0;
  l->queue[i % QUEUE] = r->e;
  l->in = i + 1;
  syscall(__NR_futex, &l->in, FUTEX_WAKE, 1, NULL, NULL, 0);
}
static int norm(int x, int lo, int hi, int size) {
  if (x < lo)
    return 0;
  if (x > hi)
    return size - 1;
  return (int)(((int64_t)x - lo) * (size - 1) / ((int64_t)hi - lo));
}
static int bit(unsigned char *bits, int n) {
  return (bits[n / 8] >> (n % 8)) & 1;
}
static int keymask(int fd) {
  unsigned char k[KEY_CNT / 8 + 1] = {0};
  if (ioctl(fd, EVIOCGKEY(sizeof k), k) < 0)
    return -1;
  return bit(k, KEY_VOLUMEUP) | bit(k, KEY_VOLUMEDOWN) << 1 |
         bit(k, KEY_POWER) << 2;
}
static void resync(struct reader *r) {
  if (!r->n) {
    r->blocked = keymask(r->fd) != 0;
    return;
  }
  struct input_absinfo a;
  if (ioctl(r->fd, EVIOCGABS(ABS_MT_SLOT), &a) >= 0 && a.value >= 0 &&
      a.value < r->n)
    r->slot = a.value;
  int ids[1 + SLOTS] = {ABS_MT_TRACKING_ID};
  if (ioctl(r->fd, EVIOCGMTSLOTS((r->n + 1) * sizeof(int)), ids) < 0)
    return;
  for (int i = 1; i <= r->n; i++)
    if (ids[i] >= 0)
      return;
  for (int axis = 0; axis < 2; axis++) {
    int raw[1 + SLOTS] = {axis ? ABS_MT_POSITION_Y : ABS_MT_POSITION_X};
    if (ioctl(r->fd, EVIOCGMTSLOTS((r->n + 1) * sizeof(int)), raw) < 0)
      return;
    for (int i = 0; i < r->n; i++) {
      if (axis)
        r->e.pts[i].ry = raw[i + 1];
      else
        r->e.pts[i].rx = raw[i + 1];
    }
  }
  r->blocked = 0;
}
static void feed(struct live *l, struct reader *r, struct input_event ev) {
  l->events++;
  if (ev.type == EV_SYN && ev.code == SYN_DROPPED) {
    reset(r);
    r->drop = 1;
    l->drops++;
    l->active = 0;
    publish(l, r, 0, 1);
    return;
  }
  if (r->drop || r->blocked) {
    if (ev.type == EV_SYN && ev.code == SYN_REPORT) {
      r->drop = 0;
      resync(r);
    }
    return;
  }
  int v = ev.value;
  if (!r->n) {
    if (ev.type != EV_KEY || v == 2)
      return;
    if (v == 1 &&
        (ev.code == KEY_ESC || ev.code == KEY_BACK || ev.code == KEY_UP ||
         ev.code == KEY_DOWN || ev.code == KEY_LEFT || ev.code == KEY_RIGHT ||
         ev.code == KEY_ENTER || ev.code == KEY_SPACE)) {
      publish(l, r, ev.code, 0);
      return;
    }
#if defined(__ANDROID__)
    /* Trace only the physical power key. No grab, no action, no PIN input. */
    if (ev.code == KEY_POWER && (v == 0 || v == 1)) {
      int saved = errno;
      int msg = open("/dev/kmsg", O_WRONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
      if (msg >= 0) {
        const char *line = v ? "<6>NI043 KEY_POWER down\n" : "<6>NI043 KEY_POWER up\n";
        ssize_t written = write(msg, line, strlen(line));
        (void)written;
        close(msg);
      }
      errno = saved;
    }
#endif
    int k = ev.code == KEY_VOLUMEUP     ? 1
            : ev.code == KEY_VOLUMEDOWN ? 2
            : ev.code == KEY_POWER      ? 4
                                        : 0;
    if (!k)
      return;
    if (v == 1) {
      r->mask |= k;
      if ((r->mask & 3) == 3) {
        r->chord = 1;
        r->held = mono_ns();
      }
    } else if (!v) {
      if (!r->chord && (r->mask & k))
        publish(l, r, ev.code, 0);
      r->mask &= ~k;
      r->held = 0;
      if (!r->mask)
        r->chord = 0;
    }
    return;
  }
  if (ev.type == EV_ABS) {
    if (ev.code == ABS_MT_SLOT) {
      if (v < 0 || v >= r->n) {
        l->errors++;
        reset(r);
        publish(l, r, 0, 1);
      } else
        r->slot = v;
      return;
    }
    struct point *p = &r->e.pts[r->slot];
    switch (ev.code) {
    case ABS_MT_TRACKING_ID:
      p->id = v;
      if (v >= 0)
        l->contacts++;
      break;
    case ABS_MT_POSITION_X:
      p->rx = v;
      p->x = norm(v, l->x0, l->x1, 1080);
      break;
    case ABS_MT_POSITION_Y:
      p->ry = v;
      p->y = norm(v, l->y0, l->y1, 2400);
      break;
    case ABS_MT_TOUCH_MAJOR:
      p->z = v;
      break;
    case ABS_MT_PRESSURE:
      p->p = v;
      break;
    }
  }
  if (ev.type == EV_SYN && ev.code == SYN_REPORT) {
    int n = 0;
    for (int i = 0; i < r->n; i++)
      if (r->e.pts[i].id >= 0) {
        struct point p = r->e.pts[i];
        r->e.pts[i].x = norm(p.rx, l->x0, l->x1, 1080);
        r->e.pts[i].y = norm(p.ry, l->y0, l->y1, 2400);
        if (p.rx < l->x0 || p.rx > l->x1 || p.ry < l->y0 || p.ry > l->y1) {
          l->errors++;
          reset(r);
          publish(l, r, 0, 1);
          return;
        }
        l->last_x = p.rx;
        l->last_y = p.ry;
        n++;
      }
    l->active = n;
    l->reports++;
    publish(l, r, 0, 0);
  }
}
static void discover(struct live *l, struct reader *rs) {
  DIR *dir = opendir("/dev/input");
  if (!dir)
    return;
  struct dirent *e;
  char path[512];
  while ((e = readdir(dir))) {
    if (strncmp(e->d_name, "event", 5))
      continue;
    snprintf(path, sizeof path, "/dev/input/%s", e->d_name);
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
      continue;
    unsigned char bits[KEY_CNT / 8 + 1] = {0};
    char name[128] = {0};
    if (ioctl(fd, EVIOCGNAME(sizeof name - 1), name) < 0) {
      close(fd);
      continue;
    }
    int touch = !strcmp(name, "fts");
    struct reader *r = rs + touch;
    struct input_absinfo x, y, a;
    if (r->fd >= 0) {
      close(fd);
      continue;
    }
    if (touch) {
      if (ioctl(fd, EVIOCGBIT(EV_ABS, sizeof bits), bits) < 0 ||
          !bit(bits, ABS_MT_SLOT) || !bit(bits, ABS_MT_TRACKING_ID) ||
          !bit(bits, ABS_MT_POSITION_X) || !bit(bits, ABS_MT_POSITION_Y) ||
          ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &x) < 0 ||
          ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &y) < 0 ||
          ioctl(fd, EVIOCGABS(ABS_MT_SLOT), &a) < 0 || x.maximum <= x.minimum ||
          y.maximum <= y.minimum || a.minimum != 0 || a.maximum < 0 ||
          a.maximum >= SLOTS) {
        l->errors++;
        close(fd);
        continue;
      }
      l->x0 = x.minimum;
      l->x1 = x.maximum;
      l->y0 = y.minimum;
      l->y1 = y.maximum;
      r->n = a.maximum + 1;
      l->touch = r->n;
    } else if (strcmp(name, "gpio-keys") ||
               ioctl(fd, EVIOCGBIT(EV_KEY, sizeof bits), bits) < 0 ||
               !bit(bits, KEY_POWER) || !bit(bits, KEY_VOLUMEUP) ||
               !bit(bits, KEY_VOLUMEDOWN)) {
      close(fd);
      continue;
    } else
      l->keys = 1;
    r->fd = fd;
    reset(r);
    resync(r);
  }
  closedir(dir);
}
void input_worker(struct shared *s) {
  struct live *l = &s->l;
  struct reader r[2] = {{.fd = -1}, {.fd = -1}};
  uint64_t next = 0;
  unsigned prev = 0;
  for (;;) {
    uint64_t now = mono_ns();
    l->input = now;
    if (now >= next) {
      if (!l->keys || !l->touch)
        discover(l, r);
      next = now + SEC;
      unsigned count = l->reports;
      l->rate = count - prev;
      prev = count;
    }
    if (r[0].held && now >= r[0].held + 3 * SEC) {
      int m = keymask(r[0].fd);
      if (m >= 0 && (m & 3) == 3)
        request(l, CHORD);
      r[0].held = 0;
    }
    struct pollfd f[] = {{r[0].fd, POLLIN, 0}, {r[1].fd, POLLIN, 0}};
    if (poll(f, 2, 50) <= 0)
      continue;
    for (int i = 0; i < 2; i++)
      if (f[i].revents) {
        struct input_event b[64];
        ssize_t n = read(f[i].fd, b, sizeof b);
        if (n < 0 && (errno == EINTR || errno == EAGAIN))
          continue;
        if (n <= 0 || n % sizeof(*b)) {
          l->errors++;
          reset(r + i);
          publish(l, r + i, 0, 1);
          close(r[i].fd);
          r[i].fd = -1;
          if (i)
            l->touch = l->active = 0;
          else
            l->keys = 0;
        } else
          for (unsigned j = 0; j < n / sizeof(*b); j++)
            feed(l, r + i, b[j]);
      }
  }
}
