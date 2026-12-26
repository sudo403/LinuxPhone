// Fixed GLES2 scene. Production builds have no entry point or EGL setup here.
#include <GLES2/gl2.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>

static int64_t now_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) return -1;
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}
static GLuint shader(GLenum kind, const char *src) {
    GLuint sh = glCreateShader(kind);
    glShaderSource(sh, 1, &src, NULL);
    glCompileShader(sh);
    GLint ok = 0;
    glGetShaderiv(sh, GL_COMPILE_STATUS, &ok);
    if (!ok) { glDeleteShader(sh); return 0; }
    return sh;
}
// Caller owns a fresh 256x256 pbuffer and a separate deadline watchdog.
int scene38(int (*permit)(void)) {
    int64_t t = now_ns();
    if (t < 0 || !permit || !permit()) return -1;
    GLuint vs = shader(GL_VERTEX_SHADER,
        "attribute vec2 pos; void main(){gl_Position=vec4(pos,0.,1.);}");
    GLuint fs = shader(GL_FRAGMENT_SHADER,
        "precision mediump float; uniform float k; void main(){vec2 p=gl_FragCoord.xy/256.;"
        "gl_FragColor=vec4(p.x,p.y,0.5+0.4*sin(12.*p.x+k),1.);}");
    GLuint program = glCreateProgram();
    int result = -2;
    if (!vs || !fs || !program) goto done;
    glAttachShader(program, vs);
    glAttachShader(program, fs);
    glBindAttribLocation(program, 0, "pos");
    glLinkProgram(program);
    GLint ok = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    if (!ok) goto done;
    glUseProgram(program);
    glViewport(0, 0, 256, 256);
    GLfloat xy[] = {-1,-1, 3,-1, -1,3};
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, xy);
    glEnableVertexAttribArray(0);
    for (int i=0; i<60; ++i) {
        int64_t n = now_ns();
        if (n<t || n-t>=3000000000LL || !permit()) { result=-3; goto done; }
        glUniform1f(glGetUniformLocation(program, "k"), i*0.1f);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        glFinish();
        if (glGetError()!=GL_NO_ERROR) goto done;
        usleep(33333);
    }
    GLubyte pixel[4];
    glReadPixels(128,128,1,1,GL_RGBA,GL_UNSIGNED_BYTE,pixel);
    if (glGetError()==GL_NO_ERROR && pixel[0]>=124 && pixel[0]<=132 &&
        pixel[1]>=124 && pixel[1]<=132 && now_ns()-t<3000000000LL) result=60;
done:
    glDisableVertexAttribArray(0);
    glUseProgram(0);
    glDeleteProgram(program);
    glDeleteShader(vs);
    glDeleteShader(fs);
    return result;
}

#ifdef HOST_MESA_TEST
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <EGL/egl.h>
#include <stdio.h>
static int remaining;
static int permit(void) { return --remaining>=0; }
int main(void) {
    setenv("LIBGL_ALWAYS_SOFTWARE","1",1);
    setenv("EGL_PLATFORM","surfaceless",1);
    alarm(9);
    EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLConfig config;
    EGLint count;
    EGLint cfg[] = {EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,
                    EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_NONE};
    EGLint size[] = {EGL_WIDTH,256,EGL_HEIGHT,256,EGL_NONE};
    EGLint version[] = {EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
    assert(eglInitialize(d,NULL,NULL) && eglChooseConfig(d,cfg,&config,1,&count) && count);
    EGLContext c=eglCreateContext(d,config,EGL_NO_CONTEXT,version);
    EGLSurface s=eglCreatePbufferSurface(d,config,size);
    assert(eglMakeCurrent(d,s,s,c));
    assert(strstr((const char *)glGetString(GL_RENDERER),"llvmpipe"));
    remaining=4;
    assert(scene38(permit)==-3);
    remaining=61;
    assert(scene38(permit)==60);
    eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    eglDestroySurface(d,s);
    eglDestroyContext(d,c);
    eglTerminate(d);
    puts("PASS llvmpipe bounded 60 + abort");
}
#endif
