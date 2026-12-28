// Optional Wayland client, no compositor hooks, raw devices or input logging.
#define _GNU_SOURCE
#include <wayland-client.h>
#include <sys/mman.h>
#include <signal.h>
#include <unistd.h>
#include <string.h>
#include "edge.h"

// Only the version 1 subset used here. Unused requests occupy their wire slots.
static const struct wl_interface layer_surface;
static const struct wl_interface *create_args[] = {
    &layer_surface, &wl_surface_interface, &wl_output_interface, NULL, NULL
};
static const struct wl_interface layer_shell = {
    "zwlr_layer_shell_v1", 1, 1,
    (struct wl_message[]){{"get_layer_surface", "no?ous", create_args}}, 0, NULL
};
static const struct wl_interface layer_surface = {
    "zwlr_layer_surface_v1", 1, 7,
    (struct wl_message[]){
        {"set_size", "uu", NULL}, {"set_anchor", "u", NULL},
        {"set_exclusive_zone", "i", NULL}, {"set_margin", "iiii", NULL},
        {"set_keyboard_interactivity", "u", NULL}, {"get_popup", "o", NULL},
        {"ack_configure", "u", NULL}
    }, 2, (struct wl_message[]){{"configure", "uuu", NULL}, {"closed", "", NULL}}
};
struct edge {
    struct wl_surface *surface;
    int height, side;
};
static struct edge edges[2], *origin;
static struct gesture swipe;
static struct wl_shm *shm;
static struct wl_compositor *compositor;
static struct wl_proxy *shell;
static struct wl_seat *seat;
static struct wl_touch *touch;
static unsigned contacts;

static void released(void *data, struct wl_buffer *b) { wl_buffer_destroy(b); }
static const struct wl_buffer_listener release_listener = {released};

static void paint(struct edge *e, bool arrow)
{
    size_t bytes = WIDTH * e->height * 4;
    int fd = memfd_create("nura-edge", MFD_CLOEXEC);
    if (fd < 0 || ftruncate(fd, bytes)) exit(1);
    if (arrow) {
        uint32_t *pixels = mmap(NULL, bytes, PROT_WRITE, MAP_SHARED, fd, 0);
        if (pixels == MAP_FAILED) exit(1);
        int cy = swipe.y;
        if (cy < 20) cy = 20;
        if (cy > e->height-21) cy = e->height-21;
        for (int y=-18; y<=18; y++) for (int x=-18; x<=18; x++) {
            if (x*x + y*y > 324) continue;
            int px = WIDTH/2 + e->side*x;
            pixels[(cy+y)*WIDTH+px] = abs(y)<=8 && abs(x + 4 - abs(y))<=1 ?
                0xffffffffu : 0xef164e63u;
        }
        munmap(pixels, bytes);
    }
    struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, bytes);
    struct wl_buffer *b = wl_shm_pool_create_buffer(pool, 0, WIDTH, e->height,
                                                   WIDTH*4, WL_SHM_FORMAT_ARGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);
    wl_buffer_add_listener(b, &release_listener, NULL);
    wl_surface_attach(e->surface, b, 0, 0);
    wl_surface_damage(e->surface, 0, 0, WIDTH, e->height);
    wl_surface_commit(e->surface);
}

static void cancel(void *data, struct wl_touch *t)
{
    if (swipe.armed) paint(origin, false);
    swipe = (struct gesture){0};
    contacts = 0;
}

static void configured(void *data, struct wl_proxy *layer, uint32_t serial, uint32_t w, uint32_t h)
{
    struct edge *e = data;
    if (w != WIDTH || h < 48 || h > 4096) exit(1);
    cancel(NULL, touch);
    e->height = h;
    wl_proxy_marshal(layer, 6, serial);
    struct wl_region *r = wl_compositor_create_region(compositor);
    wl_region_add(r, e->side == 1 ? 0 : WIDTH-STRIP, 0, STRIP, h);
    wl_surface_set_input_region(e->surface, r);
    wl_region_destroy(r);
    paint(e, false);
}
static void closed(void *data, struct wl_proxy *layer) { exit(0); }
static void (*layer_events[])(void) = {(void (*)(void))configured, (void (*)(void))closed};

