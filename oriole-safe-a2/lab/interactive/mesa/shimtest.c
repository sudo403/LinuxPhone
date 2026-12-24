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
static GLuint compile(GLenum t, const char *s) {
  GLuint sh = glCreateShader(t);
  glShaderSource(sh, 1, &s, NULL);
  glCompileShader(sh);
  GLint ok = 0;
  glGetShaderiv(sh, GL_COMPILE_STATUS, &ok);
  assert(ok);
  return sh;
}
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
  GLuint p = glCreateProgram();
  glAttachShader(
      p,
      compile(GL_VERTEX_SHADER,
              "attribute vec2 pos;void main(){gl_Position=vec4(pos,0.,1.);}"));
  glAttachShader(p, compile(GL_FRAGMENT_SHADER,
                            "precision mediump float;void "
                            "main(){gl_FragColor=vec4(1.,0.,0.,1.);}"));
  glBindAttribLocation(p, 0, "pos");
  glLinkProgram(p);
  GLint linked = 0;
  glGetProgramiv(p, GL_LINK_STATUS, &linked);
  assert(linked);
  puts("NOOP shader compile and link OK");
  GLuint rt, fb;
  glGenRenderbuffers(1, &rt);
  glBindRenderbuffer(GL_RENDERBUFFER, rt);
  glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA4, 32, 32);
  glGenFramebuffers(1, &fb);
  glBindFramebuffer(GL_FRAMEBUFFER, fb);
  glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                            GL_RENDERBUFFER, rt);
  assert(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
  puts("NOOP FBO OK");
  glViewport(0, 0, 32, 32);
  glUseProgram(p);
  const GLfloat verts[] = {-1, -1, 3, -1, -1, 3};
  glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, verts);
  glEnableVertexAttribArray(0);
  glDrawArrays(GL_TRIANGLES, 0, 3);
  unsigned char rgba[4] = {0};
  glReadPixels(16, 16, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
  printf("NOOP readback %u %u %u %u, err=0x%x\n", rgba[0], rgba[1], rgba[2],
         rgba[3], glGetError());
  assert(!(rgba[0] == 255 && rgba[1] == 0 && rgba[2] == 0 && rgba[3] == 255));
  puts("NOOP rejected: GPU did not render expected red");
  return 0;
}
