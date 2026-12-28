// Standalone diagnostic process, never injected into another session.
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <EGL/egl.h>
#include <GLES2/gl2.h>

typedef struct {unsigned domain;int code;const char *message;} Error;
typedef void *Obj;
#define LOAD(ret,name,...) ret (*name)(__VA_ARGS__)=dlsym(gtk,#name); if (!name) return 99
int main(void) {
    Obj gtk=dlopen("libgtk-4.so.1",RTLD_NOW|RTLD_GLOBAL);
    if (!gtk) {fprintf(stderr,"%s\n",dlerror());return 1;}
    LOAD(int,gtk_init_check,void);
    LOAD(Obj,gdk_display_get_default,void);
    LOAD(int,gdk_display_prepare_gl,Obj,Error**);
    LOAD(Obj,gdk_display_create_gl_context,Obj,Error**);
    LOAD(int,gdk_gl_context_realize,Obj,Error**);
    LOAD(void,gdk_gl_context_make_current,Obj);
    LOAD(Obj,gtk_window_new,void);
    LOAD(void,gtk_window_present,Obj);
    LOAD(Obj,gtk_native_get_renderer,Obj);
    LOAD(const char*,g_type_name_from_instance,Obj);
    if (!gtk_init_check()) return 2;
    Obj display=gdk_display_get_default();
    if (!display) return 3;
    Error *error=NULL;
    if (!gdk_display_prepare_gl(display,&error)) goto fail;
    Obj w=gtk_window_new();
    gtk_window_present(w);
    Obj gsk=gtk_native_get_renderer(w);
    if (!gsk) return 4;
    const char *renderer=g_type_name_from_instance(gsk);
    Obj ctx=gdk_display_create_gl_context(display,&error);
    if (!ctx || !gdk_gl_context_realize(ctx,&error)) goto fail;
    gdk_gl_context_make_current(ctx);
    const char *(*gl)(unsigned)=(const char *(*)(unsigned))eglGetProcAddress("glGetString");
    const char *name=gl?gl(GL_RENDERER):NULL;
    printf("GTK4 %s %s GL=%s\n",g_type_name_from_instance(display),renderer,name?name:"unknown");
    return !name || strcmp(renderer,"GskGLRenderer") ? 5:0;
fail:
    fprintf(stderr,"GDK GL failed: %s\n",error?error->message:"unknown");
    return 6;
}
