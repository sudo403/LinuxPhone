// Offscreen diagnostic. No KMS, no device discovery, no inherited control FDs.
#define _GNU_SOURCE
#include "gpu_ipc.h"
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <gbm.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <time.h>
#include <unistd.h>
#include <xf86drm.h>
static struct ipc02 *box;
static uint64_t us(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1000000ull + t.tv_nsec / 1000;
}
static void msg(const char *fmt, ...) {
  unsigned i = box->messages;
  if (i >= 48)
    return;
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(box->log[i], 780, fmt, ap);
  va_end(ap);
  box->messages = i + 1;
#ifdef OFFLINE_GL
  puts(box->log[i]);
#endif
}
static void extensions(const char *label, const char *v) {
  if (!v)
    return;
  for (size_t i = 0; i < strlen(v); i += 680)
    msg("%s+%zu %.680s", label, i, v + i);
}
static GLenum first_gl;
static EGLint first_egl = EGL_SUCCESS;
static int reason33;
static int glcheck33(int reason) {
  GLenum err=glGetError();
  if(err && !first_gl){ first_gl=err; reason33=reason; }
  return err!=GL_NO_ERROR;
}
static int fail(const char *what) {
  if(first_egl==EGL_SUCCESS)first_egl=eglGetError();
  if(eglGetCurrentContext()!=EGL_NO_CONTEXT)glcheck33(reason33);
  msg("FAIL %s reason=%d stage=%d EGL=0x%x GL=0x%x",what,reason33,box->stage,first_egl,first_gl);
  return 3;
}
#ifndef OFFLINE_GL
// Linux uapi/drm/panfrost_drm.h: ioctl 0x04, immutable features 0,1,2.
struct param02 {
  uint32_t param, pad;
  uint64_t value;
};
static int probe(int fd) {
  struct stat st;
  if (fstat(fd, &st) || !S_ISCHR(st.st_mode) || major(st.st_rdev) != 226 ||
      minor(st.st_rdev) != box->node || box->node < 128 || box->node > 135)
    return 0;
  drmVersionPtr v = drmGetVersion(fd);
  if (!v)
    return 0;
  int ok = v->name && !strcmp(v->name, "panfrost");
  msg("driver=%s version=%d.%d renderD%u", v->name, v->version_major,
      v->version_minor, box->node);
  drmFreeVersion(v);
  if (!ok)
    return 0;
  struct param02 p[3] = {{0, 0, 0}, {1, 0, 0}, {2, 0, 0}};
  for (int i = 0; i < 3; i++)
    if (ioctl(fd, DRM_IOWR(DRM_COMMAND_BASE + 4, struct param02), p + i))
      return 0;
  box->cores = __builtin_popcountll(p[2].value);
  msg("id=%#x revision=%#x shader_present=%#llx cores=%d", (unsigned)p[0].value,
      (unsigned)p[1].value, (unsigned long long)p[2].value, box->cores);
  return p[0].value == 0x9202 && box->cores > 0;
}
static long long jobs(void) {
  char path[128];
  snprintf(path, sizeof path, "/sys/class/drm/renderD%u/device/nura_jobs",
           box->node);
  FILE *f = fopen(path, "r");
  long long n = -1;
  if (f) {
    if (fscanf(f, "%lld", &n) != 1)
      n = -1;
    fclose(f);
  }
  return n;
}
#endif
static GLuint shader(GLenum type, const char *src) {
  GLuint sh = glCreateShader(type);
  glShaderSource(sh, 1, &src, NULL);
  glCompileShader(sh);
  GLint ok;
  glGetShaderiv(sh, GL_COMPILE_STATUS, &ok);
  if (!ok) {
    char b[400] = {0};
    glGetShaderInfoLog(sh, sizeof b, NULL, b);
    msg("shader %x %s", type, b);
    return 0;
  }
  return sh;
}
static GLuint fbo[2], surface[2], program, texture;
static struct gbm_device *gb;
static EGLDisplay display = EGL_NO_DISPLAY;
static EGLContext ctx = EGL_NO_CONTEXT;
static unsigned char checker[16 * 16];
static int software;
static void init_checker(void) {
  for (int i = 0; i < 256; i++)
    checker[i] = ((i / 4 ^ i / 64) & 1) ? 86 : 255;
}
static int start(void) {
  init_checker();
#if defined(OFFLINE_GL) && defined(NURA_PROBE)
  const char*inject33=getenv("NI33_INJECT");
  if(inject33&&!strcmp(inject33,"egl")){reason33=33;return fail("injected display");}
#endif
  reason33=31;
  box->stage = 1;
#ifdef OFFLINE_GL
  display = eglGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, NULL, NULL);
