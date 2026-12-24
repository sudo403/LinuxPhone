// One authoritative clock. No display, tty, kmsg or gadget I/O in PID 1.
#include "diag.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/capability.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

extern uint64_t verify_timer_guards(void);
extern void finish_timer(uint64_t) __attribute__((noreturn));
extern void note(const char *);
extern void stop(const char *) __attribute__((noreturn));
_Static_assert(ATOMIC_INT_LOCK_FREE == 2,
               "shared state requires lock-free int");
static void capture(struct shared *s) {
  char b[16384];
  int fd = open("/dev/kmsg", O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
  if (fd < 0) {
    s->kmsg_error = errno;
    return;
  }
  unsigned n = 0;
  while (mono_ns() < s->deadline_ns) {
    ssize_t r = read(fd, b, sizeof b - 1);
    if (r > 0) {
      if ((size_t)r > KMSG_SIZE - n) {
        s->kmsg_error = ENOSPC;
        break;
      }
      b[r] = 0;
      if ((strstr(b, "panfrost") || strstr(b, "1c500000.gpu")) &&
          (strstr(b, "fault") || strstr(b, "Fault") || strstr(b, "FAULT") ||
           strstr(b, "timeout") || strstr(b, "hang")))
        s->l.g.fault = 1;
      memcpy(s->kmsg + n, b, (size_t)r);
      n += (unsigned)r;
      s->kmsg_len = n; // publish complete records, oldest messages first
    } else if (r < 0 && errno == EPIPE)
      s->kmsg_error = EPIPE;
    else if (r < 0 && errno == EINTR)
      continue;
    else if (r < 0 && errno == EAGAIN)
      usleep(100000);
    else {
      s->kmsg_error = r < 0 ? errno : EIO;
      break;
    }
  }
  close(fd);
}
static pid_t spawn(struct shared *s, void (*work)(struct shared *),
                   _Atomic int *dead) {
  pid_t p = fork();
  if (p < 0) {
    *dead = 1;
    return -1;
  }
  if (!p) {
    // Workers cannot request a system restart or acquire new privileges.
    struct __user_cap_header_struct h = {_LINUX_CAPABILITY_VERSION_3, 0};
    struct __user_cap_data_struct caps[2] = {{0}};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        syscall(__NR_capget, &h, caps))
      _exit(120);
    unsigned mask = ~(1u << (CAP_SYS_BOOT % 32));
    caps[CAP_SYS_BOOT / 32].effective &= mask;
    caps[CAP_SYS_BOOT / 32].permitted &= mask;
    caps[CAP_SYS_BOOT / 32].inheritable &= mask;
    if (syscall(__NR_capset, &h, caps))
      _exit(121);
    signal(SIGPIPE, SIG_IGN);
    work(s);
    _exit(0);
  }
  return p;
}

static void beat(struct shared *s, uint64_t now) {
  char b[256];
  snprintf(b, sizeof b,
           "NURA NI-02 PID=1 beat=%u uptime_ms=%llu free_kb=%d screen=%d "
           "respawns=%d reason=%d\n",
           ++s->heartbeat, (unsigned long long)(now / 1000000), s->l.avail,
           s->screen, s->l.respawns, s->l.reason);
  note(b);
}
int main(void) {
  uint64_t start = verify_timer_guards(), next = start;
  struct shared *s = mmap(NULL, sizeof *s, PROT_READ | PROT_WRITE,
                          MAP_SHARED | MAP_ANONYMOUS, -1, 0);
  if (s == MAP_FAILED ||
      mount("devtmpfs", "/dev", "devtmpfs", MS_NOEXEC | MS_NOSUID, "mode=0755"))
    finish_timer(start);
  s->start_ns = start;
  s->deadline_ns = UINT64_MAX;
  s->drm_cards = s->kms_connectors = -1;
  struct live *l = &s->l;
  l->gui = l->input = l->sensors = start;
  l->limited = 1;
  l->g.target = 30;
  for (int i = 0; i < 8; i++)
    l->p.fg[i] = l->p.idle[i] = NA;
  l->p.loss10 = NA;
  l->p.jobs = -1;
  l->p.rem = l->p.full = l->p.design = l->p.counter = l->p.input_limit =
      l->p.target_ma = l->p.target_mv = NA;
  l->p.cooling = l->p.busy = l->p.mw = l->p.aafv = l->p.avg[0] = l->p.avg[1] =
      l->p.avg[2] = NA;
  l->temp = l->peak = l->mv = l->ma = l->battery = l->online = l->charging = NA;
  for (int i = 0; i < 6; i++)
    l->zone[i] = NA;
  _Atomic int failed = 0;
  pid_t log = spawn(s, capture, &s->logger_dead);
  pid_t inp = spawn(s, input_worker, &failed),
        power = spawn(s, power_worker, &failed);
  pid_t gui = spawn(s, screen_worker, &s->screen_dead),
        usb = spawn(s, usb_worker, &s->usb_dead);
  if (failed || gui <= 0)
    request(l, SENSOR);
  uint64_t killed = 0;
  while (!l->reason) {
    int status;
    pid_t pid;
    uint64_t now = mono_ns();
    if (!now)
      stop("clock");
    while ((pid = waitpid(-1, &status, WNOHANG)) > 0) {
      if (pid == log)
        s->logger_dead = 1;
      if (pid == usb)
        s->usb_dead = 1;
      if (pid == power)
        request(l, SENSOR);
      if (pid == inp)
        request(l, NO_INPUT);
      if (pid == gui) {
        s->screen_dead = 1;
        killed = 0;
        if (l->respawns >= 2) {
          request(l, GUI);
          break;
        }
        l->respawns++;
        l->g.backend = l->g.mode = l->g.verified = l->g.bench = 0;
        l->g.state = 3;
        l->gui = now;
        l->out = l->in;
        s->screen_dead = 0;
        gui = spawn(s, screen_worker, &s->screen_dead);
        if (gui <= 0)
          request(l, GUI);
        note("NURA GUI respawn\n");
      }
    }
    if (now > l->sensors + 8 * SEC)
      request(l, SENSOR);
    if (now > l->input + 8 * SEC)
      request(l, NO_INPUT);
    if (gui > 0 && !killed && now > l->gui + 6 * SEC) {
      killed = now;
      kill(gui, SIGKILL);
    }
    if (killed && now > killed + 3 * SEC)
      request(l, GUI);
    if (now >= next) {
      beat(s, now);
      next = now + SEC;
    }
    usleep(50000);
  }
  beat(s, mono_ns());
  usleep(250000); // bounded opportunity for a final ACM record
  finish_timer(start);
}
