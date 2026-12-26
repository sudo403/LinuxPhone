#include "../mobile/render392.c"

#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <EGL/egl.h>
#include <stdio.h>
static int remaining;
static int permit(void) { return --remaining>=0; }
static int measured(int64_t dt){assert(dt>0);return 1;}
static int stop(int64_t dt){assert(dt>0);return 2;}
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
    assert(render392(0,permit,measured)==-3);
    remaining=61;
    assert(render392(0,permit,measured)==60);
    remaining=10000;
    for(int i=1;i<=3;i++)assert(render392(i,permit,measured)>0);
    assert(render392(1,permit,stop)==1);
    eglMakeCurrent(d,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    eglDestroySurface(d,s);
    eglDestroyContext(d,c);
    eglTerminate(d);
    puts("PASS llvmpipe bounded 60 + 3 steps + abort + early stop");
}
