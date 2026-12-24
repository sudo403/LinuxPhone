#define OFFLINE_GL
#define main other_main
#include "gpu.c"
#undef main
#include <assert.h>
int main(void) {
  static struct ipc02 b;
  static uint32_t ref[UI_H][UI_W];
  box = &b;
  for (int i = 0; i < 256; i++)
    checker[i] = 255;
  assert(!start() && software);
  int checked = 0;
  for (int page = 0; page < 19; page++) {
    char path[40];
    snprintf(path, sizeof path, "%02d.scene", page);
    FILE *file = fopen(path, "rb");
    if (!file)
      continue;
    struct layer *p = &box->ui;
    assert(fread(p, 1, sizeof *p, file) == sizeof *p);
    fclose(file);
    if (!checked)
      assert(setup02(p));
    assert(render02(p, checked));
    snprintf(path, sizeof path, "%02d.raw", page);
    file = fopen(path, "rb");
    assert(file && fread(ref, 1, sizeof ref, file) == sizeof ref);
    fclose(file);
    int bad = 0, peak = 0;
    for (int i = 0; i < UI_H; i++)
      for (int j = 0; j < UI_W; j++)
        for (int k = 0; k < 24; k += 8) {
          int a = p->pixels[i][j] >> k & 255, d = ref[i][j] >> k & 255;
          int delta = abs(a - d);
          if (delta > peak)
            peak = delta;
          if (delta > 4)
            bad++;
        }
    printf("UI app=%02d primitives=%d peak=%d error_channels=%d\n", page,
           p->count, peak, bad);
    fflush(stdout);
    assert(!bad);
    checked++;
  }
  assert(checked == 12);
  glDeleteTextures(1, &texture);
  glDeleteTextures(2, surface);
  glDeleteFramebuffers(2, fbo);
  glDeleteProgram(program);
  eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
  eglDestroyContext(display, ctx);
  eglTerminate(display);
}
