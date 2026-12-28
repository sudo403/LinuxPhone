// Independent preflight, not a claim about the renderer of another process.
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <wayland-client.h>
#include <gbm.h>
#include <fcntl.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <syslog.h>
#include <unistd.h>

static int fail(const char *why, int code) {
    syslog(LOG_WARNING, "NI050 probe failed step=%s code=0x%x", why, code);
    fprintf(stderr, "NI050 probe failed step=%s code=0x%x\n", why, code);
    return 2;
}

static void global(void *seen, struct wl_registry *reg, uint32_t name, const char *type, uint32_t ver) {
    (void)reg; (void)name;
    if (!strcmp(type, "zwp_linux_dmabuf_v1")) *(uint32_t *)seen = ver;
}
static void removed(void *seen, struct wl_registry *reg, uint32_t id) {
    (void)seen; (void)reg; (void)id;
}
static const struct wl_registry_listener listener = {global, removed};

int main(int argc, char **argv) {
    int software = argc == 2 && !strcmp(argv[1], "--cpu");
    int gbm = argc == 2 && !strcmp(argv[1], "--gbm");
    if (argc > 1 && !software && !gbm) return 64;
    uint32_t dmabuf = 0;
    const char *node = "/dev/dri/renderD128";
    EGLDisplay d;
    if (software) {
        d = eglGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
    } else if (gbm) {
        int fd = open(node, O_RDWR|O_CLOEXEC);
        if (fd < 0) return fail("open-render", errno);
        struct gbm_device *device = gbm_create_device(fd);
        if (!device) return fail("gbm", errno);
        d = eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR, device, NULL);
    } else {
        struct wl_display *wl = wl_display_connect(NULL);
        if (!wl) return fail("connect-wayland", errno);
        struct wl_registry *r = wl_display_get_registry(wl);
        if (!r || wl_registry_add_listener(r, &listener, &dmabuf) || wl_display_roundtrip(wl)<0)
            return fail("registry", errno);
        wl_registry_destroy(r);
        d = eglGetPlatformDisplay(EGL_PLATFORM_WAYLAND_KHR, wl, NULL);
    }
    if (!d || !eglInitialize(d, NULL, NULL)) return fail("initialize", eglGetError());
    // GTK 4.24's Wayland config query omits EGL_RENDERABLE_TYPE.
    // The EGL default requires the GLES 1 bit even when creating an ES 3 context.
    EGLint configs = -1;
    if (!software && !gbm) {
        const EGLint attrs[] = {EGL_SURFACE_TYPE, EGL_WINDOW_BIT,
            EGL_COLOR_BUFFER_TYPE, EGL_RGB_BUFFER, EGL_RED_SIZE, 8,
            EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_NONE};
        if (!eglChooseConfig(d, attrs, NULL, 0, &configs)) return fail("gtk-config", eglGetError());
        if (configs < 1) return fail("gtk-no-rgba8", 0);
    }
    if (!eglBindAPI(EGL_OPENGL_ES_API)) return fail("bind", eglGetError());
    const EGLint attrs[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
    EGLContext c = eglCreateContext(d, EGL_NO_CONFIG_KHR, EGL_NO_CONTEXT, attrs);
    if (!c || !eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, c)) return fail("gles3", eglGetError());
    const char *renderer = (const char *)glGetString(GL_RENDERER);
    if (!renderer) return fail("renderer", glGetError());
    GLuint rt, fb;
    glGenRenderbuffers(1, &rt);
    glBindRenderbuffer(GL_RENDERBUFFER, rt);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA4, 2, 2);
    glGenFramebuffers(1, &fb);
    glBindFramebuffer(GL_FRAMEBUFFER, fb);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, rt);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE)
        return fail("fbo", glGetError());
    glClearColor(1, 0, 1, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    unsigned char pixel[4] = {0};
    glReadPixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pixel);
    GLenum error = glGetError();
    if (error || pixel[0]!=255 || pixel[1] || pixel[2]!=255 || pixel[3]!=255)
        return fail("readback", error);
    int ok = software ? strstr(renderer, "softpipe")!=NULL : strstr(renderer, "Mali-G78")!=NULL;
    char line[512];
    snprintf(line, sizeof line,
             "NI050 probe platform=%s render_access=%d dmabuf_v=%u gtk_rgba8=%d EGL=%.48s GL=%.80s renderer=%.96s readback=1 match=%d",
             software ? "surfaceless" : gbm ? "gbm" : "wayland", !access(node, R_OK|W_OK),
             dmabuf, configs, eglQueryString(d,EGL_VENDOR), glGetString(GL_VERSION), renderer, ok);
    puts(line);
    syslog(LOG_WARNING, "%s", line);
    glDeleteFramebuffers(1, &fb);
    glDeleteRenderbuffers(1, &rt);
    eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroyContext(d, c);
    eglTerminate(d);
    return ok ? 0 : 3;
}
