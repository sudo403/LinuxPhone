// Synthetic PID 1 for QEMU virt only. Not installed into the release.
#include "diag.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <unistd.h>

static struct {
  int app, dim;
} u;
// Force a non-DRM descriptor so the packaged helper must reject its fd 4.
static int char_dev(const char *p, unsigned a, unsigned b, int m) {
  (void)p;
  (void)a;
  (void)b;
  return open("/dev/null", m | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
}
#define ATLAS_BYTES 1
static const unsigned char atlas[1]; // no UI commands in this fixture
#include "client.h"
static struct live l;
static void stop_test(void) {
  fprintf(stderr, "NI02-VM-IPC STOP\n");
  for (;;)
    pause();
}
int main(void) {
  if (getpid() != 1)
    return 1;
  if (mount("devtmpfs", "/dev", "devtmpfs", MS_NOEXEC | MS_NOSUID,
            "mode=0755") ||
      mount("proc", "/proc", "proc", 0, 0) ||
      mount("sysfs", "/sys", "sysfs", MS_RDONLY, 0))
    stop_test();
  char model[40] = {0};
  int dt = open("/sys/firmware/devicetree/base/model", O_RDONLY | O_CLOEXEC);
  if (dt < 0 || read(dt, model, sizeof(model) - 1) <= 0 ||
      strcmp(model, "linux,dummy-virt"))
    stop_test();
  close(dt);
  fprintf(stderr, "NI02-VM-IPC %zu\n", sizeof(struct ipc02));
  // Only the availability guard and the consumer of the preview are simulated.
  l.g.target = 60;
  l.battery = 80;
  l.temp = 261;
  l.peak = 35000;
  l.avail = 700000;
  l.gpu = 1;
  l.node = 128;
  l.p.jobs = 0;
  for (int n = 0; n < 3; n++) {
    l.sensors = mono_ns();
    u.app = n ? 12 : 11;
    launch(&l, n ? RUN_CPU : CHECK_G78);
    if (lab.pid <= 1)
      stop_test();
    if (n == 1 && kill(lab.pid, SIGKILL))
      stop_test();
    while (lab.pid) {
      l.sensors = mono_ns();
      collect02(&l, mono_ns());
      if (lab.got)
        lab.shown = 1;
      usleep(20000);
    }
    while (l.g.log.out != l.g.log.in) {
      fprintf(stderr, "NI02-VM-IPC %s\n",
              l.g.log.line[l.g.log.out++ % DIAG_LINES]);
    }
    if (l.g.state != (n == 2 ? 2 : 3) || l.g.verified || l.g.backend)
      stop_test();
  }
  fprintf(stderr, "NI02-VM-IPC end cpu=%d\n", l.g.count[0]);
  reboot(RB_POWER_OFF);
  stop_test();
}
