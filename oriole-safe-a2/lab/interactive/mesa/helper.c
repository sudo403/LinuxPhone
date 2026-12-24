/* Offline-only entry wrapper, no OFFLINE_GL, no changes to gpu.c. */
#define _GNU_SOURCE
#include "../gpu_ipc.h"
#include <EGL/egl.h>
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
static int fail_egl;
extern EGLBoolean __real_eglInitialize(EGLDisplay, EGLint *, EGLint *);
EGLBoolean __wrap_eglInitialize(EGLDisplay d, EGLint *ma, EGLint *mi) {
  return fail_egl ? __real_eglInitialize(EGL_NO_DISPLAY, ma, mi)
                  : __real_eglInitialize(d, ma, mi);
}

int helper_entry(int argc, char **argv);

int main(int argc, char **argv) {
  assert(argc == 2 && getuid() == 65534);
  int ipc = memfd_create("offline", 0);
  assert(ipc == 3 && ftruncate(3, sizeof(struct ipc02)) == 0);
  struct ipc02 *shared =
      mmap(NULL, sizeof(*shared), PROT_READ | PROT_WRITE, MAP_SHARED, 3, 0);
  assert(shared != MAP_FAILED);
  shared->magic = LAB_MAGIC;
  shared->target = 30;
  shared->node = 128;
  shared->command = CHECK_G78;
  int cpu = !strcmp(argv[1], "cpu");
  int cancel = !strcmp(argv[1], "cancel");
  fail_egl = !strcmp(argv[1], "egl");
  int no_gpu = cpu || cancel || !strcmp(argv[1], "absent");
  if (cpu || cancel) {
    shared->target = 60;
    shared->command = RUN_CPU;
    shared->stop = cancel;
  }
  int bad_id = !strcmp(argv[1], "wrong");
  int no_jobs = !strcmp(argv[1], "missing");
  assert(dup2(3, 4) == 4);
  int fd = open(no_gpu ? "/dev/null" : "/dev/dri/renderD128", O_RDWR);
  assert(fd > 4);
  assert(!close(4));
  assert(fcntl(fd, F_DUPFD, 4) == 4);
  close(fd);
  int rc = helper_entry(argc, argv);
  if (cpu || cancel) {
    printf("MOCK %s rc=%d count=%d\n", argv[1], rc, shared->r.count);
    assert(cancel ? rc == 5 && shared->r.count == 0
                  : rc == 2 && shared->r.count == 240 && shared->r.p95 > 0);
    return 0;
  }
  assert(rc == 3 && shared->messages > 0 && shared->messages <= 48);
  int expected = 0;
  for (unsigned i = 0; i < shared->messages; i++) {
    const char *s = shared->log[i];
    if (!strncmp(s, "GL+", 3) || !strncmp(s, "EGL+", 4))
      continue;
    printf("MOCK %s %s\n", argv[1], s);
    assert(!strstr(s, "readback=PASS"));
    if (strstr(s, (no_gpu || bad_id) ? "FAIL DRM"
                  : fail_egl         ? "FAIL eglInitialize"
                  : no_jobs          ? "FAIL nura_jobs"
                                     : "FAIL stale pixel"))
      expected = 1;
  }
  assert(expected);
  return 0;
}
