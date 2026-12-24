// Render into alternating RGBA8 attachments, keeping byte layout compatible
// with the CPU reference. Origin 0,0 is the first row returned by ReadPixels.
#include <linux/futex.h>
#include <sys/syscall.h>
struct point02 {
  GLfloat x, y, b, g, r, left, top, width, mask;
};
static struct point02 list02[6 * UI_MAX];
static int setup02(struct layer *p) {
  GLuint vs =
      shader(GL_VERTEX_SHADER,
             "attribute vec2 pos;attribute vec3 bgr;attribute vec4 field;"
             "varying highp vec3 color;varying highp vec4 f;"
             "void "
             "main(){gl_Position=vec4(pos/"
             "vec2(540.,1200.)-1.,0.,1.);color=bgr;f=field;}");
  GLuint fs = shader(
      GL_FRAGMENT_SHADER,
      "precision highp float;varying highp vec3 color;varying highp vec4 "
      "f;uniform sampler2D tex;"
      "void main(){vec2 xy=floor(gl_FragCoord.xy);float a=1.;"
      "if(f.w>-.5){float "
      "v=floor(f.w+.5)+(xy.y-floor(f.y+.5))*floor(f.z+.5)+xy.x-floor(f.x+.5);"
      "a=texture2D(tex,(vec2(mod(v,1024.),floor(v/1024.))+.5)/1024.).a;}"
      "else if(f.w< -1.5){a=floor(55.*(f.y+f.z-xy.y)/f.z)/256.;}"
      "gl_FragColor=vec4(color,a);}");
  if (!vs || !fs)
    return 0;
  glDeleteProgram(program);
  program = glCreateProgram();
  glAttachShader(program, vs);
  glAttachShader(program, fs);
  glBindAttribLocation(program, 0, "pos");
  glBindAttribLocation(program, 1, "bgr");
  glBindAttribLocation(program, 2, "field");
  glLinkProgram(program);
  glDeleteShader(vs);
  glDeleteShader(fs);
  GLint ok;
  glGetProgramiv(program, GL_LINK_STATUS, &ok);
  if (!ok)
    return 0;
  glUseProgram(program);
  for (int i = 0; i < 2; i++) {
    glBindTexture(GL_TEXTURE_2D, surface[i]);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, UI_W, UI_H, 0, GL_RGBA,
                 GL_UNSIGNED_BYTE, NULL);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo[i]);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
      return 0;
  }
  glBindTexture(GL_TEXTURE_2D, texture);
  glTexImage2D(GL_TEXTURE_2D, 0, GL_ALPHA, 1024, 1024, 0, GL_ALPHA,
               GL_UNSIGNED_BYTE, p->atlas);
  glViewport(0, 0, UI_W, UI_H);
  glVertexAttribPointer(0, 2, GL_FLOAT, 0, sizeof *list02, &list02[0].x);
  glVertexAttribPointer(1, 3, GL_FLOAT, 0, sizeof *list02, &list02[0].b);
  glVertexAttribPointer(2, 4, GL_FLOAT, 0, sizeof *list02, &list02[0].left);
  return glGetError() == GL_NO_ERROR;
}
static int render02(struct layer *p, int frame) {
  int n = p->count;
  if (n <= 0 || n > UI_MAX)
    return 0;
  for (int i = 0; i < n; i++) {
    struct piece a = p->pieces[i];
    struct point02 v = {a.x,
                        a.y,
                        (a.color & 255) / 255.f,
                        ((a.color >> 8) & 255) / 255.f,
                        ((a.color >> 16) & 255) / 255.f,
                        a.x,
                        a.y,
                        a.w,
                        a.mask};
    if (a.mask == -2) {
      v.top = a.origin;
      v.width = a.y + a.h - a.origin;
    }
    struct point02 *q = list02 + 6 * i;
    q[0] = q[1] = q[2] = q[3] = q[4] = q[5] = v;
    q[1].x += a.w;
    q[2].x += a.w;
    q[2].y += a.h;
    q[4] = q[2];
    q[5].y += a.h;
  }
  glBindFramebuffer(GL_FRAMEBUFFER, fbo[frame & 1]);
  glClearColor(0, 0, 0, 0);
  glClear(GL_COLOR_BUFFER_BIT);
  glDrawArrays(GL_TRIANGLES, 0, n * 6);
  glReadPixels(0, 0, UI_W, UI_H, GL_RGBA, GL_UNSIGNED_BYTE, p->pixels);
  return glGetError() == GL_NO_ERROR;
}
static int compose02(void) {
  struct layer *p = &box->ui;
  if (!setup02(p))
    return fail("UI shader/FBO");
  int frames = 0;
  box->stage = 6;
  uint64_t start = us();
  while (!box->stop && us() - start < 12000000) {
    int seq = p->request;
    if (seq == p->done) {
      struct timespec t = {0, 50000000};
      syscall(SYS_futex, &p->request, FUTEX_WAIT, seq, &t, NULL, 0);
      continue;
    }
    uint64_t a = us();
    if (!render02(p, seq))
      return fail("UI readback");
    frames++;
    if (frames == 1 || frames % 20 == 0)
      msg("UI seq=%d GLES_us=%llu pieces=%d", seq,
          (unsigned long long)(us() - a), p->count);
    p->done = seq;
    syscall(SYS_futex, &p->done, FUTEX_WAKE, 1, NULL, NULL, 0);
  }
  msg("UI offscreen_frames=%d", frames);
  return box->stop ? 5 : frames ? 2 : 3;
}