static void down(void *d,struct wl_touch *t,uint32_t serial,uint32_t ms,struct wl_surface *s,
                 int32_t id,wl_fixed_t x,wl_fixed_t y)
{
    if (++contacts != 1) {
        if (swipe.armed) paint(origin, false);
        swipe.active = swipe.armed = false;
        return;
    }
    for (int i=0;i<2;i++) if (edges[i].surface == s) {
        origin = &edges[i];
        begin(&swipe,origin->side,id,wl_fixed_to_int(x),wl_fixed_to_int(y),ms);
    }
}

static void motion(void *d,struct wl_touch *t,uint32_t ms,int32_t id,wl_fixed_t x,wl_fixed_t y)
{
    bool old = swipe.armed;
    move_touch(&swipe,id,wl_fixed_to_int(x),wl_fixed_to_int(y),ms);
    if (old != swipe.armed) paint(origin, swipe.armed);
}

static void up(void *d,struct wl_touch *t,uint32_t serial,uint32_t ms,int32_t id)
{
    if (contacts) contacts--;
    if (swipe.armed) paint(origin, false);
    if (finish_touch(&swipe,id,ms) && fork()==0) {
        execl("/usr/local/bin/nura-navigate","nura-navigate",(char *)NULL);
        _exit(127);
    }
}
static void frame(void *d,struct wl_touch *t) {}
static const struct wl_touch_listener gestures = {down,up,motion,frame,cancel,NULL,NULL};

static void caps(void *d, struct wl_seat *s, uint32_t mask)
{
    if (!touch && (mask & WL_SEAT_CAPABILITY_TOUCH)) {
        touch = wl_seat_get_touch(s);
        wl_touch_add_listener(touch, &gestures, NULL);
    } else if (touch && !(mask & WL_SEAT_CAPABILITY_TOUCH)) {
        cancel(NULL,touch);
        wl_touch_release(touch);
        touch = NULL;
    }
}
static void name(void *d,struct wl_seat *s,const char *n) {}
static const struct wl_seat_listener seat_events = {caps,name};
static void add(void *data,struct wl_registry *r,uint32_t n,const char *k,uint32_t v)
{
    if (!strcmp(k,"wl_compositor")) compositor = wl_registry_bind(r,n,&wl_compositor_interface,1);
    if (!strcmp(k,"wl_shm")) shm = wl_registry_bind(r,n,&wl_shm_interface,1);
    if (!strcmp(k,layer_shell.name)) shell = wl_registry_bind(r,n,&layer_shell,1);
    if (!strcmp(k,"wl_seat") && v>=3 && !seat) {
        seat = wl_registry_bind(r,n,&wl_seat_interface,3);
        wl_seat_add_listener(seat,&seat_events,NULL);
    }
}
static void removed(void *d,struct wl_registry *r,uint32_t n) {}
static const struct wl_registry_listener globals = {add,removed};
int main(void)
{
    signal(SIGCHLD,SIG_IGN);
    struct wl_display *display = wl_display_connect(NULL);
    if (!display) return 1;
    struct wl_registry *r = wl_display_get_registry(display);
    wl_registry_add_listener(r,&globals,NULL);
    if (wl_display_roundtrip(display)<0 || !shell || !seat || !compositor || !shm) return 1;
    for (int i=0;i<2;i++) {
        struct edge *e = &edges[i];
        e->side = i ? -1 : 1;
        e->surface = wl_compositor_create_surface(compositor);
        struct wl_proxy *l = wl_proxy_marshal_constructor(shell,0,&layer_surface,
            NULL,e->surface,NULL,3u,"nura-edge");
        wl_proxy_add_listener(l,layer_events,e);
        wl_proxy_marshal(l,0,WIDTH,0u);
        wl_proxy_marshal(l,1,3u|(i ? 8u : 4u));
        wl_proxy_marshal(l,3,48,0,56,0);
        wl_surface_commit(e->surface);
    }
    while (wl_display_dispatch(display)>=0) {}
    return 0;
}
