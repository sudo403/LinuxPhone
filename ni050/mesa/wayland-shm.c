// Mock the wl_shm-only path with no device, compositor or KMS present.
// The client only enumerates EGL configurations; it never creates a surface.
#ifdef HOST
#include <wayland-server.h>
int main(void) {
    struct wl_display *d=wl_display_create();
    if (!d || wl_display_init_shm(d) || wl_display_add_socket(d,"shm-0")) return 1;
    wl_display_run(d);
    return 0;
}
#else
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <stdio.h>
int main(int argc, char **argv) {
    (void)argv;
    EGLDisplay d=eglGetPlatformDisplay(EGL_PLATFORM_WAYLAND_KHR,EGL_DEFAULT_DISPLAY,NULL);
    if (!d || !eglInitialize(d,NULL,NULL)) {
        fprintf(stderr,"initialize: %x\n",eglGetError());
        return 1;
    }
    EGLint total;
    EGLConfig c[512];
    if (!eglGetConfigs(d,c,512,&total)) return 2;
    int es=0,alpha=0;
    for (int i=0;i<total;i++) {
        EGLint api,surface,a;
        if (!eglGetConfigAttrib(d,c[i],EGL_RENDERABLE_TYPE,&api) ||
            !eglGetConfigAttrib(d,c[i],EGL_SURFACE_TYPE,&surface) ||
            !eglGetConfigAttrib(d,c[i],EGL_ALPHA_SIZE,&a)) return 3;
        if ((surface&EGL_WINDOW_BIT) && (api&EGL_OPENGL_ES3_BIT_KHR)) {
            es++;
            alpha+=a>=8;
            if (a>=8 && alpha==1) {
                EGLint caveat=0,depth=0,stencil=0,interval=0,buffer=0;
                eglGetConfigAttrib(d,c[i],EGL_CONFIG_CAVEAT,&caveat);
                eglGetConfigAttrib(d,c[i],EGL_DEPTH_SIZE,&depth);
                eglGetConfigAttrib(d,c[i],EGL_STENCIL_SIZE,&stencil);
                eglGetConfigAttrib(d,c[i],EGL_MIN_SWAP_INTERVAL,&interval);
                eglGetConfigAttrib(d,c[i],EGL_BUFFER_SIZE,&buffer);
                printf("first alpha8: surface=%x api=%x caveat=%x depth=%d stencil=%d min_swap=%d bits=%d\n",
                       surface,api,caveat,depth,stencil,interval,buffer);
            }
        }
    }
    printf("wl_shm configs=%d window_es3=%d alpha8=%d\n",total,es,alpha);
    const EGLint a[]={EGL_SURFACE_TYPE,EGL_WINDOW_BIT,EGL_COLOR_BUFFER_TYPE,EGL_RGB_BUFFER,
      EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8, EGL_NONE};
    EGLint n=-1; if (!eglChooseConfig(d,a,c,512,&n)) return 4; printf("gtk-rgba8=%d\n",n);
    eglTerminate(d);
    return argc>1 && n<1 ? 5 : 0;
}
#endif