#else
  if (!probe(4))
    return fail("DRM");
  reason33=32;
  gb = gbm_create_device(4);
  if (!gb)
    return fail("GBM");
  msg("GBM=%s", gbm_device_get_backend_name(gb));
  display = eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR, gb, NULL);
#endif
  EGLint ma, mi, n;
  EGLConfig cfg;
  box->stage = 2;
  reason33=33;
  if(display==EGL_NO_DISPLAY)return fail("display");
  reason33=34;
  if(!eglInitialize(display,&ma,&mi))return fail("eglInitialize");
  reason33=35;
  if(!eglBindAPI(EGL_OPENGL_ES_API))return fail("bindAPI");
  reason33=36;
  msg("EGL_VENDOR=%s EGL_VERSION=%s", eglQueryString(display, EGL_VENDOR),
      eglQueryString(display, EGL_VERSION));
  const char *ext = eglQueryString(display, EGL_EXTENSIONS);
  extensions("EGL", ext);
  if (!ext || !strstr(ext, "EGL_KHR_surfaceless_context"))
    return fail("surfaceless");
  EGLint attr[] = {EGL_SURFACE_TYPE,
#ifdef OFFLINE_GL
                   EGL_PBUFFER_BIT,
#else
                   EGL_WINDOW_BIT,
#endif
                   EGL_RENDERABLE_TYPE,
                   EGL_OPENGL_ES2_BIT,
                   EGL_RED_SIZE,
                   8,
                   EGL_GREEN_SIZE,
                   8,
                   EGL_BLUE_SIZE,
                   8,
                   EGL_NONE};
  reason33=37;
  if (!eglChooseConfig(display, attr, &cfg, 1, &n) || n != 1)
    return fail("config");
  EGLint ver[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
  reason33=38;
  ctx = eglCreateContext(display, cfg, EGL_NO_CONTEXT, ver);
  if(ctx==EGL_NO_CONTEXT)return fail("createContext");
  reason33=39;
  if (!eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, ctx))
    return fail("context");
  box->stage = 3; reason33=40;
  const char *r = (const char *)glGetString(GL_RENDERER);
  if (!r)
    return fail("renderer");
  msg("GL_VENDOR=%s GL_RENDERER=%s GL_VERSION=%s", glGetString(GL_VENDOR), r,
      glGetString(GL_VERSION));
  extensions("GL", (const char *)glGetString(GL_EXTENSIONS));
  software = strcasestr(r, "llvmpipe") || strcasestr(r, "softpipe") ||
             strcasestr(r, "swrast") || strcasestr(r, "software") ||
             strcasestr(r, "swiftshader");
#ifndef OFFLINE_GL
  if (software) {
    msg("SOFTWARE");
    return 4;
  }
  if (!strcasestr(r, "G78") || !strcasestr(r, "Panfrost"))
    return fail("unverified renderer");
#else
  software = 1;
#endif
#if defined(OFFLINE_GL) && defined(NURA_PROBE)
  if(inject33&&!strcmp(inject33,"gles")){
    glEnable(0xdead);
    if(glcheck33(47))return fail("injected GLES");
  }
