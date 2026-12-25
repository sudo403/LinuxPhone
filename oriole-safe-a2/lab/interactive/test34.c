// Host-only fixture. Real H loop and crash supervisor, fake allocator and
// PRIME.
#define _GNU_SOURCE
#include <GLES2/gl2.h>
#include <assert.h>
#include <drm_fourcc.h>
#include <errno.h>
#include <fcntl.h>
#include <gbm.h>
#include <linux/dma-buf.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <xf86drm.h>
#define BASE33 "."
static struct {
  int soc;
} rec;
static int first_egl, first_gl;
static struct gbm_device *gb;
static unsigned char rgba[256 * 256][4];
static uint64_t us(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}
static void counters33(int64_t *a, int64_t *b) { *a = *b = -1; }
static int fault;
static int allowed33(void) { return fault != 77; }
#ifndef REAL34
static int fakefd;
static int sim_ioctl(int fd, unsigned long request, ...) {
  return fd < 0 || request != DMA_BUF_IOCTL_SYNC || fault == 61 ? -1 : 0;
}
#define ioctl sim_ioctl
#define gbm_device_get_fd(x) 4
#define drmGetCap(x, y, z) (*(z) = 3, 0)
#define gbm_device_is_format_supported(x, y, z) ((z) != 0)
#define gbm_bo_get_modifier(x) ((void)(x), fault == 67 ? 1 : 0)
#define gbm_bo_get_stride(x) (fault == 68 ? 1020 : 1088)
#define gbm_bo_get_plane_count(x) 1
#define gbm_bo_get_offset(x, y) 0
#define gbm_bo_get_width(x) 256
#define gbm_bo_get_height(x) 256
#define gbm_bo_get_format(x) GBM_FORMAT_XRGB8888
#define gbm_bo_get_fd(x) ((void)(x), fault == 62 ? -1 : dup(fakefd))
#define gbm_bo_destroy(x) ((void)(x))
#define gbm_bo_create(x, y, z, q, t) ((struct gbm_bo *)gb)
#define gbm_bo_import(x, y, z, t)                                              \
  (fault == 26 || (z)->fds[0] < 0 ? NULL : (struct gbm_bo *)gb)
#endif
#define FIXTURE34
#include "mobile/round34.h"
static int run(void) {
#ifdef REAL34
  int fd = open("/dev/dri/renderD128", O_RDWR);
  if (fd < 0 || dup2(fd, 4) < 0)
    return 101;
  gb = gbm_create_device(4);
#else
  gb = (void *)&fakefd;
  fakefd = memfd_create("synthetic", MFD_CLOEXEC);
  assert(fakefd >= 0 && !ftruncate(fakefd, fault == 60 ? 4096 : 1088 * 256));
  if (fault == 11 || fault == 7 || fault == 6) {
    mark34(7, 0, 0);
    raise(fault);
  }
  if (fault == 124)
    for (;;)
      pause();
#endif
  int rc = loop34();
  if (!rc)
    for (int y = 0; y < 256; y++)
      for (int x = 0; x < 256; x++) {
        unsigned char *v = rgba[y * 256 + x];
        assert(v[0] == x && v[1] == y && v[2] == (x ^ y) && v[3] == 255);
      }
  return rc;
}
int main(int argc, char **argv) {
  fault = argc > 1 ? atoi(argv[1]) : 0;
  struct buf34 bad = {.fd = -1, .w = 256, .h = 256, .pitch = 1024};
  assert(!valid34(&bad));
  int rc = guard34(run);
  printf("H34 status=%d\n", rc);
  return rc;
}
