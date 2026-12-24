#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <assert.h>
#include <dlfcn.h>
#include <drm/panfrost_drm.h>
#include <fcntl.h>
#include <gbm.h>
#include <stdio.h>
#include <unistd.h>
#include <xf86drm.h>

int main(void) {
  int fd = open("/dev/null", O_RDWR);
  assert(fd >= 0);
  assert(!drmGetVersion(fd));
  void *dri = dlopen("/usr/lib/gbm/dri_gbm.so", RTLD_NOW | RTLD_LOCAL);
  if (!dri) {
    puts(dlerror());
    return 1;
  }
  assert(dlsym(dri, "gbmint_get_backend"));
  assert(!gbm_create_device(fd));
  assert(eglGetProcAddress("glCreateShader"));
  assert(eglQueryString(EGL_NO_DISPLAY, EGL_EXTENSIONS));
  assert(!eglInitialize(EGL_NO_DISPLAY, NULL, NULL));
  assert(eglGetError() == EGL_BAD_DISPLAY);
  assert(!glGetString(GL_RENDERER));
  close(fd);
  puts("ARM64 GBM DRI dlopen OK, EGL / GLES entry points OK, invalid DRM and "
       "EGL rejected");
  return 0;
}
