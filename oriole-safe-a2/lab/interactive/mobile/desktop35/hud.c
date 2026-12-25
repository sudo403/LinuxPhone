// Optional non-interactive Wayland HUD. No input, focus or exclusive zone.
#define _GNU_SOURCE
#include "layer.h"
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>
static struct wl_compositor *com;
static struct wl_shm *shm;
static struct zwlr_layer_shell_v1 *shell;
static int ready, busy;
static void global(void *d, struct wl_registry *r, uint32_t id, const char *k,
                   uint32_t v) {
#define BIND(t, x)                                                             \
  if (!strcmp(k, #t))                                                          \
  x = wl_registry_bind(r, id, &t##_interface, 1)
  BIND(wl_compositor, com);
  BIND(wl_shm, shm);
  BIND(zwlr_layer_shell_v1, shell);
}
static void gone(void *d, struct wl_registry *r, uint32_t id) {}
static void cfg(void *d, struct zwlr_layer_surface_v1 *l, uint32_t n,
                uint32_t w, uint32_t h) {
  zwlr_layer_surface_v1_ack_configure(l, n);
  ready = 1;
}
static void stop(void *d, struct zwlr_layer_surface_v1 *l) { exit(0); }
static void released(void *d, struct wl_buffer *b) { busy = 0; }
enum { W = 304, H = 23, L = W * H * 4 };
static void paint(uint32_t *p, const char *t) {
  static const char alphabet[] = "0123456789-FPSCGUTEMRA|.%";
  static const int glyph[] = {31599, 11415, 29671, 29647, 23497, 31183, 31215,
                              29257, 31727, 31695, 448,   31204, 31716, 31183,
                              31015, 31087, 23407, 29842, 31207, 24557, 31733,
                              11245, 9362,  2,     21157};
  for (int i = 0; i < W * H; i++)
    p[i] = 0xff102536;
  for (int x = 4; *t && x <= W - 7; t++, x += 8) {
    const char *g = strchr(alphabet, *t);
    if (!g)
      continue;
    for (int j = 0; j < 15; j++)
      if (glyph[g - alphabet] & (1 << (14 - j)))
        for (int k = 0; k < 4; k++)
          p[(6 + j / 3 * 2 + k / 2) * W + x + j % 3 * 2 + k % 2] = 0xff9afbdc;
  }
}
int main(void) {
  struct wl_display *d = wl_display_connect(NULL);
  if (!d)
    return 1;
  struct wl_registry *r = wl_display_get_registry(d);
  struct wl_registry_listener reg = {global, gone};
  wl_registry_add_listener(r, &reg, NULL);
  if (wl_display_roundtrip(d) < 0 || !com || !shm || !shell)
    return 2;
  int fd = memfd_create("hud", MFD_CLOEXEC);
  if (fd < 0 || ftruncate(fd, L))
    return 3;
  uint32_t *p = mmap(NULL, L, PROT_WRITE | PROT_READ, MAP_SHARED, fd, 0);
  if (p == MAP_FAILED)
    return 4;
  struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, L);
  close(fd);
  struct wl_buffer *b =
      wl_shm_pool_create_buffer(pool, 0, W, H, W * 4, WL_SHM_FORMAT_XRGB8888);
  struct wl_buffer_listener bl = {released};
  wl_buffer_add_listener(b, &bl, NULL);
  struct wl_surface *s = wl_compositor_create_surface(com);
  struct wl_region *empty = wl_compositor_create_region(com);
  wl_surface_set_input_region(s, empty);
  struct zwlr_layer_surface_v1 *l =
      zwlr_layer_shell_v1_get_layer_surface(shell, s, NULL, 2, "nura-metrics");
  struct zwlr_layer_surface_v1_listener ll = {cfg, stop};
  zwlr_layer_surface_v1_add_listener(l, &ll, NULL);
  zwlr_layer_surface_v1_set_size(l, W, H);
  zwlr_layer_surface_v1_set_anchor(l, 2);
  zwlr_layer_surface_v1_set_margin(l, 0, 0, 36, 0);
  wl_surface_commit(s);
  struct pollfd f[] = {{wl_display_get_fd(d), POLLIN, 0}, {0, POLLIN, 0}};
  char text[80] = {0};
  int dirty = 0;
  for (;;) {
    if (ready && !busy && dirty) {
      paint(p, text);
      wl_surface_attach(s, b, 0, 0);
      wl_surface_damage(s, 0, 0, W, H);
      wl_surface_commit(s);
      busy = 1;
      dirty = 0;
    }
    if (wl_display_flush(d) < 0 || poll(f, 2, -1) < 0)
      return 5;
    if (f[0].revents && wl_display_dispatch(d) < 0)
      return 6;
    if (f[1].revents) {
      if (!fgets(text, sizeof text, stdin))
        return 0;
      dirty = 1;
    }
  }
}
/* Unused v1 popup slot. The HUD has no popup objects. */
const struct wl_interface xdg_popup_interface = {.name="xdg_popup",.version=1};
