#define _GNU_SOURCE
#include <dlfcn.h>
#include <setjmp.h>
#include <signal.h>
#include <stdint.h>
#include <ucontext.h>
#include <unistd.h>
static sigjmp_buf target;
static uintptr_t pc, ctxzero;
static void trap(int sig, siginfo_t *info, void *c) {
  ucontext_t *u = c;
  pc = u->uc_mcontext.pc;
  ctxzero = !u->uc_mcontext.regs[27];
  siglongjmp(target, 1);
}
/* This test runs only under the Mesa DRM no-op shim, never in the RAM kit. */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <assert.h>
#include <fcntl.h>
#include <gbm.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int main(void) {
  setbuf(stdout, NULL);
  int fd = open("/dev/dri/renderD128", O_RDWR);
  assert(fd >= 0);
  struct gbm_device *gbm = gbm_create_device(fd);
  assert(gbm);
  EGLDisplay d = eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR, gbm, NULL);
  assert(d != EGL_NO_DISPLAY);
  assert(eglInitialize(d, NULL, NULL));
  printf("NOOP EGL %s %s\n", eglQueryString(d, EGL_VENDOR),
         eglQueryString(d, EGL_VERSION));
  EGLint attr[] = {EGL_SURFACE_TYPE, EGL_WINDOW_BIT, EGL_RENDERABLE_TYPE,
                   EGL_OPENGL_ES2_BIT, EGL_NONE};
  EGLConfig cfg;
  EGLint n;
  assert(eglChooseConfig(d, attr, &cfg, 1, &n) && n == 1);
  EGLint ca[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
  EGLContext c = eglCreateContext(d, cfg, EGL_NO_CONTEXT, ca);
  assert(c != EGL_NO_CONTEXT);
  assert(eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, c));
  printf("NOOP GL %s %s %s\n", glGetString(GL_VENDOR), glGetString(GL_RENDERER),
         glGetString(GL_VERSION));
  assert(strstr((const char *)glGetString(GL_RENDERER), "Mali-G78"));
  puts("H03");
  struct gbm_bo *b = gbm_bo_create(gbm, 256, 256, GBM_FORMAT_XRGB8888,
                                   GBM_BO_USE_LINEAR | GBM_BO_USE_RENDERING);
  assert(b);
  printf("H04 stride=%u modifier=%llu\n", gbm_bo_get_stride(b),
         (unsigned long long)gbm_bo_get_modifier(b));
  void *map = NULL;
  uint32_t stride = 0;
  struct sigaction sa = {.sa_sigaction = trap, .sa_flags = SA_SIGINFO};
  sigaction(SIGSEGV, &sa, NULL);
  if (sigsetjmp(target, 1)) {
    Dl_info d;
    dladdr((void *)pc, &d);
    printf("fault module=%s symbol=%s offset=%lx null-context=%d\n",
           d.dli_fname, d.dli_sname, pc - (uintptr_t)d.dli_saddr, (int)ctxzero);
    return 139;
  }
  unsigned char *v =
      gbm_bo_map(b, 0, 0, 256, 256, GBM_BO_TRANSFER_WRITE, &stride, &map);
  printf("H05 ok=%d\n", v != NULL);
  if (!v)
    return 1;
  memset(v, 42, 256 * stride);
  gbm_bo_unmap(b, map);
  printf("H07 fd=%d\n", gbm_bo_get_fd(b));
}