#endif
  reason33=41;
  GLuint vs =
      shader(GL_VERTEX_SHADER,
             "attribute vec2 pos;attribute vec4 color;attribute vec2 "
             "uv;varying vec4 c;varying vec2 tc;void "
             "main(){gl_Position=vec4(pos/128.-1.,0.,1.);c=color;tc=uv;}");
  if (glcheck33(41)||!vs) return fail("vertex");
  reason33=42;
  GLuint fs =
      shader(GL_FRAGMENT_SHADER,
             "precision mediump float;varying vec4 c;varying vec2 tc;uniform "
             "sampler2D tex;void "
             "main(){gl_FragColor=vec4(c.rgb*texture2D(tex,tc).r,c.a);}");
  if (glcheck33(42)||!fs)
    return fail("shader");
  reason33=43;
  program = glCreateProgram();
  glAttachShader(program, vs);
  glAttachShader(program, fs);
  glBindAttribLocation(program, 0, "pos");
  glBindAttribLocation(program, 1, "color");
  glBindAttribLocation(program, 2, "uv");
  glLinkProgram(program);
  GLint ok;
  glGetProgramiv(program, GL_LINK_STATUS, &ok);
  glDeleteShader(vs);
  glDeleteShader(fs);
  if (glcheck33(43)||!ok)
    return fail("link");
  glUseProgram(program);
  if(glcheck33(43))return fail("program");
  reason33=44;
  glGenTextures(2, surface);
  glGenFramebuffers(2, fbo);
  for (int i = 0; i < 2; i++) {
    glBindTexture(GL_TEXTURE_2D, surface[i]);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, SIDE, SIDE, 0, GL_RGBA,
                 GL_UNSIGNED_BYTE, NULL);
    if(glcheck33(44))return fail("surface");
    reason33=45;
    glBindFramebuffer(GL_FRAMEBUFFER, fbo[i]);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D,
                           surface[i], 0);
    if (glcheck33(45)||glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
      return fail("FBO");
  }
  reason33=46;
  glGenTextures(1, &texture);
  glBindTexture(GL_TEXTURE_2D, texture);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, 16, 16, 0, GL_LUMINANCE,
               GL_UNSIGNED_BYTE, checker);
  if(glcheck33(46))return fail("texture");
  reason33=47;
  glViewport(0, 0, SIDE, SIDE);
  glEnable(GL_BLEND);
  glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
  for (int i = 0; i < 3; i++)
    glEnableVertexAttribArray(i);
  if(glcheck33(47))return fail("setup");
  reason33=0;
  return 0;
}
struct vertex {
  float x, y, r, g, b, a, u, v;
};
static struct vertex verts[4096];
static int count;
static unsigned char rgba[PX][4];
static struct vertex vertex(float x, float y, unsigned c, int a) {
  return (struct vertex){x,
                         y,
                         (c >> 16 & 255) / 255.f,
                         (c >> 8 & 255) / 255.f,
                         (c & 255) / 255.f,
                         a / 255.f,
                         0,
                         0};
}
static void tri(struct vertex a, struct vertex b, struct vertex c) {
  if (count > 4093)
    abort();
  verts[count++] = a;
  verts[count++] = b;
  verts[count++] = c;
}
static void quad(int x, int y, int w, int h, unsigned color, int alpha,
                 int texture_on) {
  struct vertex a = vertex(x, y, color, alpha), b = a, c = a, d = a;
  b.x += w;
  c.x += w;
  c.y += h;
  d.y += h;
  if (texture_on)
    b.u = c.u = c.v = d.v = 1;
  tri(a, b, c);
  tri(a, c, d);
}
static void scene(int n) {
  count = 0;
  int k = n % 24;
  const unsigned cyan = 0x60e6d2, sky = 0x70bcff, gold = 0xffc179;
  switch (n / 24) {
  case 0:
    quad(17, 164, 222, 75, 0x195059, 255, 0);
    for (int i = 0; i < 8; i++) {
      int x = 17 + i % 2 * 115, y = 12 + i / 2 * 38;
      quad(x, y, 107, 32, 0x243947, 255, 0);
      quad(x + 7, y + 8, 16, 16, cyan, 255, 0);
    }
    break;
  case 1:
    for (int i = -1; i < 8; i++)
      quad(10, i * 42 + k * 2, 236, 35, i % 2 ? sky : cyan, 195, 0);
    break;
  case 2:
    for (int i = 0; i < 60; i++)
      quad(8 + i * 4, 19, 3, 109 + 80 * sinf(.2f * (k + i)), cyan, 230, 0);
    break;
  case 3:
    for (int i = 0; i < 5; i++)
      for (int j = 0; j < k + 1; j++)
        quad(j * 10, 29 + i * 46 + 18 * sinf(.3f * j + i), 11, 8,
             i % 2 ? gold : sky, 255, 0);
    break;
  case 4: {
    float a = k * .262f;
    struct vertex v[8];
    for (int i = 0; i < 8; i++) {
      float x = (i & 1) ? 1 : -1, y = (i & 2) ? 1 : -1, z = (i & 4) ? 1 : -1;
      float dx = x * cosf(a) - z * sinf(a), dz = z * cosf(a) + x * sinf(a);
      float scale = 230 / (4.8f + dz * .88f - y * .48f);
      v[i] = vertex(128 + dx * scale, 128 + (.88f * y + .48f * dz) * scale,
                    i & 1 ? cyan : sky, 135);
    }
    const int face[6][4] = {{0, 1, 3, 2}, {4, 5, 7, 6}, {0, 1, 5, 4},
                            {2, 3, 7, 6}, {0, 2, 6, 4}, {1, 3, 7, 5}};
    for (int i = 0; i < 6; i++) {
      const int *q = face[i];
      tri(v[q[0]], v[q[1]], v[q[2]]);
      tri(v[q[0]], v[q[2]], v[q[3]]);
    }
    break;
  }
  case 5:
    quad(16 + k, 24, 200, 200, cyan, 255, 1);
    break;
  case 6:
    for (int i = 0; i < 9; i++)
      quad(i * 16, 12 + (i * 13 + k) % 120, 104, 104, i % 2 ? gold : sky, 108,
           0);
    break;
  case 7:
    tri(vertex(0, 0, cyan, 255), vertex(256, 0, gold, 255),
        vertex(0, 256, sky, 255));
    tri(vertex(256, 256, cyan, 255), vertex(256, 0, gold, 255),
        vertex(0, 256, sky, 255));
    break;
  case 8: {
    const int font[4][7] = {{17, 25, 25, 21, 19, 19, 17},
                            {17, 17, 17, 17, 17, 17, 14},
                            {30, 17, 17, 30, 20, 18, 17},
                            {14, 17, 17, 31, 17, 17, 17}};
    for (int i = 0; i < 4; i++)
      for (int y = 0; y < 7; y++)
        for (int x = 0; x < 5; x++)
          if (font[i][y] & (16 >> x))
            quad(14 + i * 58 + x * 10, 155 - y * 10, 10, 10, cyan, 255, 0);
    break;
  }
  default:
    for (int i = 0; i < 96; i++)
      quad(124 + 100 * sinf(i + .12f * k), 124 + 100 * cosf(i * 3 + .2f * k), 7,
           7, i % 2 ? sky : cyan, 185, 0);
  }
}
static void sw(void) {
  for (int i = 0; i < PX; i++) {
    rgba[i][0] = 9;
    rgba[i][1] = 15;
    rgba[i][2] = 21;
  }
  for (int t = 0; t < count; t += 3) {
    struct vertex a = verts[t], b = verts[t + 1], c = verts[t + 2];
    float det = (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y);
    if (fabsf(det) < .0001f)
      continue;
    int x0 = fmaxf(0, fminf(a.x, fminf(b.x, c.x))),
        x1 = fminf(256, ceilf(fmaxf(a.x, fmaxf(b.x, c.x))));
    int y0 = fmaxf(0, fminf(a.y, fminf(b.y, c.y))),
        y1 = fminf(256, ceilf(fmaxf(a.y, fmaxf(b.y, c.y))));
    for (int y = y0; y < y1; y++)
      for (int x = x0; x < x1; x++) {
        float u = ((b.y - c.y) * (x + .5f - c.x) +
                   (c.x - b.x) * (y + .5f - c.y)) /
                  det,
              v = ((c.y - a.y) * (x + .5f - c.x) +
                   (a.x - c.x) * (y + .5f - c.y)) /
                  det,
              w = 1 - u - v;
        if (u < 0 || v < 0 || w < 0)
          continue;
        int tx = (int)(16 * (a.u * u + b.u * v + c.u * w)) & 15,
            ty = (int)(16 * (a.v * u + b.v * v + c.v * w)) & 15;
        unsigned char *p = rgba[y * SIDE + x];
        float l = checker[ty * 16 + tx];
#define MIX(i, ch)                                                             \
  p[i] = fminf(255,                                                            \
               p[i] * (1 - a.a) + a.a * l * (u * a.ch + v * b.ch + w * c.ch))
        MIX(0, r);
        MIX(1, g);
        MIX(2, b);
#undef MIX
      }
  }
}
static int hw(int n) {
  glBindFramebuffer(GL_FRAMEBUFFER, fbo[n % 2]);
  if(glcheck33(51))return 0;
  glClearColor(9 / 255.f, 15 / 255.f, 21 / 255.f, 1);
  glClear(GL_COLOR_BUFFER_BIT);
  if(glcheck33(52))return 0;
  glVertexAttribPointer(0, 2, GL_FLOAT, 0, sizeof *verts, &verts[0].x);
  glVertexAttribPointer(1, 4, GL_FLOAT, 0, sizeof *verts, &verts[0].r);
  glVertexAttribPointer(2, 2, GL_FLOAT, 0, sizeof *verts, &verts[0].u);
  if(glcheck33(53))return 0;
  glDrawArrays(GL_TRIANGLES, 0, count);
  if(glcheck33(54))return 0;
  glFinish();
  return !glcheck33(55);
}
static int publish(int n, int hw) {
  if (hw) {
    glReadPixels(0, 0, SIDE, SIDE, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
    if (glcheck33(56))
      return 0;
  }
  if (box->published == box->consumed) {
    for (int i = 0; i < PX; i++)
      box->pixels[i] =
          ((unsigned)rgba[i][0] << 16) | (rgba[i][1] << 8) | rgba[i][2];
    box->published = n + 1;
  }
  return 1;
}
#ifdef NURA_PROBE
#include "mobile/render33.h"
#endif
static int diagnostic(void) {
  box->stage = 4;
#ifndef OFFLINE_GL
  long long first = jobs();
  if (first < 0){reason33=22;return fail("nura_jobs");}
#endif
  for (int n = 0; n < 12; n++) {
    if (box->stop)
      return 5;
    count = 0;
    unsigned color = n % 3 == 0 ? 0xff0000 : n % 3 == 1 ? 0x00ff00 : 0x0000ff;
    tri(vertex(8, 8, color, 255), vertex(248, 8, color, 255),
        vertex(128, 248, color, 255));
#ifdef NURA_PROBE
    if(!begin33(11+n,7,n))return 5;
    if(!hw(n)||!publish(n,1)){ finish33(reason33);return fail("render"); }
#ifndef OFFLINE_GL
    if(n==11 && jobs()-first<12)reason33=58;
#endif
    if(!verify33())return fail("validation");
#else
    if (!hw(n)||!publish(n, 1))
      return fail("readback");
    for (int y = 0; y < 256; y++)
      for (int x = 0; x < 256; x++) {
        int dx = abs(2 * x + 1 - 256), dy = 2 * y + 1;
        if (abs(dx * 2 + dy - 496) < 5 || abs(dy - 16) < 3)
          continue;
        int inside = dy >= 16 && dx * 2 + dy < 496;
        for (int j = 0; j < 3; j++) {
          int expected = inside ? (j == n % 3 ? 255 : 0) : 9 + 6 * j;
          if (abs(rgba[256 * y + x][j] - expected) > 2) {
            unsigned char *pixel = rgba[256*y+x];
            reason33=57;
            msg("frame=%d x=%d y=%d channel=%d expected=%d got=%u,%u,%u,%u fbo=%u checker0=%u",
                n,x,y,j,expected,pixel[0],pixel[1],pixel[2],pixel[3],fbo[n%2],checker[0]);
            return fail("readback mismatch");
          }
        }
      }
#endif
    usleep(100000);
  }
#ifndef OFFLINE_GL
  long long last = jobs();
  msg("completed_before=%lld completed_after=%lld frames=12", first, last);
  if (last - first < 12){
    reason33=58;
    return fail("no job evidence");
  }
#endif
  msg("readback=PASS frames=12 renderer=%s",
      software ? "SOFTWARE" : "HARDWARE");
  return software ? 4 : 2;
}
static int compare(const void *a, const void *b) {
  return *(const int *)a - *(const int *)b;
}
static long long cpu_us(void) {
  struct timespec t;
  clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t);
  return t.tv_sec * 1000000ll + t.tv_nsec / 1000;
}
static int run(int hw_on) {
  box->stage = 5;
  int times[240];
  struct result02 *r = &box->r;
  int64_t start = cpu_us(), total = 0, wall = us();
  for (int i = 0; i < 240; i++) {
    if (box->stop)
      return 5;
    uint64_t a = us();
    scene(i);
    uint64_t b = us();
    if (hw_on) {
      if(!hw(i))return fail("benchmark GL");
    }
    else
      sw();
    uint64_t c = us();
    if (!publish(i, hw_on))
      return fail("benchmark");
    uint64_t d = us();
    box->frame_us[i] = times[i] = d - a;
    r->prep += b - a;
    r->draw += c - b;
    r->copy += d - c;
    total += times[i];
    r->missed += times[i] > 1000000 / (int)box->target;
    if (times[i] < 1000000 / (int)box->target)
      usleep(1000000 / box->target - times[i]);
  }
  uint64_t elapsed = us() - wall;
  r->cpu = (cpu_us() - start) * 100 / (elapsed + 1);
  msg("paced backend=%s duration_us=%llu frames=240 fps10=%u",
      hw_on ? "GLES" : "CPU", (unsigned long long)elapsed,
      (unsigned)(2400000000ULL / (elapsed + 1)));
  qsort(times, 240, sizeof(int), compare);
  r->count = 240;
  r->avg = total / 240;
  r->min = times[0];
  r->p50 = times[119];
  r->p95 = times[227];
  r->p99 = times[237];
  r->max = times[239];
  r->low = 30000000 / (times[237] + times[238] + times[239] + 1);
  r->prep /= 240;
  r->draw /= 240;
  r->copy /= 240;
  struct rusage ru = {0};
  getrusage(RUSAGE_SELF, &ru);
  r->rss = ru.ru_maxrss;
  return hw_on && software ? 4 : 2;
}
#include "gl_ui.h"
static int main02(void) {
  init_checker();
  if (box->command == RUN_CPU)
    return run(0);
  int v = start();
  if (v)
    return v;
  int rc = diagnostic();
  if ((rc == 2 || (software && rc == 4)) && box->command != CHECK_G78)
    rc = box->command == PLAY_GLES ? compose02() : run(1);
  glDeleteTextures(1, &texture);
  glDeleteTextures(2, surface);
  glDeleteFramebuffers(2, fbo);
  glDeleteProgram(program);
  eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
  eglDestroyContext(display, ctx);
  eglTerminate(display);
  if (gb)
    gbm_device_destroy(gb);
  return rc;
}
int main(int argc, char **argv) {
#ifdef OFFLINE_GL
  static struct ipc02 test;
  box = &test;
  box->target = 60;
  box->command = argc == 2 && argv[1][0] == 'c' ? RUN_CPU : RUN_GLES;
  int rc = main02();
  printf("status=%d avg_us=%d p95=%d count=%d\n", rc, box->r.avg, box->r.p95,
         box->r.count);
  return rc == (box->command == RUN_CPU ? 2 : 4) && box->r.count == 240 ? 0 : 1;
#else
  (void)argc;
  (void)argv;
  struct stat st;
  if (fstat(3, &st) || !S_ISREG(st.st_mode) || st.st_size != sizeof *box)
    return 3;
  box = mmap(NULL, sizeof *box, PROT_READ | PROT_WRITE, MAP_SHARED, 3, 0);
  close(3);
  if (box == MAP_FAILED || box->magic != LAB_MAGIC ||
      (box->target != 30 && box->target != 60) || box->command < CHECK_G78 ||
      box->command > PLAY_GLES || getuid() != 65534)
    return 3;
  return main02();
#endif
}
