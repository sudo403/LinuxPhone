#include "dma34.h"
#include "guard34.h"
#include <GLES2/gl2ext.h>
#include <drm_fourcc.h>
#include <xf86drmMode.h>
static int probe_display;
static int mark34(int step, int event, int rc) {
  int err = errno;
  hm.step = step;
  hm.event = event;
  hm.error = event == 2 ? err : 0;
  hm.rc = rc;
  hm.stamp = us();
  hm.egl = first_egl;
  hm.gl = first_gl;
  hm.temp = rec.soc;
  counters33(&hm.jobs, &hm.busy);
  return write(logfd, &hm, sizeof hm) == sizeof hm;
}
#define STEP(N, EXPR, RC)                                                      \
  do {                                                                         \
    if (!allowed33())                                                          \
      return 77;                                                               \
    if (!mark34(N, 0, 0))                                                      \
      return 28;                                                               \
    errno = 0;                                                                 \
    if (!(EXPR)) {                                                             \
      mark34(N, 2, RC);                                                        \
      return RC;                                                               \
    }                                                                          \
    if (!mark34(N, 1, 0))                                                      \
      return 28;                                                               \
  } while (0)
static int shape34(struct gbm_bo *bo, struct buf34 *b) {
  hm.modifier = gbm_bo_get_modifier(bo);
  hm.stride = b->pitch = gbm_bo_get_stride(bo);
  return hm.modifier == DRM_FORMAT_MOD_LINEAR &&
         gbm_bo_get_plane_count(bo) == 1 && gbm_bo_get_offset(bo, 0) == 0 &&
         gbm_bo_get_width(bo) == b->w && gbm_bo_get_height(bo) == b->h &&
         gbm_bo_get_format(bo) == hm.format;
}
static int export34(struct gbm_bo *bo, struct buf34 *b) {
  b->fd = gbm_bo_get_fd(bo);
  hm.fd = b->fd >= 0;
  return hm.fd && fcntl(b->fd, F_SETFD, FD_CLOEXEC) == 0;
}
static int loop34(void) {
  struct buf34 a = {.fd = -1, .w = 256, .h = 256}, b = a;
  hm = (struct hmark){
      .format = GBM_FORMAT_XRGB8888, .modifier = -1, .w = 256, .h = 256};
  uint64_t caps = 0;
  uint32_t flags = GBM_BO_USE_RENDERING | GBM_BO_USE_LINEAR;
  STEP(1,
       gb && gbm_device_get_fd(gb) == 4 &&
           !drmGetCap(4, DRM_CAP_PRIME, &caps) &&
           (hm.detail = caps, (caps & 3) == 3),
       65);
  STEP(2, gbm_device_is_format_supported(gb, hm.format, flags), 66);
  struct gbm_bo *bo, *other;
  STEP(3, (bo = gbm_bo_create(gb, 256, 256, hm.format, flags)), 25);
  STEP(4, shape34(bo, &a), 67);
  STEP(5, export34(bo, &a), 62);
  STEP(6, valid34(&a), 68);
  STEP(7, map34(&a, 1), 61);
  STEP(8, (pattern34(&a, NULL), 1), 61);
  STEP(9, release34(&a, 1), 69);
  struct gbm_import_fd_modifier_data data = {.width = 256,
                                             .height = 256,
                                             .format = hm.format,
                                             .num_fds = 1,
                                             .fds = {a.fd},
                                             .strides = {(int)a.pitch},
                                             .modifier = DRM_FORMAT_MOD_LINEAR};
  STEP(10,
       (other = gbm_bo_import(gb, GBM_BO_IMPORT_FD_MODIFIER, &data,
                              GBM_BO_USE_RENDERING)),
       26);
  STEP(11,
       shape34(other, &b) && b.pitch == a.pitch && export34(other, &b) &&
           valid34(&b),
       68);
  STEP(12, map34(&b, 0), 63);
  STEP(13, (pattern34(&b, (unsigned char *)rgba), 1), 63);
  STEP(14, release34(&b, 0), 69);
  STEP(15,
       (close(b.fd) == 0 && (gbm_bo_destroy(other), close(a.fd) == 0) &&
        (gbm_bo_destroy(bo), hm.fd = 0, 1)),
       70);
  return 0;
}
#ifndef FIXTURE34
#include "display34.h"
static int roundtrip34(void) {
  if (!begin33(23, 8, 0))
    return 0;
  rec.format = GBM_FORMAT_XRGB8888;
  int rc = loop34();
  if (rc)
    return finish33(rc);
  if (!mark34(16, 0, 0))
    return finish33(28);
  int good = verify33();
  if (!mark34(16, good ? 1 : 2, reason33)) {
    reason33 = 28;
    return 0;
  }
  return good;
}
#endif
