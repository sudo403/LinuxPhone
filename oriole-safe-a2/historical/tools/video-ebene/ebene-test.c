// SPDX-License-Identifier: GPL-2.0-only
/*
 * ebene-test - prüft die Video-Ebene von gs101-drm (Phase 5f) ohne KWin und
 * ohne Blick auf den Bildschirm. Legt per Atomic-API RGB- und NV12-Bilder auf
 * die Ebenen und vergleicht die Prüfsumme (CRC), die der DECON über das
 * gesendete Bild bildet: gleiche CRC = gleiches Bild.
 *
 * Nur Kernel-Schnittstellen, keine Bibliothek. Bauen: siehe README.md.
 * Braucht root und die DRM-Karte für sich allein (KWin gestoppt).
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>
#include <linux/dma-buf.h>
#include <linux/dma-heap.h>

#ifndef DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE
#define DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE 7
#endif

/* wie struct drm_color_lut32; hier, damit auch ältere Kernel-Header reichen */
struct lut32 { uint32_t r, g, b, reserved; };

#define ARRAY(a) (sizeof(a) / sizeof((a)[0]))
#define MIN2(a, b) ((a) < (b) ? (a) : (b))
#define MAX2(a, b) ((a) > (b) ? (a) : (b))
#define ALIGN_UP(x, a) (((x) + (a) - 1) / (a) * (a))

/* ------------------------------------------------------------------ Ausgabe */

static int n_ok, n_bad, n_skip;
static volatile sig_atomic_t stop_now;

static void on_signal(int s)
{
	(void)s;
	stop_now = 1;
}

static void say(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	fflush(stdout);
}

static bool check(bool ok, const char *fmt, ...)
{
	va_list ap;

	printf("  %s ", ok ? "ok    " : "FEHLER");
	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	putchar('\n');
	fflush(stdout);
	if (ok)
		n_ok++;
	else
		n_bad++;
	return ok;
}

static void skip(const char *fmt, ...)
{
	va_list ap;

	printf("  ausgelassen ");
	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	putchar('\n');
	n_skip++;
}

static double now_ms(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static void sleep_ms(unsigned int ms)
{
	struct timespec t = { ms / 1000, (ms % 1000) * 1000000L };

	nanosleep(&t, NULL);
}

/* --------------------------------------------------------------------- DRM */

enum prop_id {
	P_CRTC_ID, P_FB_ID, P_SRC_X, P_SRC_Y, P_SRC_W, P_SRC_H,
	P_CRTC_X, P_CRTC_Y, P_CRTC_W, P_CRTC_H, P_ZPOS, P_ALPHA, P_BLEND,
	P_ROTATION, P_ENCODING, P_RANGE, P_PIPELINE, P_TYPE, P_N
};

static const char * const prop_name[P_N] = {
	"CRTC_ID", "FB_ID", "SRC_X", "SRC_Y", "SRC_W", "SRC_H",
	"CRTC_X", "CRTC_Y", "CRTC_W", "CRTC_H", "zpos", "alpha", "pixel blend mode",
	"rotation", "COLOR_ENCODING", "COLOR_RANGE", "COLOR_PIPELINE", "type",
};

struct prop {
	uint32_t id;
	bool immutable;
	uint64_t val;
};

struct plane {
	uint32_t id;
	struct prop p[P_N];
	uint32_t formats[64];
	unsigned int n_formats;
};

static struct {
	int fd;
	int minor;
	char driver[32];
	uint32_t conn, crtc;
	unsigned int crtc_index;
	uint32_t conn_crtc_prop, crtc_active_prop, crtc_mode_prop;
	struct drm_mode_modeinfo mode;
	uint32_t mode_blob;
	unsigned int w, h;
	struct plane pl[2];
	unsigned int n_planes;
	bool pipeline_cap;		/* COLOR_PIPELINE statt COLOR_ENCODING */
	bool have_pipeline;
	bool active;
} D = { .fd = -1, .minor = -1 };

static int xioctl(int fd, unsigned long req, void *arg)
{
	int r;

	do
		r = ioctl(fd, req, arg);
	while (r < 0 && (errno == EINTR || errno == EAGAIN) && !stop_now);
	return r;
}

/* Eigenschaft eines Objekts nach Namen; id 0 = gibt es nicht */
static struct prop get_prop(uint32_t obj, uint32_t type, const char *name)
{
	uint32_t ids[64];
	uint64_t vals[64];
	struct drm_mode_obj_get_properties g = {
		.props_ptr = (uintptr_t)ids, .prop_values_ptr = (uintptr_t)vals,
		.count_props = 64, .obj_id = obj, .obj_type = type,
	};
	struct prop p = { 0 };

	if (xioctl(D.fd, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &g))
		return p;
	for (unsigned int i = 0; i < MIN2(g.count_props, 64u); i++) {
		struct drm_mode_get_property q = { .prop_id = ids[i] };

		if (xioctl(D.fd, DRM_IOCTL_MODE_GETPROPERTY, &q))
			continue;
		if (strcmp(q.name, name))
			continue;
		p.id = ids[i];
		p.val = vals[i];
		p.immutable = q.flags & DRM_MODE_PROP_IMMUTABLE;
		return p;
	}
	return p;
}

/* Wert einer Aufzählung nach Namen; -1 = gibt es nicht */
static int64_t enum_value(uint32_t prop, const char *name)
{
	struct drm_mode_property_enum e[32];
	struct drm_mode_get_property q = {
		.prop_id = prop, .enum_blob_ptr = (uintptr_t)e, .count_enum_blobs = 32,
	};

	if (!prop || xioctl(D.fd, DRM_IOCTL_MODE_GETPROPERTY, &q))
		return -1;
	for (unsigned int i = 0; i < MIN2(q.count_enum_blobs, 32u); i++)
		if (!strcmp(e[i].name, name))
			return e[i].value;
	return -1;
}

static void read_plane_props(void)
{
	for (unsigned int i = 0; i < D.n_planes; i++)
		for (int k = 0; k < P_N; k++)
			D.pl[i].p[k] = get_prop(D.pl[i].id, DRM_MODE_OBJECT_PLANE, prop_name[k]);
}

static bool set_pipeline_cap(bool on)
{
	struct drm_set_client_cap c = { DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE, on };

	if (ioctl(D.fd, DRM_IOCTL_SET_CLIENT_CAP, &c))
		return !on;
	D.pipeline_cap = on;
	read_plane_props();
	return true;
}

static bool plane_has_format(const struct plane *p, uint32_t f)
{
	for (unsigned int i = 0; i < p->n_formats; i++)
		if (p->formats[i] == f)
			return true;
	return false;
}

static bool have_nv12(void)
{
	return D.n_planes == 2 && plane_has_format(&D.pl[0], DRM_FORMAT_NV12) &&
	       plane_has_format(&D.pl[1], DRM_FORMAT_NV12);
}

static bool drm_open(const char *want, unsigned int hz)
{
	struct drm_set_client_cap cap;
	struct drm_mode_modeinfo modes[128];
	uint32_t conns[16], crtcs[16], encs[16], planes[32];
	struct drm_mode_card_res res = {
		.connector_id_ptr = (uintptr_t)conns, .count_connectors = 16,
		.crtc_id_ptr = (uintptr_t)crtcs, .count_crtcs = 16,
		.encoder_id_ptr = (uintptr_t)encs, .count_encoders = 16,
	};
	struct drm_mode_get_plane_res pres = {
		.plane_id_ptr = (uintptr_t)planes, .count_planes = 32,
	};
	struct drm_mode_create_blob blob;
	int best = -1;

	for (int i = 0; i < 16 && D.fd < 0; i++) {
		char path[64], name[32] = "";
		struct drm_version v = { .name = name, .name_len = sizeof(name) - 1 };
		int fd;

		snprintf(path, sizeof(path), "/dev/dri/card%d", i);
		if (want && strcmp(path, want))
			continue;
		fd = open(path, O_RDWR | O_CLOEXEC);
		if (fd < 0)
			continue;
		if (ioctl(fd, DRM_IOCTL_VERSION, &v) ||
		    (!want && strcmp(name, "gs101-drm") && strcmp(name, "vkms"))) {
			close(fd);
			continue;
		}
		D.fd = fd;
		D.minor = i;
		snprintf(D.driver, sizeof(D.driver), "%s", name);
	}
	if (D.fd < 0) {
		say("Keine Karte gs101-drm gefunden (sonst: --karte /dev/dri/cardN)\n");
		return false;
	}
	if (ioctl(D.fd, DRM_IOCTL_SET_MASTER, 0)) {
		say("Kein DRM-Master (%s): läuft KWin noch? systemctl stop plasma-mobile\n",
		    strerror(errno));
		return false;
	}
	cap = (struct drm_set_client_cap){ DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 };
	if (ioctl(D.fd, DRM_IOCTL_SET_CLIENT_CAP, &cap))
		return false;
	cap = (struct drm_set_client_cap){ DRM_CLIENT_CAP_ATOMIC, 1 };
	if (ioctl(D.fd, DRM_IOCTL_SET_CLIENT_CAP, &cap)) {
		say("Keine Atomic-API\n");
		return false;
	}
	if (xioctl(D.fd, DRM_IOCTL_MODE_GETRESOURCES, &res) || !res.count_crtcs)
		return false;
	D.crtc = crtcs[0];
	for (unsigned int i = 0; i < res.count_connectors && !D.conn; i++) {
		struct drm_mode_get_connector probe = { .connector_id = conns[i] }, c = {
			.connector_id = conns[i], .modes_ptr = (uintptr_t)modes, .count_modes = 128,
		};

		/* nur ein Aufruf ohne Platz für Modi lässt den Treiber nachsehen */
		if (xioctl(D.fd, DRM_IOCTL_MODE_GETCONNECTOR, &probe) ||
		    xioctl(D.fd, DRM_IOCTL_MODE_GETCONNECTOR, &c) ||
		    c.connection != 1 || !c.count_modes)
			continue;
		for (unsigned int m = 0; m < MIN2(c.count_modes, 128u); m++) {
			if (best < 0 && (modes[m].type & DRM_MODE_TYPE_PREFERRED))
				best = m;
			if (hz && modes[m].vrefresh == hz) {
				best = m;
				break;
			}
		}
		best = MAX2(best, 0);
		if (hz && modes[best].vrefresh != hz) {
			say("Kein Modus mit %u Hz\n", hz);
			return false;
		}
		D.conn = conns[i];
		D.mode = modes[best];
	}
	if (!D.conn) {
		say("Kein verbundener Bildschirm\n");
		return false;
	}
	D.w = D.mode.hdisplay;
	D.h = D.mode.vdisplay;
	blob = (struct drm_mode_create_blob){ .data = (uintptr_t)&D.mode, .length = sizeof(D.mode) };
	if (xioctl(D.fd, DRM_IOCTL_MODE_CREATEPROPBLOB, &blob))
		return false;
	D.mode_blob = blob.blob_id;
	D.conn_crtc_prop = get_prop(D.conn, DRM_MODE_OBJECT_CONNECTOR, "CRTC_ID").id;
	D.crtc_active_prop = get_prop(D.crtc, DRM_MODE_OBJECT_CRTC, "ACTIVE").id;
	D.crtc_mode_prop = get_prop(D.crtc, DRM_MODE_OBJECT_CRTC, "MODE_ID").id;

	if (xioctl(D.fd, DRM_IOCTL_MODE_GETPLANERESOURCES, &pres))
		return false;
	/* Primär-Ebene zuerst, dann die erste Overlay-Ebene */
	for (int type = 1; type >= 0; type--) {
		for (unsigned int i = 0; i < pres.count_planes && D.n_planes < 2; i++) {
			struct plane *p = &D.pl[D.n_planes];
			struct drm_mode_get_plane g = {
				.plane_id = planes[i], .format_type_ptr = (uintptr_t)p->formats,
				.count_format_types = ARRAY(p->formats),
			};

			if (get_prop(planes[i], DRM_MODE_OBJECT_PLANE, "type").val !=
			    (type ? 1 : 0))
				continue;
			if (xioctl(D.fd, DRM_IOCTL_MODE_GETPLANE, &g) || !(g.possible_crtcs & 1))
				continue;
			p->id = planes[i];
			p->n_formats = MIN2(g.count_format_types, (unsigned int)ARRAY(p->formats));
			D.n_planes++;
			if (type)
				break;
		}
	}
	if (!D.n_planes)
		return false;
	if (!set_pipeline_cap(true))
		read_plane_props();
	for (unsigned int i = 0; i < D.n_planes; i++)
		D.have_pipeline |= D.pl[i].p[P_PIPELINE].id != 0;
	return true;
}

/* ------------------------------------------------------------------ Puffer */

struct buf {
	uint32_t fourcc, w, h, pitch, c_off, handle, fb;
	size_t size;
	uint8_t *map;
	int dmabuf;		/* nur bei dma-heap */
};

static const char *heap_name;	/* NULL = Dumb-Buffer */
static bool no_pipeline;	/* ruhe und halten ohne Farbkette (HDR-Block unberührt) */

static void buf_sync(struct buf *b, bool start)
{
	struct dma_buf_sync s = {
		DMA_BUF_SYNC_WRITE | (start ? DMA_BUF_SYNC_START : DMA_BUF_SYNC_END)
	};

	if (b->dmabuf >= 0)
		ioctl(b->dmabuf, DMA_BUF_IOCTL_SYNC, &s);
}

static bool buf_alloc_heap(struct buf *b)
{
	char path[96];
	struct dma_heap_allocation_data a = {
		.len = ALIGN_UP(b->size, 4096), .fd_flags = O_RDWR | O_CLOEXEC,
	};
	struct drm_prime_handle p = { 0 };
	int fd;

	snprintf(path, sizeof(path), "/dev/dma_heap/%s", heap_name);
	fd = open(path, O_RDWR | O_CLOEXEC);
	if (fd < 0 || ioctl(fd, DMA_HEAP_IOCTL_ALLOC, &a)) {
		say("  %s: %s\n", path, strerror(errno));
		if (fd >= 0)
			close(fd);
		return false;
	}
	close(fd);
	b->dmabuf = a.fd;
	p.fd = a.fd;
	if (xioctl(D.fd, DRM_IOCTL_PRIME_FD_TO_HANDLE, &p)) {
		say("  Import des DMA-BUF: %s\n", strerror(errno));
		return false;
	}
	b->handle = p.handle;
	b->map = mmap(NULL, b->size, PROT_READ | PROT_WRITE, MAP_SHARED, a.fd, 0);
	return b->map != MAP_FAILED;
}

static bool buf_alloc_dumb(struct buf *b)
{
	struct drm_mode_create_dumb c = {
		.width = b->pitch, .height = (b->size + b->pitch - 1) / b->pitch, .bpp = 8,
	};
	struct drm_mode_map_dumb m = { 0 };

	if (xioctl(D.fd, DRM_IOCTL_MODE_CREATE_DUMB, &c)) {
		say("  Dumb-Buffer: %s\n", strerror(errno));
		return false;
	}
	b->handle = c.handle;
	b->size = c.size;
	if (c.pitch != b->pitch) {
		say("  Dumb-Buffer: Pitch %u statt %u\n", c.pitch, b->pitch);
		return false;
	}
	m.handle = c.handle;
	if (xioctl(D.fd, DRM_IOCTL_MODE_MAP_DUMB, &m))
		return false;
	b->map = mmap(NULL, b->size, PROT_READ | PROT_WRITE, MAP_SHARED, D.fd, m.offset);
	return b->map != MAP_FAILED;
}

/*
 * NV12 wie der Videocodec des gs101: Pitch auf 64 Byte, Luma auf 16 Zeilen
 * aufgerundet, Chroma im selben Puffer dahinter (1080p: Pitch 1920, 1088
 * Zeilen, Chroma bei 0x1FE000).
 */
static struct buf *buf_new(uint32_t fourcc, uint32_t w, uint32_t h)
{
	struct buf *b = calloc(1, sizeof(*b));
	struct drm_mode_fb_cmd2 f = { 0 };
	bool yuv = fourcc != DRM_FORMAT_XRGB8888 && fourcc != DRM_FORMAT_ARGB8888;

	b->fourcc = fourcc;
	b->w = w;
	b->h = h;
	b->dmabuf = -1;
	if (yuv) {
		b->pitch = ALIGN_UP(w * (fourcc == DRM_FORMAT_P010 ? 2 : 1), 64);
		b->c_off = b->pitch * ALIGN_UP(h, 16);
		b->size = b->c_off + b->pitch * ALIGN_UP(h, 16) / 2;
	} else {
		b->pitch = w * 4;
		b->size = (size_t)b->pitch * h;
	}
	if (!(yuv && heap_name ? buf_alloc_heap(b) : buf_alloc_dumb(b)))
		goto fail;

	f.width = w;
	f.height = h;
	f.pixel_format = fourcc;
	f.handles[0] = b->handle;
	f.pitches[0] = b->pitch;
	if (yuv) {
		f.handles[1] = b->handle;
		f.pitches[1] = b->pitch;
		f.offsets[1] = b->c_off;
	}
	if (xioctl(D.fd, DRM_IOCTL_MODE_ADDFB2, &f)) {
		say("  Framebuffer %.4s %ux%u: %s\n", (char *)&fourcc, w, h, strerror(errno));
		goto fail;
	}
	b->fb = f.fb_id;
	return b;
fail:
	free(b);
	return NULL;
}

static void leave_screen(const struct buf *b);

static void buf_free(struct buf *b)
{
	struct drm_gem_close g = { 0 };

	if (!b)
		return;
	leave_screen(b);
	xioctl(D.fd, DRM_IOCTL_MODE_RMFB, &b->fb);
	munmap(b->map, b->size);
	g.handle = b->handle;
	xioctl(D.fd, DRM_IOCTL_GEM_CLOSE, &g);
	if (b->dmabuf >= 0)
		close(b->dmabuf);
	free(b);
}

static void fill_rgb(struct buf *b, uint32_t argb)
{
	uint32_t *p = (uint32_t *)b->map;

	for (size_t i = 0; i < (size_t)b->pitch / 4 * b->h; i++)
		p[i] = argb;
}

static void rect_rgb(struct buf *b, int x, int y, int w, int h, uint32_t argb)
{
	for (int j = y; j < y + h; j++)
		for (int i = x; i < x + w; i++)
			((uint32_t *)(b->map + (size_t)j * b->pitch))[i] = argb;
}

/* einfarbig, auch hinter dem Bild; bei NV21 sind U und V im Speicher vertauscht */
static void fill_yuv(struct buf *b, uint8_t y, uint8_t u, uint8_t v)
{
	uint8_t c0 = b->fourcc == DRM_FORMAT_NV21 ? v : u;
	uint8_t c1 = b->fourcc == DRM_FORMAT_NV21 ? u : v;

	buf_sync(b, true);
	memset(b->map, y, b->c_off);
	for (size_t i = b->c_off; i + 1 < b->size; i += 2) {
		b->map[i] = c0;
		b->map[i + 1] = c1;
	}
	buf_sync(b, false);
}

/* ------------------------------------------------------------------- Szene */

enum { PIPE_NONE, PIPE_MATRIX, PIPE_LUT };

struct layer {
	struct buf *b;		/* NULL = Ebene aus */
	double sx, sy, sw, sh;	/* 0 = ganzer Puffer */
	int dx, dy, dw, dh;	/* 0 = Größe der Quelle */
	unsigned int zpos;
	uint16_t alpha;		/* 0 = voll deckend (0xffff) */
	const char *blend;	/* NULL = Vorgabe Pre-multiplied */
	uint32_t rot;		/* 0 = DRM_MODE_ROTATE_0 */
	const char *enc, *range;
	int pipe;
	const char *matrix;
	uint32_t lut_blob;
};

struct scene {
	struct layer l[2];	/* Index = Ebene */
};

struct req {
	uint32_t obj[96], prop[96];
	uint64_t val[96];
	unsigned int n;
};

static void add(struct req *r, uint32_t obj, uint32_t prop, uint64_t val)
{
	if (!prop || r->n >= ARRAY(r->obj))
		return;
	r->obj[r->n] = obj;
	r->prop[r->n] = prop;
	r->val[r->n++] = val;
}

/* Die Farbkette ab @op: Matrix und Kurve setzen, alles andere überbrücken */
static void add_pipeline(struct req *r, uint32_t op, const struct layer *l)
{
	while (op) {
		struct prop type = get_prop(op, DRM_MODE_OBJECT_COLOROP, "TYPE");
		struct prop next = get_prop(op, DRM_MODE_OBJECT_COLOROP, "NEXT");
		uint32_t bypass = get_prop(op, DRM_MODE_OBJECT_COLOROP, "BYPASS").id;
		bool on = false;

		if ((int64_t)type.val == enum_value(type.id, "Fixed Matrix") && l->matrix) {
			uint32_t t = get_prop(op, DRM_MODE_OBJECT_COLOROP, "FIXED_MATRIX_TYPE").id;

			add(r, op, t, enum_value(t, l->matrix));
			on = true;
		} else if ((int64_t)type.val == enum_value(type.id, "1D LUT") &&
			   l->pipe == PIPE_LUT) {
			add(r, op, get_prop(op, DRM_MODE_OBJECT_COLOROP, "DATA").id, l->lut_blob);
			on = true;
		}
		add(r, op, bypass, !on);
		op = next.val;
	}
}

static void add_layer(struct req *r, unsigned int i, const struct layer *l)
{
	const struct plane *p = &D.pl[i];
	const struct prop *q = p->p;
	double sw, sh;

	if (!l->b) {
		add(r, p->id, q[P_CRTC_ID].id, 0);
		add(r, p->id, q[P_FB_ID].id, 0);
		if (q[P_PIPELINE].id)
			add(r, p->id, q[P_PIPELINE].id, 0);
		return;
	}
	sw = l->sw ? l->sw : l->b->w;
	sh = l->sh ? l->sh : l->b->h;
	add(r, p->id, q[P_CRTC_ID].id, D.crtc);
	add(r, p->id, q[P_FB_ID].id, l->b->fb);
	add(r, p->id, q[P_SRC_X].id, (uint64_t)(l->sx * 65536));
	add(r, p->id, q[P_SRC_Y].id, (uint64_t)(l->sy * 65536));
	add(r, p->id, q[P_SRC_W].id, (uint64_t)(sw * 65536));
	add(r, p->id, q[P_SRC_H].id, (uint64_t)(sh * 65536));
	add(r, p->id, q[P_CRTC_X].id, (int64_t)l->dx);
	add(r, p->id, q[P_CRTC_Y].id, (int64_t)l->dy);
	add(r, p->id, q[P_CRTC_W].id, l->dw ? l->dw : (int)sw);
	add(r, p->id, q[P_CRTC_H].id, l->dh ? l->dh : (int)sh);
	if (!q[P_ZPOS].immutable)
		add(r, p->id, q[P_ZPOS].id, l->zpos);
	add(r, p->id, q[P_ALPHA].id, l->alpha ? l->alpha : 0xffff);
	if (q[P_BLEND].id)
		add(r, p->id, q[P_BLEND].id,
		    enum_value(q[P_BLEND].id, l->blend ? l->blend : "Pre-multiplied"));
	add(r, p->id, q[P_ROTATION].id, l->rot ? l->rot : DRM_MODE_ROTATE_0);
	if (!D.pipeline_cap) {
		if (q[P_ENCODING].id)
			add(r, p->id, q[P_ENCODING].id,
			    enum_value(q[P_ENCODING].id, l->enc ? l->enc : "ITU-R BT.601 YCbCr"));
		if (q[P_RANGE].id)
			add(r, p->id, q[P_RANGE].id,
			    enum_value(q[P_RANGE].id, l->range ? l->range : "YCbCr limited range"));
		return;
	}
	if (!q[P_PIPELINE].id)
		return;
	if (l->pipe == PIPE_NONE) {
		add(r, p->id, q[P_PIPELINE].id, 0);
	} else {
		/* die erste angebotene Kette (Wert 0 heißt Bypass) */
		struct drm_mode_property_enum e[8];
		struct drm_mode_get_property g = {
			.prop_id = q[P_PIPELINE].id, .enum_blob_ptr = (uintptr_t)e,
			.count_enum_blobs = 8,
		};

		if (xioctl(D.fd, DRM_IOCTL_MODE_GETPROPERTY, &g))
			return;
		for (unsigned int k = 0; k < MIN2(g.count_enum_blobs, 8u); k++) {
			if (!e[k].value)
				continue;
			add(r, p->id, q[P_PIPELINE].id, e[k].value);
			add_pipeline(r, e[k].value, l);
			break;
		}
	}
}

/* Der Atomic-Aufruf will die Eigenschaften nach Objekten gruppiert */
static int submit(const struct req *r, uint32_t flags)
{
	uint32_t objs[16], counts[16], props[96];
	uint64_t vals[96];
	unsigned int n_obj = 0, n = 0;
	struct drm_mode_atomic a = { 0 };

	for (unsigned int i = 0; i < r->n; i++) {
		unsigned int k;

		for (k = 0; k < n_obj && objs[k] != r->obj[i]; k++)
			;
		if (k < n_obj || n_obj == ARRAY(objs))
			continue;
		objs[n_obj] = r->obj[i];
		counts[n_obj] = 0;
		for (unsigned int j = i; j < r->n; j++) {
			if (r->obj[j] != r->obj[i])
				continue;
			props[n] = r->prop[j];
			vals[n++] = r->val[j];
			counts[n_obj]++;
		}
		n_obj++;
	}
	a.flags = flags;
	a.count_objs = n_obj;
	a.objs_ptr = (uintptr_t)objs;
	a.count_props_ptr = (uintptr_t)counts;
	a.props_ptr = (uintptr_t)props;
	a.prop_values_ptr = (uintptr_t)vals;
	return xioctl(D.fd, DRM_IOCTL_MODE_ATOMIC, &a) ? -errno : 0;
}

static uint32_t last_seq;	/* Bildnummer aus dem Flip-Ereignis */
static const struct buf *on_screen[2];	/* je Ebene der gezeigte Puffer */
static void crc_drain(void);
static unsigned int n_commits;
static bool unread;		/* Bild gesendet, seine CRC noch nicht gelesen */

static int wait_flip(void)
{
	struct pollfd p = { .fd = D.fd, .events = POLLIN };
	uint8_t ev[256];
	ssize_t n;

	for (;;) {
		int r = poll(&p, 1, 2000);

		if (r < 0 && errno == EINTR)
			continue;
		if (r <= 0)
			return -ETIMEDOUT;
		n = read(D.fd, ev, sizeof(ev));
		for (ssize_t o = 0; o + (ssize_t)sizeof(struct drm_event) <= n;) {
			struct drm_event *e = (struct drm_event *)(ev + o);

			if (e->type == DRM_EVENT_FLIP_COMPLETE) {
				last_seq = ((struct drm_event_vblank *)e)->sequence;
				return 0;
			}
			if (!e->length)
				break;
			o += e->length;
		}
	}
}

/* Szene senden und auf den Bildstart warten; TEST = nur prüfen */
static int show_scene(const struct scene *s, bool test)
{
	struct req r = { .n = 0 };
	uint32_t flags = test ? DRM_MODE_ATOMIC_TEST_ONLY : DRM_MODE_PAGE_FLIP_EVENT;
	int ret;

	if (!D.active) {
		add(&r, D.conn, D.conn_crtc_prop, D.crtc);
		add(&r, D.crtc, D.crtc_mode_prop, D.mode_blob);
		add(&r, D.crtc, D.crtc_active_prop, 1);
		flags |= DRM_MODE_ATOMIC_ALLOW_MODESET;
	}
	for (unsigned int i = 0; i < D.n_planes; i++)
		add_layer(&r, i, &s->l[i]);
	ret = submit(&r, flags);
	if (ret || test)
		return ret;
	D.active = true;
	n_commits++;
	unread = true;
	for (unsigned int i = 0; i < 2; i++)
		on_screen[i] = s->l[i].b;
	return wait_flip();
}

/*
 * Wird ein Framebuffer entfernt, der noch gezeigt wird, schaltet der Kernel
 * die Ebene ab - und beim gs101 gleich den ganzen CRTC, weil der nie ohne Bild
 * läuft. Der nächste Commit ohne Moduswechsel scheitert dann mit EINVAL. Darum
 * vorher auf ein schwarzes Bild wechseln, das bis zum Ende bleibt.
 */
static void leave_screen(const struct buf *b)
{
	static struct buf *black;
	struct scene s = { 0 };

	if (!D.active || (on_screen[0] != b && on_screen[1] != b))
		return;
	if (!black) {
		black = buf_new(DRM_FORMAT_XRGB8888, D.w, D.h);
		if (!black)
			return;
		fill_rgb(black, 0xff000000);
	}
	s.l[0].b = black;
	if (show_scene(&s, false))
		say("  Wechsel auf das schwarze Bild gescheitert\n");
	crc_drain();
}

/* Display aus wie DPMS (Modus bleibt) */
static int display_active(bool on)
{
	struct req r = { .n = 0 };
	int ret;

	if (unread)
		crc_drain();
	add(&r, D.crtc, D.crtc_active_prop, on);
	/*
	 * Beim Ausschalten kein Ereignis verlangen: Steckt der CRTC gerade in der
	 * Hibernation (für DRM schon active = 0), lehnt der DRM-Kern das ab
	 * (drm_atomic_crtc_check: "requesting event but off").
	 */
	ret = submit(&r, DRM_MODE_ATOMIC_ALLOW_MODESET | (on ? DRM_MODE_PAGE_FLIP_EVENT : 0));
	if (ret || !on)
		return ret;
	unread = true;
	return wait_flip();
}

/* Alles aus und auf Vorgabe, damit der nächste Client sauber anfängt */
static void display_off(void)
{
	struct req r = { .n = 0 };

	if (D.fd < 0 || !D.crtc_active_prop)
		return;
	if (D.have_pipeline && !D.pipeline_cap)
		set_pipeline_cap(true);
	add(&r, D.conn, D.conn_crtc_prop, 0);
	add(&r, D.crtc, D.crtc_mode_prop, 0);
	add(&r, D.crtc, D.crtc_active_prop, 0);
	for (unsigned int i = 0; i < D.n_planes; i++) {
		const struct prop *q = D.pl[i].p;
		uint32_t id = D.pl[i].id;

		add(&r, id, q[P_CRTC_ID].id, 0);
		add(&r, id, q[P_FB_ID].id, 0);
		if (!q[P_ZPOS].immutable)
			add(&r, id, q[P_ZPOS].id, i);
		add(&r, id, q[P_ALPHA].id, 0xffff);
		if (q[P_BLEND].id)
			add(&r, id, q[P_BLEND].id, enum_value(q[P_BLEND].id, "Pre-multiplied"));
		add(&r, id, q[P_ROTATION].id, DRM_MODE_ROTATE_0);
		add(&r, id, q[P_PIPELINE].id, 0);
	}
	submit(&r, DRM_MODE_ATOMIC_ALLOW_MODESET);
	D.active = false;
	on_screen[0] = on_screen[1] = NULL;
}

/* -------------------------------------------------------------------- CRC */

struct crc {
	uint32_t v[3];
	uint32_t frame;
};

static char dbg[128] = "/sys/kernel/debug/gs101-drm";
static struct {
	bool gs101;		/* debugfs "crc" des Treibers, sonst CRC-Schnittstelle von DRM */
	int fd;			/* nur DRM */
	int mode;		/* 1 = an, 2 = zwischen zwei Bildern neu gestartet */
	int forced;		/* --crc */
	uint32_t seen;		/* gs101: schon gelesene Einträge */
	unsigned int lost;
} C = { .fd = -1 };

static const char *crc_text(const struct crc *c)
{
	static char t[64];

	snprintf(t, sizeof(t), " %08x %08x %08x", c->v[0], c->v[1], c->v[2]);
	return t;
}

static bool same(const struct crc *a, const struct crc *b)
{
	return !memcmp(a->v, b->v, sizeof(a->v));
}

static bool write_file(const char *path, const char *txt)
{
	int fd = open(path, O_WRONLY);
	bool ok = fd >= 0 && write(fd, txt, strlen(txt)) == (ssize_t)strlen(txt);

	if (fd >= 0)
		close(fd);
	return ok;
}

static bool dbg_write(const char *file, const char *txt)
{
	char path[256];

	snprintf(path, sizeof(path), "%s/%s", dbg, file);
	return write_file(path, txt);
}

/*
 * Die Schnittstelle von DRM liefert zu jedem Bildwechsel eine CRC und gibt auf,
 * wenn niemand liest: vor jeder Messung neu öffnen. Beim gs101 nichts zu tun.
 */
static bool crc_open(void)
{
	char path[256];

	if (C.gs101)
		return true;
	if (C.fd >= 0)
		close(C.fd);
	snprintf(path, sizeof(path), "/sys/kernel/debug/dri/%d/crtc-0/crc/data", D.minor);
	C.fd = open(path, O_RDONLY | O_NONBLOCK);
	return C.fd >= 0;
}

static bool crc_start(int mode)
{
	char path[256];

	if (C.gs101) {
		snprintf(path, sizeof(path), "%d", mode);
		C.mode = mode;
		C.seen = 0;
		return dbg_write("crc", path);
	}
	snprintf(path, sizeof(path), "/sys/kernel/debug/dri/%d/crtc-0/crc/control", D.minor);
	return write_file(path, "auto") && crc_open();
}

/* Neue Einträge seit dem letzten Lesen */
static unsigned int crc_read(struct crc *out, unsigned int max)
{
	unsigned int n = 0;

	if (C.gs101) {
		char path[256], line[256];
		unsigned int total = 0, listed = 0, first;
		struct crc ring[64];
		FILE *f;

		snprintf(path, sizeof(path), "%s/crc", dbg);
		f = fopen(path, "r");
		if (!f)
			return 0;
		while (fgets(line, sizeof(line), f)) {
			if (line[0] == '#') {
				char *p = strstr(line, " Bilder;");

				while (p && p > line && p[-1] >= '0' && p[-1] <= '9')
					p--;
				total = p ? strtoul(p, NULL, 10) : 0;
			} else if (listed < 64 &&
				   sscanf(line, "%u %x %x %x", &ring[listed].frame,
					  &ring[listed].v[0], &ring[listed].v[1],
					  &ring[listed].v[2]) == 4) {
				listed++;
			}
		}
		fclose(f);
		first = total - listed;
		if (C.seen < first) {
			C.lost += first - C.seen;
			C.seen = first;
		}
		while (C.seen < total && n < max)
			out[n++] = ring[C.seen++ - first];
		return n;
	}

	while (n < max) {
		char line[128];
		ssize_t r = read(C.fd, line, sizeof(line) - 1);

		if (r <= 0)
			break;
		line[r] = 0;
		memset(&out[n], 0, sizeof(out[n]));
		if (sscanf(line, "%x %x", &out[n].frame, &out[n].v[0]) == 2)
			n++;
	}
	return n;
}

/* warten, bis kein Bild mehr unterwegs ist (nur gs101: dort ein Bild je Commit) */
static void crc_drain(void)
{
	struct crc c[64];

	unread = false;
	if (!C.gs101)
		return;
	do
		sleep_ms(40);
	while (crc_read(c, 64));
}

/*
 * CRC des Bilds, dessen Flip-Ereignis gerade kam. Beim gs101 gehört jeder neue
 * Eintrag zu genau einem Bild und kommt erst an dessen Ende, das Ereignis schon
 * am Anfang. Bliebe die CRC des Bilds davor ungelesen, wären von da an alle um
 * ein Bild verschoben: darum lesen crc_of() und display_active() sie vorher weg.
 */
static bool crc_wait(struct crc *c)
{
	double end = now_ms() + (C.gs101 ? 1000 : 3000);
	struct crc r[64];
	unsigned int n;
	bool got = false;

	if (!crc_open())
		return false;
	while (!got && now_ms() < end) {
		n = crc_read(r, 64);
		for (unsigned int i = 0; i < n && !got; i++) {
			if (!C.gs101 && (int32_t)(r[i].frame - last_seq) < 2)
				continue;
			*c = r[i];
			got = true;
		}
		if (C.gs101 && n > 1) {		/* darf nicht vorkommen */
			*c = r[n - 1];
			say("  %u Prüfsummen für ein Bild, es zählt die letzte\n", n);
		}
		if (!got)
			sleep_ms(1);
	}
	if (!C.gs101) {
		close(C.fd);
		C.fd = -1;
	}
	unread = !got;
	return got;
}

/*
 * Über 60 Hz reicht der Displaytakt für ein großes Video nur, wenn der Treiber
 * ihn anheben darf; ohne bts=2 lehnt er mit EINVAL ab, und das ist richtig so.
 */
static bool clock_limit(int ret)
{
	char v = 0;
	FILE *f;

	if (ret != -EINVAL || !C.gs101 || D.mode.vrefresh <= 60)
		return false;
	f = fopen("/sys/module/gs101_drm/parameters/bts", "r");
	if (!f)
		return false;
	if (fread(&v, 1, 1, f) != 1)
		v = 0;
	fclose(f);
	return v == '0' || v == '1';
}

/* Szene zeigen und ihre CRC holen; Fehler werden gemeldet */
static bool crc_of(const struct scene *s, struct crc *c, const char *what)
{
	int ret;

	if (unread)
		crc_drain();
	ret = show_scene(s, false);
	if (clock_limit(ret)) {
		skip("%s: bei %u Hz abgelehnt, dazu gs101_drm.bts=2", what, D.mode.vrefresh);
		return false;
	}
	if (ret) {
		check(false, "%s: Commit %s", what, strerror(-ret));
		return false;
	}
	if (!crc_wait(c)) {
		check(false, "%s: keine CRC nach dem Bild", what);
		return false;
	}
	return true;
}

/* ------------------------------------------------------------- Farbmesser */

static struct buf *solid[2];	/* bildschirmfüllende RGB-Puffer */
static unsigned int solid_i;

static struct buf *full_rgb(void)
{
	return buf_new(DRM_FORMAT_XRGB8888, D.w, D.h);
}

static struct scene rgb_only(struct buf *b)
{
	return (struct scene){ .l[0] = { .b = b } };
}

static struct { uint32_t rgb; struct crc c; } *cache;
static unsigned int n_cache, cap_cache;

static bool solid_crc(uint32_t rgb, struct crc *c)
{
	struct scene s;
	struct buf *b;

	for (unsigned int i = 0; i < n_cache; i++)
		if (cache[i].rgb == rgb) {
			*c = cache[i].c;
			return true;
		}
	for (int i = 0; i < 2; i++)
		if (!solid[i] && !(solid[i] = full_rgb()))
			return false;
	b = solid[solid_i ^= 1];
	fill_rgb(b, 0xff000000 | rgb);
	s = rgb_only(b);
	if (!crc_of(&s, c, "Farbmesser"))
		return false;
	if (n_cache == cap_cache) {
		cap_cache = cap_cache ? cap_cache * 2 : 512;
		cache = realloc(cache, cap_cache * sizeof(*cache));
	}
	cache[n_cache].rgb = rgb;
	cache[n_cache++].c = *c;
	return true;
}

/*
 * Welche RGB-Farbe ergibt dieselbe CRC? Sucht um den Sollwert, die nächsten
 * zuerst; @grey: nur Grautöne (weiter Bereich). -1 = keine gefunden.
 */
static int32_t measure(const struct crc *want, uint32_t expect, int radius, bool grey)
{
	int e[3] = { expect >> 16 & 255, expect >> 8 & 255, expect & 255 };
	struct crc c;

	for (int d = 0; d <= radius; d++) {
		if (grey) {
			for (int s = -1; s <= 1; s += 2) {
				int g = e[0] + s * d;

				if (g < 0 || g > 255 || (!d && s > 0))
					continue;
				if (!solid_crc(g * 0x10101u, &c) || stop_now)
					return -1;
				if (same(&c, want))
					return g * 0x10101;
			}
			continue;
		}
		for (int r = -d; r <= d; r++)
			for (int g = -d; g <= d; g++)
				for (int b = -d; b <= d; b++) {
					int v[3] = { e[0] + r, e[1] + g, e[2] + b };

					if (MAX2(MAX2(abs(r), abs(g)), abs(b)) != d ||
					    v[0] < 0 || v[1] < 0 || v[2] < 0 ||
					    v[0] > 255 || v[1] > 255 || v[2] > 255)
						continue;
					if (!solid_crc(v[0] << 16 | v[1] << 8 | v[2], &c) || stop_now)
						return -1;
					if (same(&c, want))
						return v[0] << 16 | v[1] << 8 | v[2];
				}
	}
	return -1;
}

/* ------------------------------------------------------------- Graumuster */

/*
 * Bild aus vier Grautönen, das in jeder Lage und Spiegelung anders aussieht:
 * vier verschiedene Ecken, Rand von einem Pixel, in der Mitte ein Schachbrett
 * aus einzelnen Pixeln. Chroma ist neutral, und genau diese vier Werte ergeben
 * ohne Rundung 0, 85, 170 und 255: darum gibt es zu NV12 eine genaue
 * RGB-Fassung.
 */
#define GREYS 4
static const uint8_t grey_y[GREYS] = { 16, 89, 162, 235 };
static uint32_t grey_rgb[GREYS];	/* gemessen */
static bool grey_known;

static unsigned int pattern(int x, int y, int w, int h)
{
	int cw = w / 8, ch = h / 6;

	if (!x || !y || x == w - 1 || y == h - 1)
		return 3;
	if (x < cw && y < ch)
		return 3;
	if (x >= w - cw && y < ch)
		return 0;
	if (x < cw && y >= h - ch)
		return 1;
	if (x >= w - cw && y >= h - ch)
		return x < w - cw / 2 ? 1 : 0;
	if (x >= w * 3 / 8 && x < w * 5 / 8 && y >= h * 3 / 8 && y < h * 5 / 8)
		return (x ^ y) & 1 ? 3 : 0;
	return 2;
}

/* Ausschnitt (x, y, w, h) des Puffers mit dem Muster, ringsum @around */
static void pattern_yuv(struct buf *b, int x, int y, int w, int h, uint8_t around)
{
	fill_yuv(b, around, 128, 128);
	buf_sync(b, true);
	for (int j = 0; j < h; j++)
		for (int i = 0; i < w; i++)
			b->map[(size_t)(y + j) * b->pitch + x + i] = grey_y[pattern(i, j, w, h)];
	buf_sync(b, false);
}

/*
 * Dasselbe in RGB, gedreht und gespiegelt wie DRM es verlangt: erst spiegeln,
 * dann gegen den Uhrzeigersinn drehen (drm_rect_rotate()).
 */
static void pattern_rgb(struct buf *b, int x, int y, int w, int h, uint32_t rot)
{
	for (int j = 0; j < h; j++) {
		for (int i = 0; i < w; i++) {
			int u = rot & DRM_MODE_REFLECT_X ? w - 1 - i : i;
			int v = rot & DRM_MODE_REFLECT_Y ? h - 1 - j : j;
			int tx = u, ty = v;

			switch (rot & DRM_MODE_ROTATE_MASK) {
			case DRM_MODE_ROTATE_90:
				tx = v;
				ty = w - 1 - u;
				break;
			case DRM_MODE_ROTATE_180:
				tx = w - 1 - u;
				ty = h - 1 - v;
				break;
			case DRM_MODE_ROTATE_270:
				tx = h - 1 - v;
				ty = u;
				break;
			}
			((uint32_t *)(b->map + (size_t)(y + ty) * b->pitch))[x + tx] =
				0xff000000 | grey_rgb[pattern(i, j, w, h)];
		}
	}
}

/* Die Grautöne über L1 messen (NV12 einfarbig, 1:1, ganzer Bildschirm) */
static bool learn_greys(void)
{
	struct buf *v;
	bool ok = true;

	if (grey_known)
		return true;
	v = buf_new(DRM_FORMAT_NV12, D.w, D.h);
	if (!v)
		return check(false, "NV12-Puffer anlegen");
	for (unsigned int i = 0; i < GREYS && ok; i++) {
		int soll = lround((grey_y[i] - 16) * 255.0 / 219);
		struct scene s = { .l[0] = { .b = v } };
		struct crc c;
		int32_t m;

		fill_yuv(v, grey_y[i], 128, 128);
		if (!crc_of(&s, &c, "NV12 einfarbig")) {
			ok = false;
			break;
		}
		m = measure(&c, soll * 0x10101u, 6, true);
		ok = check(m >= 0 && abs((m & 255) - soll) <= 1,
			   "NV12 grau Y %3u → RGB %d (Soll %d)", grey_y[i], m < 0 ? -1 : m & 255,
			   soll);
		if (m < 0)
			say("  (keine 8-Bit-Farbe hat diese CRC: rechnet die Kette hier mit mehr als 8 Bit?)\n");
		else
			grey_rgb[i] = m;
	}
	buf_free(v);
	grey_known = ok;
	return ok;
}

/* ---------------------------------------------------------------- Zähler */

static const struct {
	const char *file, *label;
	bool bad;		/* darf nicht steigen */
} counters[] = {
	{ "dpp1", "Fehler", true },
	{ "dpp1", "Recovery", true },
	{ "ebenen", "Bilder ohne Video", true },
	{ "decon", "EXTRA-IRQs", true },
	{ "decon", "timeouts", true },
	{ "decon", "Starts ohne RUN", true },
	{ "decon", "*Seitenfehler ", true },	/* * = irgendwo in der Zeile */
	{ "decon", "Commits bei laufendem Bild", false },
	{ "ebenen", "Fenster geschrieben", false },
	{ "dpp1", "Bildenden DMA/DPP", false },
	{ "decon", "frame_dones", false },
};
static long before[ARRAY(counters)];

static long read_counter(unsigned int i)
{
	char path[256], line[512], *at;
	size_t len = strlen(counters[i].label);
	long v = -1;
	FILE *f;

	snprintf(path, sizeof(path), "%s/%s", dbg, counters[i].file);
	f = fopen(path, "r");
	if (!f)
		return -1;
	while (v < 0 && fgets(line, sizeof(line), f))
		if (*counters[i].label == '*' && (at = strstr(line, counters[i].label + 1)))
			v = strtol(at + len - 1, NULL, 10);
		else if (!strncmp(line, counters[i].label, len))
			v = strtol(line + len, NULL, 10);
	fclose(f);
	return v;
}

static void counters_start(void)
{
	n_commits = 0;
	C.lost = 0;
	for (unsigned int i = 0; i < ARRAY(counters); i++)
		before[i] = read_counter(i);
}

static void counters_end(void)
{
	if (!C.gs101)
		return;
	printf("  Zähler (Zuwachs bei %u Commits):", n_commits);
	for (unsigned int i = 0; i < ARRAY(counters); i++) {
		long n = read_counter(i);

		if (n < 0 || before[i] < 0)
			continue;
		printf(" %s %ld;", counters[i].label + (*counters[i].label == '*'), n - before[i]);
	}
	putchar('\n');
	for (unsigned int i = 0; i < ARRAY(counters); i++) {
		long n = read_counter(i);

		if (counters[i].bad && before[i] >= 0 && n > before[i])
			check(false, "%s: „%s“ um %ld gestiegen", counters[i].file,
			      counters[i].label + (*counters[i].label == '*'), n - before[i]);
	}
}

/* ------------------------------------------------------------------ Tests */

static void test_info(void)
{
	say("Karte /dev/dri/card%d (%s), Modus %ux%u@%u\n", D.minor, D.driver, D.w, D.h,
	    D.mode.vrefresh);
	for (unsigned int i = 0; i < D.n_planes; i++) {
		struct plane *p = &D.pl[i];

		printf("Ebene %u (Objekt %u, %s): Formate", i, p->id,
		       p->p[P_TYPE].val == 1 ? "Primär" : "Overlay");
		for (unsigned int k = 0; k < p->n_formats; k++)
			printf(" %.4s", (char *)&p->formats[k]);
		printf("\n  Eigenschaften:");
		for (int k = P_ZPOS; k < P_N; k++)
			if (p->p[k].id)
				printf(" %s=%llu%s", prop_name[k],
				       (unsigned long long)p->p[k].val,
				       p->p[k].immutable ? "(fest)" : "");
		putchar('\n');
		if (p->p[P_PIPELINE].id) {
			struct drm_mode_property_enum e[8];
			struct drm_mode_get_property g = {
				.prop_id = p->p[P_PIPELINE].id, .enum_blob_ptr = (uintptr_t)e,
				.count_enum_blobs = 8,
			};

			if (!xioctl(D.fd, DRM_IOCTL_MODE_GETPROPERTY, &g))
				for (unsigned int k = 0; k < MIN2(g.count_enum_blobs, 8u); k++)
					printf("  Farbkette %llu: %s\n",
					       (unsigned long long)e[k].value, e[k].name);
		}
	}
	check(D.n_planes == 2, "zwei Ebenen (video_ebene=1 beim Laden)");
	check(have_nv12(), "NV12 auf beiden Ebenen");
}

/* Bild mit Verläufen und Kleinteiligem, damit auch die Kompression zu tun hat */
static void probe_picture(uint8_t *to, unsigned int pitch)
{
	for (unsigned int y = 0; y < D.h; y++)
		for (unsigned int x = 0; x < D.w; x++)
			((uint32_t *)(to + (size_t)y * pitch))[x] =
				0xff000000 | (x * 255 / D.w) << 16 | (y * 255 / D.h) << 8 |
				((x ^ y) & 255);
}

static void restore(struct buf *b, const uint8_t *copy)
{
	for (unsigned int y = 0; y < D.h; y++)
		memcpy(b->map + (size_t)y * b->pitch, copy + (size_t)y * D.w * 4, D.w * 4);
}

/* Rechteck @w x @h ab (x, y) verändern: @xor auf jedes Pixel, 0 = schwarz/weiß umkehren */
static void disturb(struct buf *b, int x, int y, int w, int h, uint32_t xor)
{
	for (int j = y; j < y + h; j++)
		for (int i = x; i < x + w; i++) {
			uint32_t *p = (uint32_t *)(b->map + (size_t)j * b->pitch) + i;

			*p = xor ? *p ^ xor : (*p & 0x8000) ? 0xff000000 : 0xffffffff;
		}
}

/*
 * Schritt 3: ist die CRC als Messgerät brauchbar? Gleiches Bild aus zwei
 * Puffern muss gleich bleiben. Wie klein eine Änderung sein darf, die noch
 * auffällt, wird gestaffelt gemessen: hinter der DSC-Kompression kann ein
 * Pixel um eine Stufe verschwinden, ohne dass die CRC schlecht wäre. Pflicht
 * sind nur ein ganz anderes Bild und die 8x8-Blöcke in den vier Ecken. Gibt 0
 * zurück, wenn der Modus nicht taugt, sonst je höher, desto empfindlicher.
 */
static int crc_usable(int mode, bool verbose)
{
	const int L = D.w / 4 / 8 * 8, R = D.w * 3 / 4 / 8 * 8;
	const int T = D.h / 8 / 8 * 8, M = D.h / 2 / 8 * 8, B = D.h * 7 / 8 / 8 * 8;
	const struct { const char *name; int x, y, w, h; uint32_t xor; bool must; } probes[] = {
		{ "ein Pixel links, 1 Stufe", L, M, 1, 1, 0x000100, false },
		{ "ein Pixel rechts, 1 Stufe", R, M, 1, 1, 0x000100, false },
		{ "ein Pixel links, 32 Stufen", L, M, 1, 1, 0x202020, false },
		{ "ein Pixel rechts, 32 Stufen", R, M, 1, 1, 0x202020, false },
		{ "ein Pixel links, schwarz/weiß", L, M, 1, 1, 0, false },
		{ "ein Pixel rechts, schwarz/weiß", R, M, 1, 1, 0, false },
		{ "8x8 links, 1 Stufe", L, M, 8, 8, 0x010101, false },
		{ "8x8 rechts, 1 Stufe", R, M, 8, 8, 0x010101, false },
		{ "8x8 links oben, schwarz/weiß", L, T, 8, 8, 0, true },
		{ "8x8 rechts oben, schwarz/weiß", R, T, 8, 8, 0, true },
		{ "8x8 links unten, schwarz/weiß", L, B, 8, 8, 0, true },
		{ "8x8 rechts unten, schwarz/weiß", R, B, 8, 8, 0, true },
		{ "ganz anderes Bild", 0, 0, D.w, D.h, 0x5a3cc3, true },
	};
	const uint32_t flat[] = { 0x808080, 0x818181, 0x818080, 0x808180, 0x808081,
				  0x000000, 0x010101, 0xffffff, 0xfefefe };
	struct buf *a = full_rgb(), *b = full_rgb();
	struct crc first, c, f[ARRAY(flat)];
	int equal = 0, n = verbose ? 24 : 6, ret, missed = 0, twins = 0, found = 0;
	uint8_t *copy = malloc((size_t)D.w * 4 * D.h);	/* Puffer lesen ist langsam */
	bool ok = a && b && copy, back = true;
	struct scene sa, sb;

	if (!ok) {
		check(false, "Puffer anlegen");
		goto out;
	}
	probe_picture(copy, D.w * 4);
	restore(a, copy);
	restore(b, copy);
	sa = rgb_only(a);
	sb = rgb_only(b);
	ret = show_scene(&sa, false);
	if (ret) {
		ok = check(false, "erstes Bild: %s", strerror(-ret));
		goto out;
	}
	if (!crc_start(mode)) {		/* bei DRM nur mit laufendem CRTC */
		ok = check(false, "CRC einschalten: %s", strerror(errno));
		goto out;
	}
	crc_drain();
	ok = crc_of(&sb, &first, "RGB-Bild");
	for (int i = 0; ok && i < n; i++) {
		ok = crc_of(i & 1 ? &sb : &sa, &c, "RGB-Bild");
		equal += same(&c, &first);
	}
	if (verbose)
		say("  Modus %d: %d von %d gleich; CRC%s\n", mode, equal, n, crc_text(&first));
	for (unsigned int i = 0; ok && i < ARRAY(probes); i++) {
		bool seen;

		disturb(a, probes[i].x, probes[i].y, probes[i].w, probes[i].h, probes[i].xor);
		ok = crc_of(&sa, &c, probes[i].name);
		if (!ok)
			break;
		seen = !same(&c, &first);
		found += seen;
		missed += probes[i].must && !seen;
		if (verbose)
			say("    %-13s %s %s\n", seen ? "erkannt" : "nicht erkannt", crc_text(&c),
			    probes[i].name);
		/* a bis zum nächsten Bild wieder heil; gezeigt wird erst b */
		ok = crc_of(&sb, &c, "RGB-Bild");
		back = back && same(&c, &first);
		restore(a, copy);
	}
	/* Farbmesser: benachbarte einfarbige Bilder müssen sich unterscheiden */
	for (unsigned int i = 0; ok && i < ARRAY(flat); i++) {
		fill_rgb(a, 0xff000000 | flat[i]);
		ok = crc_of(&sa, &f[i], "einfarbig") && crc_of(&sb, &c, "RGB-Bild");
		if (ok && verbose)
			say("    einfarbig     %s %06x\n", crc_text(&f[i]), flat[i]);
		for (unsigned int k = 0; ok && k < i; k++) {
			if (!same(&f[i], &f[k]))
				continue;
			twins++;
			if (verbose)
				say("    einfarbig %06x und %06x haben dieselbe CRC\n", flat[k],
				    flat[i]);
		}
	}
	if (ok && verbose) {
		restore(a, copy);
		for (int i = 0; ok && i < 6; i++) {
			sleep_ms(300);		/* Hibernation nach 50 ms */
			ok = crc_of(i & 1 ? &sb : &sa, &c, "RGB-Bild nach Pause");
			back = back && same(&c, &first);
		}
		say("    danach und nach Pausen %s; einfarbige Bilder: %s\n",
		    back ? "wieder gleich" : "NICHT gleich",
		    twins ? "nicht alle unterscheidbar, Farbmesser unsicher" :
		    "alle unterscheidbar");
	}
	ok = ok && equal == n && !missed && back;
out:
	free(copy);
	buf_free(a);
	buf_free(b);
	return ok ? found + (twins ? 0 : 100) : 0;
}

/* Den empfindlichsten brauchbaren Modus nehmen, bei Gleichstand den ersten */
static bool crc_choose(bool verbose)
{
	int from = C.forced ? C.forced : 1, to = C.forced ? C.forced : C.gs101 ? 2 : 1;
	int best = 0, best_score = 0;
	static bool done;

	if (done && !verbose)
		return true;
	for (int m = from; m <= to && !stop_now; m++) {
		int score = crc_usable(m, verbose);

		if (score > best_score) {
			best = m;
			best_score = score;
		}
	}
	if (!best) {
		if (C.gs101)
			crc_start(0);
		return check(false, "CRC ist kein verlässliches Messgerät - alle weiteren Vergleiche entfallen");
	}
	done = true;
	if (!crc_start(best))
		return check(false, "CRC-Modus %d einschalten: %s", best, strerror(errno));
	crc_drain();
	if (verbose)
		check(true, "CRC brauchbar, genommen wird Modus %d", best);
	else
		say("  CRC-Modus %d%s\n", best,
		    best_score < 100 ? ", unterscheidet Nachbarfarben nicht immer" : "");
	return true;
}

static void test_crc(void)
{
	crc_choose(true);
}

/* Schritt 3: zweites Fenster ohne zweiten DMA (debugfs "fenster-test") */
static void test_fenster(void)
{
	const int X = 100, Y = 200, W = 401, H = 303;	/* Loch */
	struct buf *pic, *hole, *ref;
	struct crc copy, c, r;
	struct scene s;
	char cmd[96];
	uint32_t half;
	int32_t m;

	if (!C.gs101) {
		skip("fenster-test gibt es nur im Treiber gs101-drm");
		return;
	}
	pic = full_rgb();
	hole = buf_new(DRM_FORMAT_ARGB8888, D.w, D.h);
	ref = full_rgb();
	if (!pic || !hole || !ref)
		return;
	for (int i = 0; i < GREYS; i++)
		grey_rgb[i] = grey_known ? grey_rgb[i] : lround((grey_y[i] - 16) * 255.0 / 219) * 0x10101u;
	pattern_rgb(pic, 0, 0, D.w, D.h, 0);
	dbg_write("fenster-test", "off");
	s = rgb_only(pic);
	if (!crc_of(&s, &copy, "Bild"))
		goto out;
	dbg_write("fenster-test", "user");
	if (crc_of(&s, &c, "Bild mit USER_DEFINED"))
		check(same(&c, &copy), "USER_DEFINED statt COPY: gleiches Bild");

	/* Farbfenster unter dem Loch, ringsum im Loch schwarz */
	memcpy(hole->map, pic->map, hole->size < pic->size ? hole->size : pic->size);
	rect_rgb(hole, X, Y, W, H, 0);
	memcpy(ref->map, pic->map, ref->size < pic->size ? ref->size : pic->size);
	rect_rgb(ref, X, Y, W, H, 0xff000000);
	rect_rgb(ref, X + 33, Y + 21, 120, 77, 0xff80ff40);
	snprintf(cmd, sizeof(cmd), "below %d %d 120 77 80ff40", X + 33, Y + 21);
	check(dbg_write("fenster-test", cmd), "fenster-test %s", cmd);
	s = rgb_only(hole);
	if (!crc_of(&s, &c, "Farbfenster unten"))
		goto out;
	dbg_write("fenster-test", "off");
	s = rgb_only(ref);
	if (crc_of(&s, &r, "Vergleichsbild"))
		check(same(&c, &r), "Farbfenster unter dem Loch: Lage und Farbe stimmen, Rest schwarz");

	/* Farbfenster über dem Bild */
	memcpy(ref->map, pic->map, ref->size < pic->size ? ref->size : pic->size);
	rect_rgb(ref, X, Y, W, H, 0xff2060c0);
	snprintf(cmd, sizeof(cmd), "above %d %d %d %d 2060c0", X, Y, W, H);
	dbg_write("fenster-test", cmd);
	s = rgb_only(pic);
	if (!crc_of(&s, &c, "Farbfenster oben"))
		goto out;
	dbg_write("fenster-test", "off");
	s = rgb_only(ref);
	if (crc_of(&s, &r, "Vergleichsbild"))
		check(same(&c, &r), "Farbfenster über dem Bild");

	/* halb durchsichtig: 64 + 200 * (1 - 128/255) */
	fill_rgb(hole, 0x80404040);
	half = lround(64 + 200 * (1 - 128 / 255.0));
	snprintf(cmd, sizeof(cmd), "below 0 0 %u %u c8c8c8", D.w, D.h);
	dbg_write("fenster-test", cmd);
	s = rgb_only(hole);
	if (!crc_of(&s, &c, "halb durchsichtig"))
		goto out;
	dbg_write("fenster-test", "off");
	m = measure(&c, half * 0x10101u, 4, true);
	check(m >= 0 && abs((m & 255) - (int)half) <= 1,
	      "Pixel-Alpha 128 über Grau 200: %d (Soll %u)", m < 0 ? -1 : m & 255, half);
out:
	dbg_write("fenster-test", "off");
	buf_free(pic);
	buf_free(hole);
	buf_free(ref);
}

/* Schritt 4: eingebautes Muster des DMA, liest keinen Bildspeicher */
static void test_muster(void)
{
	struct buf *v = buf_new(DRM_FORMAT_NV12, D.w, D.h);
	struct scene s = { .l[0] = { .b = v } };
	struct crc c, first;
	int equal = 0;
	int32_t m;

	if (!v)
		return;
	if (!C.gs101) {
		skip("dpp1_muster gibt es nur im Treiber gs101-drm");
		goto out;
	}
	fill_yuv(v, 16, 128, 128);
	check(dbg_write("dpp1_muster", "Y"), "dpp1_muster einschalten");
	if (!crc_of(&s, &first, "Muster"))
		goto out;
	for (int i = 0; i < 8 && crc_of(&s, &c, "Muster"); i++)
		equal += same(&c, &first);
	check(equal == 8, "Muster steht (%d von 8 gleich)", equal);
	/* 0xff in Y, U und V: BT.601 begrenzt ergibt 255, 125, 255 */
	m = measure(&first, 0xff7dff, 3, false);
	if (m < 0)
		m = measure(&first, 0x000000, 0, false);
	say("  Muster entspricht RGB %06x%s\n", m < 0 ? 0 : m,
	    m < 0 ? " (nicht erkannt, nur Hinweis)" : m ? "" : " (schwarz: Muster kommt nicht an)");
out:
	dbg_write("dpp1_muster", "N");
	if (C.gs101) {
		/* einmal ohne Muster, damit das Register zurück ist */
		s.l[0].b = v;
		show_scene(&s, false);
		crc_drain();
	}
	buf_free(v);
}

/* Erwartete Farbe nach der Norm */
static uint32_t yuv_to_rgb_c(int y, int u, int v, int norm, bool full, double chroma)
{
	static const double kr[] = { 0.299, 0.2126, 0.2627 }, kb[] = { 0.114, 0.0722, 0.0593 };
	double Y = full ? y / 255.0 : (y - 16) / 219.0;
	double cb = (u - 128) * chroma / (full ? 255.0 : 224.0);
	double cr = (v - 128) * chroma / (full ? 255.0 : 224.0);
	double c[3];
	uint32_t rgb = 0;

	c[0] = Y + 2 * (1 - kr[norm]) * cr;
	c[2] = Y + 2 * (1 - kb[norm]) * cb;
	c[1] = (Y - kr[norm] * c[0] - kb[norm] * c[2]) / (1 - kr[norm] - kb[norm]);
	for (int i = 0; i < 3; i++)
		rgb = rgb << 8 | (uint32_t)lround(fmin(fmax(c[i], 0), 1) * 255);
	return rgb;
}

static uint32_t yuv_to_rgb(int y, int u, int v, int norm, bool full)
{
	return yuv_to_rgb_c(y, u, v, norm, full, 1);
}

static int rgb_dist(uint32_t a, uint32_t b)
{
	int max = 0;

	for (int k = 0; k < 24; k += 8)
		max = MAX2(max, abs((int)(a >> k & 255) - (int)(b >> k & 255)));
	return max;
}

/* Wird die Szene wie gewünscht abgelehnt? (nur geprüft, nichts gesendet) */
static void expect_reject(const struct scene *s, const char *what)
{
	int ret = show_scene(s, true);

	/* ERANGE: drm_atomic_helper_check_plane_state() bei zu großer Skalierung */
	check(ret == -EINVAL || ret == -ERANGE, "abgelehnt: %s (%s)", what,
	      ret ? strerror(-ret) : "angenommen!");
}

/* Schritt 4: NV12 1:1 gegen RGB, Lage, Reihenfolge, Beschneidung, NV21 */
static void test_nv12(void)
{
	int vw = MIN2(D.w - 120, 640u), vh = MIN2(D.h - 160, 480u), vx = 61, vy = 77;
	struct buf *v = NULL, *ref = NULL, *hole = NULL, *nv21 = NULL, *big = NULL, *full = NULL;
	struct crc c, r;
	struct scene s;

	if (!have_nv12()) {
		check(false, "NV12 auf beiden Ebenen nötig (video_ebene=1 beim Laden?)");
		return;
	}
	if (!learn_greys())
		return;
	full = buf_new(DRM_FORMAT_NV12, D.w, D.h);
	ref = full_rgb();
	hole = buf_new(DRM_FORMAT_ARGB8888, D.w, D.h);
	v = buf_new(DRM_FORMAT_NV12, vw, vh);
	big = buf_new(DRM_FORMAT_NV12, vw + 208, vh + 96);
	nv21 = buf_new(DRM_FORMAT_NV21, D.w, D.h);
	if (!full || !ref || !hole || !v || !big || !nv21) {
		check(false, "Puffer anlegen");
		goto out;
	}

	/* ganzer Bildschirm, nur L1 */
	pattern_yuv(full, 0, 0, D.w, D.h, 235);
	pattern_rgb(ref, 0, 0, D.w, D.h, 0);
	s = (struct scene){ .l[0] = { .b = full } };
	if (crc_of(&s, &c, "NV12 bildschirmfüllend") &&
	    (s = rgb_only(ref), crc_of(&s, &r, "Vergleichsbild")))
		check(same(&c, &r), "NV12 bildschirmfüllend auf Ebene 0, Pixel für Pixel wie RGB");
	s = (struct scene){ .l[1] = { .b = full, .zpos = 1 } };
	if (crc_of(&s, &c, "NV12 auf Ebene 1"))
		check(same(&c, &r), "dasselbe auf Ebene 1");

	/* Video über der Oberfläche; Oberfläche mit Muster, Video woanders */
	pattern_yuv(v, 0, 0, vw, vh, 16);
	fill_rgb(ref, 0xff204060);
	pattern_rgb(ref, vx, vy, vw, vh, 0);
	fill_rgb(hole, 0xff204060);
	s = rgb_only(ref);
	if (!crc_of(&s, &r, "Vergleichsbild"))
		goto out;
	s = (struct scene){ .l[0] = { .b = hole },
			    .l[1] = { .b = v, .dx = vx, .dy = vy, .zpos = 1 } };
	if (crc_of(&s, &c, "Video oben"))
		check(same(&c, &r), "Video über der Oberfläche an %d,%d", vx, vy);

	/* Video unter einem Loch der Oberfläche */
	rect_rgb(hole, vx, vy, vw, vh, 0);
	if (D.pl[0].p[P_ZPOS].immutable) {
		s = (struct scene){ .l[1] = { .b = hole },
				    .l[0] = { .b = v, .dx = vx, .dy = vy } };
	} else {
		s = (struct scene){ .l[0] = { .b = hole, .zpos = 1 },
				    .l[1] = { .b = v, .dx = vx, .dy = vy, .zpos = 0 } };
	}
	if (crc_of(&s, &c, "Video unten"))
		check(same(&c, &r), "Video unter einem Loch der Oberfläche");
	if (!D.pl[0].p[P_ZPOS].immutable) {
		s = (struct scene){ .l[1] = { .b = hole, .zpos = 1 },
				    .l[0] = { .b = v, .dx = vx, .dy = vy, .zpos = 0 } };
		if (crc_of(&s, &c, "Rollen getauscht"))
			check(same(&c, &r), "dasselbe mit vertauschten Ebenen");
	}

	/* Beschneidung: ringsum schwarz statt grau, jedes falsche Pixel fällt auf */
	pattern_yuv(big, 78, 34, vw, vh, 16);
	s = (struct scene){ .l[0] = { .b = solid[0] }, .l[1] = {
		.b = big, .sx = 78, .sy = 34, .sw = vw, .sh = vh, .dx = vx, .dy = vy, .zpos = 1 } };
	fill_rgb(solid[0], 0xff204060);
	if (crc_of(&s, &c, "Beschneidung"))
		check(same(&c, &r), "Ausschnitt 78,34 aus größerem Puffer");

	/* halb durchsichtiges Video (Alpha der Ebene) über Schwarz */
	if (D.pl[1].p[P_ALPHA].id) {
		int32_t m;
		int soll = lround((grey_rgb[2] & 255) * 0x8000 / 65535.0);

		fill_yuv(full, grey_y[2], 128, 128);
		fill_rgb(solid[0], 0xff000000);
		s = (struct scene){ .l[0] = { .b = solid[0] },
				    .l[1] = { .b = full, .alpha = 0x8000, .zpos = 1 } };
		if (crc_of(&s, &c, "Alpha der Ebene")) {
			m = measure(&c, soll * 0x10101u, 4, true);
			check(m >= 0 && abs((m & 255) - soll) <= 1,
			      "Video mit halbem Alpha über Schwarz: %d (Soll %d)",
			      m < 0 ? -1 : m & 255, soll);
		}
	}

	/* Rot (Y 81, U 90, V 240): zeigt, ob U und V richtig herum sind */
	for (int i = 0; i < 2; i++) {
		struct buf *b = i ? nv21 : full;
		uint32_t soll = yuv_to_rgb(81, 90, 240, 0, false);
		uint32_t falsch = yuv_to_rgb(81, 240, 90, 0, false);
		int32_t m;

		fill_yuv(b, 81, 90, 240);
		s = (struct scene){ .l[0] = { .b = b } };
		if (!crc_of(&s, &c, i ? "NV21" : "NV12"))
			continue;
		m = measure(&c, soll, 3, false);
		if (m >= 0)
			check(true, "%s rot: %06x (Soll %06x)", i ? "NV21" : "NV12", m, soll);
		else if ((m = measure(&c, falsch, 3, false)) >= 0)
			check(false, "%s: U und V VERTAUSCHT (%06x statt %06x)",
			      i ? "NV21" : "NV12", m, soll);
		else
			check(false, "%s rot: Farbe nicht erkannt (Soll %06x)",
			      i ? "NV21" : "NV12", soll);
	}

	/* was der Treiber ablehnen muss */
	if (!strcmp(D.driver, "gs101-drm")) {
		s = (struct scene){ .l[0] = { .b = full }, .l[1] = { .b = v, .zpos = 1 } };
		expect_reject(&s, "zwei Videos");
		s = (struct scene){ .l[0] = { .b = ref }, .l[1] = { .b = hole, .zpos = 1 } };
		expect_reject(&s, "zwei Oberflächen");
		s = (struct scene){ .l[1] = { .b = v, .dw = vw / 5, .dh = vh / 5, .zpos = 1 } };
		expect_reject(&s, "Verkleinerung 5:1");
	}
out:
	buf_free(full);
	buf_free(ref);
	buf_free(hole);
	buf_free(v);
	buf_free(big);
	buf_free(nv21);
}

static const char * const enc_name[] = {
	"ITU-R BT.601 YCbCr", "ITU-R BT.709 YCbCr", "ITU-R BT.2020 YCbCr"
};
static const char * const range_name[] = { "YCbCr limited range", "YCbCr full range" };
static const char * const matrix_name[3][2] = {
	{ "YCbCr 601 Limited to RGB", "YCbCr 601 Full to RGB" },
	{ "YCbCr 709 Limited to RGB", "YCbCr 709 Full to RGB" },
	{ "YCbCr 2020 NC Limited to RGB", "YCbCr 2020 NC Full to RGB" },
};

/*
 * Schritt 5: Farbmatrix mit dem Farbmesser. Bei "voll" skaliert die fest
 * verdrahtete Matrix des gs101 Cb und Cr trotzdem mit 219/224, wie Androids
 * eigene Tabelle (exynos_dpp_coef.h:315-320): dort ist das der Sollwert, und
 * der Abstand zur genauen Norm (bis 5 Stufen) wird nur genannt.
 */
static void test_farben(void)
{
	static const uint8_t col[][3] = {
		{ 126, 128, 128 }, { 100, 100, 160 }, { 150, 160, 90 }, { 120, 90, 110 },
		{ 81, 90, 240 }, { 145, 54, 34 }, { 41, 240, 110 },
	};
	struct buf *v = buf_new(DRM_FORMAT_NV12, D.w, D.h);

	if (!v)
		return;
	for (int n = 0; n < 3 && !stop_now; n++) {
		for (int full = 0; full < 2 && !stop_now; full++) {
			double chroma = full && C.gs101 ? 219 / 224.0 : 1;
			int max = 0, norm = 0, bad = 0;

			printf("  %s, %s:", enc_name[n], range_name[full]);
			for (unsigned int i = 0; i < ARRAY(col) && !stop_now; i++) {
				const uint8_t *p = col[i];
				uint32_t exact = yuv_to_rgb(p[0], p[1], p[2], n, full);
				uint32_t soll = yuv_to_rgb_c(p[0], p[1], p[2], n, full, chroma);
				struct scene s = { .l[0] = { .b = v, .enc = enc_name[n],
							     .range = range_name[full] } };
				struct crc c;
				int32_t m;

				fill_yuv(v, p[0], p[1], p[2]);
				if (!crc_of(&s, &c, "Farbe"))
					goto out;
				m = measure(&c, soll, 3, false);
				if (m < 0 && exact != soll)
					m = measure(&c, exact, 3, false);
				if (m < 0) {
					printf(" %06x→?", soll);
					bad++;
					continue;
				}
				max = MAX2(max, rgb_dist(m, soll));
				norm = MAX2(norm, rgb_dist(m, exact));
				printf(" %06x→%06x", soll, m);
			}
			putchar('\n');
			check(!bad && max <= 1, "%s: größte Abweichung %d, nicht erkannt %d",
			      chroma < 1 ? "wie Androids Matrix" : "Norm", max, bad);
			if (chroma < 1)
				say("         gegen die genaue Norm: bis %d Stufen\n", norm);
		}
	}
out:
	buf_free(v);
}

/* Schritt 5: Skalierer. Einfarbig muss einfarbig bleiben, der Rand exakt sitzen */
static void test_skalieren(void)
{
	struct { int sw, sh, dw, dh; } t[] = {
		{ 1920, 1080, D.w, D.w * 9 / 16 / 2 * 2 },	/* 1080p hochkant */
		{ 1280, 720, D.w, D.w * 9 / 16 / 2 * 2 },
		{ 640, 360, D.w, D.w * 9 / 16 / 2 * 2 },
		{ 1024, 512, 256, 128 },			/* 4:1 */
		{ 64, 64, 512, 512 },				/* 1:8 */
		{ 640, 480, 333, 777 },				/* ungleich, krumm */
		{ 1920, 1080, 1001, 1080 },			/* nur waagerecht */
		{ 640, 1080, 640, 541 },			/* nur senkrecht */
	};
	struct buf *bg = full_rgb(), *ref = full_rgb();

	if (!bg || !ref || !learn_greys())
		goto out;
	for (unsigned int i = 0; i < ARRAY(t) && !stop_now; i++) {
		struct buf *v = buf_new(DRM_FORMAT_NV12, t[i].sw, t[i].sh);
		int dx = MIN2((int)D.w - t[i].dw, 35), dy = MIN2((int)D.h - t[i].dh, 51);
		struct scene s;
		struct crc c, r;

		if (!v || dx < 0 || dy < 0) {
			skip("%dx%d → %dx%d", t[i].sw, t[i].sh, t[i].dw, t[i].dh);
			buf_free(v);
			continue;
		}
		fill_yuv(v, grey_y[2], 128, 128);
		fill_rgb(bg, 0xff203040);
		fill_rgb(ref, 0xff203040);
		rect_rgb(ref, dx, dy, t[i].dw, t[i].dh, 0xff000000 | grey_rgb[2]);
		s = (struct scene){ .l[0] = { .b = bg }, .l[1] = {
			.b = v, .dx = dx, .dy = dy, .dw = t[i].dw, .dh = t[i].dh, .zpos = 1 } };
		if (crc_of(&s, &c, "skaliert") &&
		    (s = rgb_only(ref), crc_of(&s, &r, "Vergleichsbild")))
			check(same(&c, &r), "%dx%d → %dx%d an %d,%d: Fläche und Rand exakt",
			      t[i].sw, t[i].sh, t[i].dw, t[i].dh, dx, dy);
		buf_free(v);
	}
out:
	buf_free(bg);
	buf_free(ref);
}

static const struct { uint32_t rot; const char *name; } rots[] = {
	{ DRM_MODE_ROTATE_0, "0°" },
	{ DRM_MODE_ROTATE_90, "90°" },
	{ DRM_MODE_ROTATE_180, "180°" },
	{ DRM_MODE_ROTATE_270, "270°" },
	{ DRM_MODE_ROTATE_0 | DRM_MODE_REFLECT_X, "gespiegelt X" },
	{ DRM_MODE_ROTATE_0 | DRM_MODE_REFLECT_Y, "gespiegelt Y" },
	{ DRM_MODE_ROTATE_90 | DRM_MODE_REFLECT_X, "gespiegelt X, 90°" },
	{ DRM_MODE_ROTATE_90 | DRM_MODE_REFLECT_Y, "gespiegelt Y, 90°" },
};

/* Bild mit vielen Einzelheiten und Farben, @phase verschiebt den Inhalt */
static void busy_yuv(struct buf *b, int phase)
{
	buf_sync(b, true);
	for (uint32_t y = 0; y < b->h; y++)
		for (uint32_t x = 0; x < b->w; x++)
			b->map[(size_t)y * b->pitch + x] =
				16 + ((x + phase * 7) * 5 ^ (y + phase * 3) * 3) % 220;
	for (uint32_t y = 0; y < b->h / 2; y++)
		for (uint32_t x = 0; x < b->w / 2; x++) {
			uint8_t *c = b->map + b->c_off + (size_t)y * b->pitch + x * 2;

			c[0] = 64 + (x + phase * 5) % 128;
			c[1] = 64 + (y + phase * 9) % 128;
		}
	buf_sync(b, false);
}

/*
 * Schritt 5: Bild ragt über den Bildschirm hinaus oder der Ausschnitt ist krumm.
 * Bei Plasmas Skalierung 2,75 ist ein Vollbild 1081 Pixel breit; der DRM-Kern
 * schneidet eins ab, und die Quelle bekommt Bruchteile. Der Treiber rundet sie
 * wie Androids HWC auf gerade Pixel (@x @y @w @h). Das Bild muss genau so
 * aussehen, als hätte der Client diese Pixel selbst verlangt.
 */
static void test_rand(void)
{
	static const struct {
		const char *name;
		uint32_t rot;
		int dx, dy, dw, dh;
		double sx, sy, sw, sh;	/* Ausschnitt des Clients, 0 = alles */
		int x, y, w, h;
	} t[] = {
		{ "1081 breit an 0 (KWin)", DRM_MODE_ROTATE_0, 0, 896, 1081, 608,
		  0, 0, 0, 0, 0, 0, 1918, 1080 },
		{ "1081 breit an -1", DRM_MODE_ROTATE_0, -1, 896, 1081, 608,
		  0, 0, 0, 0, 2, 0, 1918, 1080 },
		{ "90°, 1081 breit an 0", DRM_MODE_ROTATE_90, 0, 239, 1081, 1922,
		  0, 0, 0, 0, 0, 0, 1920, 1078 },
		{ "90°, 1081 breit an -1", DRM_MODE_ROTATE_90, -1, 239, 1081, 1922,
		  0, 0, 0, 0, 0, 0, 1920, 1080 },
		{ "270°, 1081 breit an 0", DRM_MODE_ROTATE_270, 0, 239, 1081, 1922,
		  0, 0, 0, 0, 0, 0, 1920, 1080 },
		{ "270°, 1081 breit an -1", DRM_MODE_ROTATE_270, -1, 239, 1081, 1922,
		  0, 0, 0, 0, 0, 0, 1920, 1078 },
		{ "90°, 1081×2401", DRM_MODE_ROTATE_90, 0, 0, 1081, 2401,
		  0, 0, 0, 0, 0, 0, 1920, 1078 },
		{ "halb links draußen", DRM_MODE_ROTATE_0, -541, 896, 1081, 608,
		  0, 0, 0, 0, 960, 0, 960, 1080 },
		{ "Ausschnitt 1,1 1000×500", DRM_MODE_ROTATE_0, 40, 896, 1000, 500,
		  1, 1, 1000, 500, 2, 2, 998, 498 },
		{ "Ausschnitt 0,5 breit 1000,75", DRM_MODE_ROTATE_0, 40, 896, 1000, 500,
		  0.5, 0, 1000.75, 500, 0, 0, 1002, 500 },
	};
	struct buf *v = buf_new(DRM_FORMAT_NV12, 1920, 1080), *bg = full_rgb();

	if (!v || !bg)
		goto out;
	if (!C.gs101 || D.w != 1080 || D.h != 2400) {
		skip("nur auf dem gs101 mit 1080×2400 (braucht den Skalierer)");
		goto out;
	}
	busy_yuv(v, 0);
	fill_rgb(bg, 0xff203040);
	for (unsigned int i = 0; i < ARRAY(t) && !stop_now; i++) {
		int x1 = MAX2(t[i].dx, 0), y1 = MAX2(t[i].dy, 0);
		int x2 = MIN2(t[i].dx + t[i].dw, (int)D.w), y2 = MIN2(t[i].dy + t[i].dh, (int)D.h);
		struct scene s = { .l[0] = { .b = bg }, .l[1] = {
			.b = v, .rot = t[i].rot, .zpos = 1,
			.sx = t[i].sx, .sy = t[i].sy, .sw = t[i].sw, .sh = t[i].sh,
			.dx = t[i].dx, .dy = t[i].dy, .dw = t[i].dw, .dh = t[i].dh } };
		struct crc c, want, off;

		if (!crc_of(&s, &c, t[i].name))
			continue;
		s.l[1] = (struct layer){ .b = v, .rot = t[i].rot, .zpos = 1,
			.sx = t[i].x, .sy = t[i].y, .sw = t[i].w, .sh = t[i].h,
			.dx = x1, .dy = y1, .dw = x2 - x1, .dh = y2 - y1 };
		if (!crc_of(&s, &want, "Vergleichsbild"))
			continue;
		/* zwei Pixel weniger: Sieht die CRC den Unterschied überhaupt? */
		s.l[1].sh -= 2;
		if (!crc_of(&s, &off, "Gegenprobe"))
			continue;
		check(same(&c, &want) && !same(&off, &want), "%s: wie Quelle %d,%d %d×%d%s",
		      t[i].name, t[i].x, t[i].y, t[i].w, t[i].h,
		      same(&off, &want) ? " (Gegenprobe gleich, Vergleich taugt nicht)" : "");
	}
out:
	buf_free(v);
	buf_free(bg);
}

/* Schritt 5: alle acht Lagen; bei Ungleichheit wird gesagt, welche es wirklich ist */
static void test_drehen(void)
{
	int vw = MIN2(D.w - 120, 640u) / 2 * 2, vh = MIN2(MIN2(D.h - 160, 480u), D.w - 120) / 2 * 2;
	struct buf *v = buf_new(DRM_FORMAT_NV12, vw, vh), *bg = full_rgb(), *ref = full_rgb();
	struct crc want[ARRAY(rots)];
	struct scene s;

	if (!v || !bg || !ref || !learn_greys())
		goto out;
	pattern_yuv(v, 0, 0, vw, vh, 16);
	fill_rgb(bg, 0xff102030);
	for (unsigned int i = 0; i < ARRAY(rots); i++) {
		fill_rgb(ref, 0xff102030);
		pattern_rgb(ref, 61, 77, vw, vh, rots[i].rot);
		s = rgb_only(ref);
		if (!crc_of(&s, &want[i], "Vergleichsbild"))
			goto out;
	}
	for (unsigned int i = 0; i < ARRAY(rots) && !stop_now; i++) {
		bool turned = rots[i].rot & (DRM_MODE_ROTATE_90 | DRM_MODE_ROTATE_270);
		const char *is = "keiner der acht Lagen gleich";
		struct crc c;

		s = (struct scene){ .l[0] = { .b = bg }, .l[1] = {
			.b = v, .dx = 61, .dy = 77, .dw = turned ? vh : vw, .dh = turned ? vw : vh,
			.rot = rots[i].rot, .zpos = 1 } };
		if (!crc_of(&s, &c, rots[i].name))
			continue;
		for (unsigned int k = 0; k < ARRAY(rots); k++)
			if (same(&c, &want[k]))
				is = rots[k].name;
		check(same(&c, &want[i]), "verlangt %s, gezeigt: %s", rots[i].name, is);
	}
out:
	buf_free(v);
	buf_free(bg);
	buf_free(ref);
}

/*
 * Bis Kernel r932 startet CRC-Modus 2 im Commit neu, bei Flip am Bildstart also
 * mitten im alten Bild: dort muss der Flip am Bildende kommen. Neuere Kernel
 * starten am Bildende neu (Kopfzeile von debugfs "crc"), dort bleibt alles im
 * Normalbetrieb.
 */
#define FLIP_PARAM "/sys/module/gs101_drm/parameters/flip_bei_start"
static char flip_old;

static void flip_at_end(void)
{
	char path[256], line[256] = "", v = 0;
	FILE *f;

	if (!C.gs101 || C.mode != 2 || flip_old)
		return;
	snprintf(path, sizeof(path), "%s/crc", dbg);
	f = fopen(path, "r");
	if (f) {
		if (!fgets(line, sizeof(line), f))
			line[0] = 0;
		fclose(f);
	}
	if (strstr(line, "am Bildende"))
		return;
	f = fopen(FLIP_PARAM, "r");
	if (f) {
		if (fread(&v, 1, 1, f) != 1)
			v = 0;
		fclose(f);
	}
	if ((v == 'Y' || v == '1') && write_file(FLIP_PARAM, "0")) {
		flip_old = v;
		say("  alter Kernel: Flip für diese Messung am Bildende (flip_bei_start=0)\n");
	}
}

static void flip_restore(void)
{
	if (flip_old && !write_file(FLIP_PARAM, "1"))
		say("  flip_bei_start ließ sich nicht zurückstellen: von Hand auf 1\n");
	flip_old = 0;
}

/* Bewegtes Bild: @n Commits zwischen Szenen, alle CRC müssen bekannt sein */
static void run_loop(struct scene *sc, unsigned int n_sc, unsigned long n, const char *what)
{
	struct crc known[8], c[64];
	unsigned long i, wrong = 0, got = 0, slow = 0;
	double t0, t, last, max = 0;
	int ret = 0;

	for (unsigned int k = 0; k < n_sc; k++)
		if (!crc_of(&sc[k], &known[k], what))
			return;
	crc_drain();
	flip_at_end();
	crc_open();
	t0 = last = now_ms();
	for (i = 0; i < n && !stop_now; i++) {
		ret = show_scene(&sc[i % n_sc], false);
		if (ret)
			break;
		t = now_ms();
		if (t - last > 1.8 * 1000 / D.mode.vrefresh)
			slow++;
		max = MAX2(max, t - last);
		last = t;
		if (!C.gs101 || i % 32 == 31 || i == n - 1) {
			unsigned int m;

			if (i == n - 1)
				sleep_ms(40);
			while ((m = crc_read(c, 64))) {
				for (unsigned int k = 0; k < m; k++) {
					bool ok = false;

					for (unsigned int j = 0; j < n_sc; j++)
						ok |= same(&c[k], &known[j]);
					wrong += !ok;
				}
				got += m;
				if (!C.gs101)
					break;
			}
		}
	}
	t = now_ms() - t0;
	check(!ret, "%s: %lu Commits in %.1f s (%.1f/s)%s%s", what, i, t / 1000, i * 1000 / t,
	      ret ? ", Abbruch: " : "", ret ? strerror(-ret) : "");
	check(!wrong && got, "%lu Prüfsummen gelesen, %lu falsche Bilder%s", got, wrong,
	      C.lost ? " (einige nicht gelesen)" : "");
	say("  Abstand über 1,8 Bildern: %lu×, längster %.1f ms\n", slow, max);
	crc_drain();
	flip_restore();
}

static void test_flips(unsigned long n)
{
	struct buf *a = buf_new(DRM_FORMAT_NV12, 1920, 1080);
	struct buf *b = buf_new(DRM_FORMAT_NV12, 1920, 1080);
	struct buf *bg = full_rgb();
	int dh = D.w * 9 / 16 / 2 * 2;
	struct scene s[2];

	if (!a || !b || !bg)
		goto out;
	busy_yuv(a, 0);
	busy_yuv(b, 1);
	fill_rgb(bg, 0xff101010);
	s[0] = (struct scene){ .l[0] = { .b = bg },
		.l[1] = { .b = a, .dy = 100, .dw = D.w, .dh = dh, .zpos = 1 } };
	if (D.w < 1080 || strcmp(D.driver, "gs101-drm")) {	/* vkms skaliert nicht */
		s[0].l[1].sw = s[0].l[1].dw = 640;
		s[0].l[1].sh = s[0].l[1].dh = 480;
	}
	s[1] = s[0];
	s[1].l[1].b = b;
	run_loop(s, 2, n ? n : 10000, "Video 1080p, jedes Bild neu");
out:
	buf_free(a);
	buf_free(b);
	buf_free(bg);
}

static void test_anaus(unsigned long n)
{
	struct buf *v = buf_new(DRM_FORMAT_NV12, 640, 480), *bg = full_rgb();
	struct scene s[2];

	if (!v || !bg)
		goto out;
	busy_yuv(v, 0);
	fill_rgb(bg, 0xff336699);
	s[0] = (struct scene){ .l[0] = { .b = bg },
			       .l[1] = { .b = v, .dx = 40, .dy = 60, .zpos = 1 } };
	s[1] = rgb_only(bg);
	run_loop(s, 2, 2 * (n ? n : 1000), "Video-Ebene an und aus");
out:
	buf_free(v);
	buf_free(bg);
}

/*
 * Schritt 6: Bedarf springt mit jedem zweiten Bild. Bei 60 Hz verlangt das
 * kleine Video DISP 134 MHz, 4K gedreht 465, 4K gedreht und flach 664 MHz und
 * dazu MIF 546 MHz (90 Hz: 267, 664, 664 und MIF 1716).
 */
static void test_takte(unsigned long n)
{
	struct buf *small, *bg, *k4;
	struct scene s[6];

	if (!C.gs101) {
		skip("nur gs101-drm");
		return;
	}
	small = buf_new(DRM_FORMAT_NV12, 640, 480);
	k4 = buf_new(DRM_FORMAT_NV12, 3840, 2160);
	bg = full_rgb();
	if (!small || !k4 || !bg) {
		check(false, "Puffer anlegen");
		goto out;
	}
	busy_yuv(small, 0);
	busy_yuv(k4, 1);
	fill_rgb(bg, 0xff101010);
	for (int i = 0; i < 6; i++)
		s[i] = (struct scene){ .l[0] = { .b = bg },
				       .l[1] = { .b = small, .dx = 40, .dy = 60, .zpos = 1 } };
	s[2].l[1] = s[3].l[1] = (struct layer){ .b = k4, .dy = 240, .dw = 1080, .dh = 1920,
						 .rot = DRM_MODE_ROTATE_90, .zpos = 1 };
	s[4].l[1] = s[5].l[1] = (struct layer){ .b = k4, .dy = 240, .dw = 1080, .dh = 960,
						 .rot = DRM_MODE_ROTATE_90, .zpos = 1 };
	if (show_scene(&s[2], true) || show_scene(&s[4], true)) {
		skip("4K wird abgelehnt: dazu gs101_drm.bts=2 (bei bts 0/1 ist das richtig so)");
		goto out;
	}
	run_loop(s, 6, 6 * (n ? n : 500), "kleines Video, 4K, 4K flach im Wechsel");
out:
	buf_free(small);
	buf_free(k4);
	buf_free(bg);
}

enum { LUT_EQUAL, LUT_TINT, LUT_NOISE };

/*
 * LUT_TINT: Blau in der Mitte halb so groß. LUT_NOISE: Rot und Blau bis 12 von
 * 65535 neben Grün, wie nach KWins Farbmatrix (dort 1): der Treiber nimmt Grün.
 */
static uint32_t lut_blob(double (*f)(double), int kind, unsigned int size)
{
	struct lut32 *l = calloc(size, sizeof(*l));
	struct drm_mode_create_blob b = { .data = (uintptr_t)l, .length = size * sizeof(*l) };

	for (unsigned int i = 0; i < size; i++) {
		uint32_t v = llround(fmin(fmax(f(i / (size - 1.0)), 0), 1) * 4294967295.0);

		l[i] = (struct lut32){ v, v, kind == LUT_TINT && i == size / 2 ? v / 2 : v, 0 };
		if (kind == LUT_NOISE && i && i < size - 1) {
			int64_t n = (int64_t)(i * 7 % 25) * 65537 - 12 * 65537;

			l[i].r = MIN2(MAX2((int64_t)v + n, 0), 4294967295LL);
			l[i].b = MIN2(MAX2((int64_t)v - n, 0), 4294967295LL);
		}
	}
	if (xioctl(D.fd, DRM_IOCTL_MODE_CREATEPROPBLOB, &b))
		b.blob_id = 0;
	free(l);
	return b.blob_id;
}

static double curve_line(double x) { return x; }
/* wie KWin: BT.1886 (Exponent 2,4) in die Überblendkurve 2,2 */
static double curve_1886(double x) { return pow(x, 2.4 / 2.2); }
/* steil im Dunkeln, prüft die Genauigkeit der 129 Stützstellen */
static double curve_steep(double x) { return pow(x, 1 / 1.6); }

static double curve_falling(double x) { return 1 - x; }

/* überall derselbe Wert: ein einfarbiges Bild verrät, welche Tabelle galt */
static double const_level;
static double curve_const(double x) { return x * 0 + const_level / 65535; }

/* @lift_f um @lift Stufen von 10 Bit angehoben */
static double (*lift_f)(double);
static unsigned int lift;
static double curve_lifted(double x) { return lift_f(x) + lift / 1023.0; }

/* lineare Zwischenwerte wie die Hardware, sonst misst man den Fehler der Tabelle mit */
static double lut_at(double (*f)(double), double x, unsigned int size)
{
	double p = x * (size - 1);
	unsigned int i = MIN2((unsigned int)p, size - 2);

	return f(i / (size - 1.0)) * (1 - (p - i)) + f((i + 1) / (size - 1.0)) * (p - i);
}

/*
 * Was die Matrix für Y (begrenzt, Chroma neutral) an die Tabelle gibt, 0 bis 1.
 * Der gs101 rechnet mit 10 Bit: 8 Bit durch Wiederholen der oberen Bits
 * erweitert, Faktor 0x254/0x200 (exynos_dpp_coef.h), Weiß endet bei 1020 statt
 * 1023 (Y vermutlich auf 940 begrenzt). Letzte Stützstelle bei 1024. Aus den
 * Messungen mit r935 und r936 abgeleitet, größte Abweichung dort 2.
 */
static double lut_in(int y)
{
	int y10 = MIN2(y << 2 | y >> 6, 235 << 2);

	if (!C.gs101)
		return (y - 16) / 219.0;
	return lround((y10 - 64) * 0x254 / 512.0) / 1024.0;
}

static unsigned int lut_size(void)
{
	struct drm_mode_property_enum e[8];
	struct drm_mode_get_property g = {
		.prop_id = D.pl[0].p[P_PIPELINE].id, .enum_blob_ptr = (uintptr_t)e,
		.count_enum_blobs = 8,
	};

	if (!g.prop_id || xioctl(D.fd, DRM_IOCTL_MODE_GETPROPERTY, &g))
		return 0;
	for (unsigned int k = 0; k < MIN2(g.count_enum_blobs, 8u); k++)
		for (uint32_t op = e[k].value; op;
		     op = get_prop(op, DRM_MODE_OBJECT_COLOROP, "NEXT").val) {
			struct prop s = get_prop(op, DRM_MODE_OBJECT_COLOROP, "SIZE");
			struct prop t = get_prop(op, DRM_MODE_OBJECT_COLOROP, "TYPE");

			if (s.id && (int64_t)t.val == enum_value(t.id, "1D LUT"))
				return s.val;
		}
	return 0;
}

/* Szene zweimal zeigen: Das erste Bild muss schon so aussehen wie das zweite */
static bool settled(const struct scene *s, struct crc *c, const char *what)
{
	struct crc first;

	if (!crc_of(s, &first, what) || !crc_of(s, c, what))
		return false;
	if (!same(&first, c)) {
		check(false, "%s: das erste Bild ist anders als die folgenden", what);
		say("         erstes%s", crc_text(&first));
		say(", danach%s\n", crc_text(c));
	}
	return true;
}

#define LIFTS 5
#define N_LIFTS (C.gs101 ? LIFTS : 1u)	/* vkms rundet auf 8 Bit, kein Raster */

/*
 * Hinter der Kurve rechnet der DPP des gs101 mit 10 Bit und rastert auf die 8
 * des Panels: nur jeder vierte Wert ergibt ein einfarbiges Bild. Die CRC liegt
 * hinter der DSC-Kompression, ihre drei Werte sind keine Farbkanäle. Darum
 * dieselbe Kurve um 0 bis 4 Stufen angehoben zeigen: Wird das Bild mit @d
 * Stufen einfarbig @m, ist der Wert 4 m - d. -1 = nie einfarbig.
 */
static int value10(const struct crc *c, int want)
{
	for (int d = 0; d < (int)N_LIFTS && !stop_now; d++) {
		int32_t m = measure(&c[d], MIN2((want + d + 2) / 4, 255) * 0x10101u, 12, true);

		if (m < 0)
			continue;
		m &= 255;
		if (!C.gs101)
			return (int)lround(m * 1023 / 255.0);
		if (m == 255 && !d)	/* 1020 bis 1023 sehen gleich aus */
			return MIN2(MAX2(want, 1020), 1023);
		return 4 * m - d;
	}
	return -1;
}

/* Ist @c das Raster aus Grau @m und @m + 1, je 2×2 Pixel @frac davon heller? */
static void name_dither(const struct crc *c, int m, unsigned int frac)
{
	struct buf *b = full_rgb();
	struct scene s;
	struct crc r;

	if (!b)
		return;
	s = rgb_only(b);
	for (unsigned int set = 1; set < 15 && !stop_now; set++) {
		if ((unsigned int)__builtin_popcount(set) != frac)
			continue;
		buf_sync(b, true);
		for (uint32_t y = 0; y < b->h; y++)
			for (uint32_t x = 0; x < b->w; x++)
				((uint32_t *)(b->map + (size_t)y * b->pitch))[x] = 0xff000000 |
					(m + (set >> ((y & 1) * 2 + (x & 1)) & 1)) * 0x10101u;
		buf_sync(b, false);
		if (!crc_of(&s, &r, "Raster"))
			break;
		if (!same(&r, c))
			continue;
		say("  Wert %u: Raster 2×2 aus %d und %d, heller:%s%s%s%s\n", 4 * m + frac, m, m + 1,
		    set & 1 ? " (0,0)" : "", set & 2 ? " (1,0)" : "",
		    set & 4 ? " (0,1)" : "", set & 8 ? " (1,1)" : "");
		goto out;
	}
	say("  Wert %u: nicht einfarbig, aber auch kein gleiches 2×2-Raster aller Farben\n",
	    4 * m + frac);
out:
	buf_free(b);
}

/* Schritt 8: Farbkette Fixed Matrix → 1D LUT */
static void test_lut(void)
{
	static const struct { const char *name; double (*f)(double); } curves[] = {
		{ "Gerade", curve_line }, { "BT.1886 → 2,2 (KWin)", curve_1886 },
		{ "steil im Dunkeln", curve_steep },
	};
	static const uint8_t ys[] = { 16, 17, 18, 20, 22, 25, 28, 32, 36, 41, 48, 56, 66, 80,
				      96, 112, 128, 146, 164, 182, 200, 212, 224, 230, 234, 235 };
	struct buf *v = buf_new(DRM_FORMAT_NV12, D.w, D.h), *bg = full_rgb();
	const char *m709 = matrix_name[1][0];
	unsigned int size, dithers = 0;
	struct crc legacy, c, t[ARRAY(ys)][LIFTS];
	struct scene s;
	uint32_t blob;

	if (!v || !bg)
		goto out;
	if (!D.have_pipeline) {
		check(false, "COLOR_PIPELINE wird nicht angeboten (vg_lut=1 beim Laden?)");
		goto out;
	}
	busy_yuv(v, 0);
	s = (struct scene){ .l[0] = { .b = v, .enc = enc_name[1], .range = range_name[0] } };
	if (!crc_of(&s, &legacy, "BT.709 über COLOR_ENCODING"))
		goto out;
	set_pipeline_cap(true);
	size = lut_size();
	if (!size) {
		skip("diese Karte hat keine Kette aus Fixed Matrix und 1D LUT");
		goto legacy;
	}
	say("  Tabelle mit %u Stützstellen\n", size);
	s = (struct scene){ .l[0] = { .b = v, .pipe = PIPE_MATRIX, .matrix = m709 } };
	if (crc_of(&s, &c, "BT.709 über die Farbkette"))
		check(same(&c, &legacy), "Matrix der Farbkette = COLOR_ENCODING");

	for (unsigned int k = 0; k < ARRAY(curves) && !stop_now; k++) {
		int max = 0, bad = 0, prev = -1, falling = 0;

		lift_f = curves[k].f;
		for (lift = 0; lift < N_LIFTS && !stop_now; lift++) {
			blob = lut_blob(curve_lifted, LUT_EQUAL, size);
			if (!blob) {
				check(false, "Tabelle anlegen");
				goto legacy;
			}
			s = (struct scene){ .l[0] = { .b = v, .pipe = PIPE_LUT, .matrix = m709,
						      .lut_blob = blob } };
			for (unsigned int i = 0; i < ARRAY(ys) && !stop_now; i++) {
				fill_yuv(v, ys[i], 128, 128);
				/* ob das erste Bild einer Tabelle stimmt, prüft "kurve" */
				if ((!i && !crc_of(&s, &c, "Kurve")) ||
				    !crc_of(&s, &t[i][lift], "Kurve"))
					goto legacy;
			}
		}
		printf("  %s, Y→gemessen/Soll in 10 Bit:", curves[k].name);
		for (unsigned int i = 0; i < ARRAY(ys) && !stop_now; i++) {
			int soll = lround(1023 * lut_at(curves[k].f, lut_in(ys[i]), size));
			int m = value10(t[i], soll);

			if (m < 0) {
				printf(" %u→?/%d", ys[i], soll);
				bad++;
				continue;
			}
			max = MAX2(max, abs(m - soll));
			falling += m < prev;
			prev = m;
			printf(" %u→%d/%d", ys[i], m, soll);
		}
		putchar('\n');
		check(!bad && !falling && max <= 4,
		      "%s: größte Abweichung %d von 1023 (4 = eine Stufe), nicht erkannt %d",
		      curves[k].name, max, bad);
		for (unsigned int i = 0; i < ARRAY(ys) && C.gs101 && !stop_now && dithers != 0xe; i++) {
			int soll = lround(1023 * lut_at(curves[k].f, lut_in(ys[i]), size));
			int m = value10(t[i], soll);

			if (m < 0 || m >= 1020 || dithers & 1 << (m & 3) || !(m & 3))
				continue;
			dithers |= 1 << (m & 3);
			name_dither(&t[i][0], m >> 2, m & 3);
		}
	}
	/* Kurve wieder aus: darf nicht nachwirken */
	busy_yuv(v, 0);
	s = (struct scene){ .l[0] = { .b = v, .pipe = PIPE_MATRIX, .matrix = m709 } };
	if (crc_of(&s, &c, "Kurve aus"))
		check(same(&c, &legacy), "Kurve wieder aus: Bild wie vorher");

	blob = lut_blob(curve_1886, LUT_EQUAL, size);
	s = (struct scene){ .l[0] = { .b = v, .pipe = PIPE_LUT, .matrix = m709, .lut_blob = blob } };
	if (C.gs101 && crc_of(&s, &legacy, "Kurve")) {
		s.l[0].lut_blob = lut_blob(curve_1886, LUT_NOISE, size);
		if (crc_of(&s, &c, "Kurve mit Rundungsrauschen in Rot und Blau"))
			check(same(&c, &legacy), "Rundungsrauschen in Rot und Blau: Bild wie ohne");
	}

	if (!strcmp(D.driver, "gs101-drm")) {
		blob = lut_blob(curve_1886, LUT_TINT, size);
		s = (struct scene){ .l[0] = { .b = v, .pipe = PIPE_LUT, .matrix = m709,
					      .lut_blob = blob } };
		expect_reject(&s, "Kurve mit ungleichem Blau (Nachtlicht)");
		s.l[0].lut_blob = lut_blob(curve_falling, LUT_EQUAL, size);
		expect_reject(&s, "fallende Kurve");
		s = (struct scene){ .l[0] = { .b = v } };
		expect_reject(&s, "NV12 ohne Matrix");
		s = (struct scene){ .l[0] = { .b = bg, .pipe = PIPE_MATRIX, .matrix = m709 } };
		expect_reject(&s, "Farbkette auf RGB");
	}
legacy:
	/* Kette abschalten, bevor die alten Eigenschaften wieder gelten */
	s = rgb_only(bg);
	show_scene(&s, false);
	crc_drain();
	set_pipeline_cap(false);
out:
	buf_free(v);
	buf_free(bg);
}

/*
 * Schritt 8: Ab welchem Bild gilt eine neue Kurve? Alle Übergänge, die der
 * Treiber verschieden behandelt, je vier Bilder lang, erst mit einem
 * einfarbigen Bild und zwei Tabellen aus lauter gleichen Werten (nennt die
 * Tabelle, die wirklich galt), dann mit echten Kurven und einem bunten Bild.
 */
static void test_kurve(unsigned long n)
{
	enum { NONE, K_A, K_B, M, UI, KNOWN, REST = 8, OFF, END };
	static const char *const label[KNOWN + 1] = {
		"", "Kurve A", "Kurve B", "ohne Kurve", "nur Oberfläche", "unbekannt" };
	static const struct { const char *name; uint8_t prep[4], to; } way[] = {
		{ "L1 ohne Kurve → A, Tabelle neu", { K_B, M }, K_A },
		{ "L1 ohne Kurve → A, Tabelle liegt schon", { K_A, M }, K_A },
		{ "B → A im Betrieb", { K_B }, K_A },
		{ "A → ohne Kurve", { K_A }, M },
		{ "L1 aus → A, Tabelle neu", { K_B, UI }, K_A },
		{ "L1 aus → A, Tabelle liegt schon", { K_A, UI }, K_A },
		{ "A, Hibernation → A", { K_A, REST }, K_A },
		{ "B, Hibernation → A", { K_B, REST }, K_A },
		{ "A, Display aus → an", { K_A, OFF }, K_A },
	};
	struct buf *v = buf_new(DRM_FORMAT_NV12, D.w, D.h), *bg = full_rgb();
	const char *m709 = matrix_name[1][0];
	struct crc known[KNOWN], odd[16], c;
	struct scene s[KNOWN];
	unsigned int size, n_odd;

	n = n ? n : 5;
	if (!v || !bg)
		goto out;
	if (!D.have_pipeline) {
		check(false, "COLOR_PIPELINE wird nicht angeboten (vg_lut=1 beim Laden?)");
		goto out;
	}
	fill_rgb(bg, 0xff203040);
	s[UI] = rgb_only(bg);
	show_scene(&s[UI], false);
	set_pipeline_cap(true);
	size = lut_size();
	if (!size) {
		skip("diese Karte hat keine Kette aus Fixed Matrix und 1D LUT");
		goto off;
	}
	for (int real = 0; real < 2 && !stop_now; real++) {
		say("  %s\n", real ? "Echte Kurven, buntes Bild (A = BT.1886 → 2,2, B = steil):" :
		    "Einfarbiges Bild, Tabellen aus lauter gleichen Werten:");
		if (real)
			busy_yuv(v, 0);
		else
			fill_yuv(v, 162, 128, 128);
		s[M] = (struct scene){ .l[0] = { .b = v, .pipe = PIPE_MATRIX, .matrix = m709 } };
		s[K_A] = s[K_B] = s[M];
		s[K_A].l[0].pipe = s[K_B].l[0].pipe = PIPE_LUT;
		const_level = 8192;	/* 128 von 1023, also Grau 32 */
		s[K_A].l[0].lut_blob = lut_blob(real ? curve_1886 : curve_const, LUT_EQUAL, size);
		const_level = 24576;	/* 384 von 1023, also Grau 96 */
		s[K_B].l[0].lut_blob = lut_blob(real ? curve_steep : curve_const, LUT_EQUAL, size);
		n_odd = 0;
		for (int k = K_A; k < KNOWN; k++) {
			for (int i = 0; i < 4; i++)
				if (!crc_of(&s[k], &known[k], label[k]))
					goto off;
			say("    %-15s%s\n", label[k], crc_text(&known[k]));
		}
		for (unsigned int w = 0; w < ARRAY(way) && !stop_now; w++) {
			unsigned int seen[4][KNOWN + 1] = { 0 };
			bool good = true;

			for (unsigned long r = 0; r < n && !stop_now; r++) {
				bool again = false;

				for (int p = 0; p < 4 && way[w].prep[p]; p++) {
					unsigned int k = way[w].prep[p];

					if (k == REST) {
						sleep_ms(150);
						continue;
					}
					if (k == OFF) {
						again = true;
						continue;
					}
					for (int i = 0; i < 3; i++)
						if (!crc_of(&s[k], &c, way[w].name))
							goto off;
				}
				for (int i = 0; i < 4; i++) {
					unsigned int k, o;
					int ret = 0;

					if (!i && again) {
						ret = display_active(false);
						if (!ret)
							ret = display_active(true);
						if (ret || !crc_wait(&c)) {
							check(false, "%s: %s", way[w].name,
							      ret ? strerror(-ret) : "keine CRC");
							goto off;
						}
					} else if (!crc_of(&s[way[w].to], &c, way[w].name)) {
						goto off;
					}
					for (k = K_A; k < KNOWN && !same(&c, &known[k]); k++)
						;
					seen[i][k]++;
					good &= k == way[w].to;
					if (k < KNOWN)
						continue;
					for (o = 0; o < n_odd && !same(&c, &odd[o]); o++)
						;
					if (o == n_odd && n_odd < ARRAY(odd))
						odd[n_odd++] = c;
				}
			}
			check(good, "%s", way[w].name);
			for (int i = 0; i < 4 && !good; i++) {
				printf("         Bild %d:", i + 1);
				for (int k = K_A; k <= KNOWN; k++)
					if (seen[i][k])
						printf(" %u× %s", seen[i][k], label[k]);
				putchar('\n');
			}
		}
		for (unsigned int o = 0; o < n_odd && !stop_now; o++) {
			int32_t g = real ? -1 : measure(&odd[o], 0x808080, 255, true);

			say("    unbekannt%s", crc_text(&odd[o]));
			if (g >= 0)
				say(" = einfarbig %d\n", (int)(g & 255));
			else
				say("%s\n", real ? "" : ", nicht einfarbig");
		}
	}
off:
	s[UI] = rgb_only(bg);
	show_scene(&s[UI], false);
	crc_drain();
	set_pipeline_cap(false);
out:
	buf_free(v);
	buf_free(bg);
}

/* Eine Szene, die alles nutzt: skaliert, mit Kurve, Oberfläche halb darüber */
static bool full_scene(struct scene *s, struct buf **v, struct buf **ui)
{
	bool gs = !strcmp(D.driver, "gs101-drm");
	unsigned int size;

	*v = buf_new(DRM_FORMAT_NV12, 1920, 1080);
	*ui = buf_new(DRM_FORMAT_ARGB8888, D.w, D.h);
	if (!*v || !*ui)
		return false;
	busy_yuv(*v, 0);
	fill_rgb(*ui, 0xff182838);
	rect_rgb(*ui, 0, 100, D.w, D.w * 9 / 16 / 2 * 2, 0);
	rect_rgb(*ui, D.w / 4, 200, D.w / 2, 100, 0x80404040);
	*s = (struct scene){ .l[0] = { .b = *ui, .zpos = 1 },
		.l[1] = { .b = *v, .dy = 100, .dw = D.w, .dh = D.w * 9 / 16 / 2 * 2 } };
	if (!gs) {
		s->l[1].dw = s->l[1].sw = D.w;
		s->l[1].sh = s->l[1].dh;
		return true;
	}
	if (D.have_pipeline && !no_pipeline) {
		struct scene off = rgb_only(*ui);

		show_scene(&off, false);
		set_pipeline_cap(true);
		size = lut_size();
		s->l[1].pipe = size ? PIPE_LUT : PIPE_MATRIX;
		s->l[1].matrix = matrix_name[1][0];
		s->l[1].lut_blob = size ? lut_blob(curve_1886, LUT_EQUAL, size) : 0;
	}
	return true;
}

/* Schritt 7: Hibernation und Display aus/an; danach muss alles wieder stimmen */
static void test_ruhe(unsigned long n)
{
	struct buf *v = NULL, *ui = NULL;
	unsigned long i, wrong_h = 0, wrong_d = 0;
	struct crc want, c;
	struct scene s;
	int ret = 0;

	n = n ? n : 100;
	if (!full_scene(&s, &v, &ui) || !settled(&s, &want, "Szene"))
		goto out;
	for (i = 0; i < n && !stop_now; i++) {
		sleep_ms(150);		/* Hibernation nach 50 ms */
		if (!crc_of(&s, &c, "nach Hibernation"))
			break;
		wrong_h += !same(&c, &want);
	}
	check(i == n && !wrong_h, "Hibernation %lu×: %lu falsche Bilder", i, wrong_h);
	for (i = 0; i < n && !stop_now; i++) {
		ret = display_active(false);
		sleep_ms(i % 4 * 60);
		if (!ret)
			ret = display_active(true);
		if (ret || !crc_wait(&c))
			break;
		wrong_d += !same(&c, &want);
		crc_drain();
	}
	check(i == n && !ret && !wrong_d, "Display aus/an %lu×: %lu falsche Bilder%s%s", i, wrong_d,
	      ret ? ", " : "", ret ? strerror(-ret) : "");
out:
	if (D.pipeline_cap && ui) {
		s = rgb_only(ui);
		show_scene(&s, false);
		set_pipeline_cap(false);
	}
	crc_drain();
	buf_free(v);
	buf_free(ui);
}

/*
 * Schritt 7/8: Szene stehen lassen und jede Sekunde nachprüfen. Währenddessen
 * von einer zweiten Sitzung aus schlafen legen, USB trennen, Werte lesen.
 */
static void test_halten(unsigned long secs)
{
	struct buf *v = NULL, *ui = NULL;
	unsigned long n = 0, wrong = 0;
	double end, last, t;
	struct crc want, c;
	struct scene s;

	secs = secs ? secs : 60;
	if (!full_scene(&s, &v, &ui) || !settled(&s, &want, "Szene"))
		goto out;
	say("  Szene steht, %lu s lang jede Sekunde ein Bild (Strg-C beendet)\n", secs);
	end = now_ms() + secs * 1000.0;
	while (now_ms() < end && !stop_now) {
		struct timespec a, b;

		clock_gettime(CLOCK_BOOTTIME, &a);
		last = now_ms();
		sleep_ms(1000);
		clock_gettime(CLOCK_BOOTTIME, &b);
		t = (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6 - (now_ms() - last);
		if (t > 500)
			say("  geschlafen %.1f s\n", t / 1000);
		if (stop_now || !crc_of(&s, &c, "Szene"))
			break;
		n++;
		if (!same(&c, &want)) {
			wrong++;
			say("  Bild %lu anders: %08x %08x %08x statt %08x %08x %08x\n", n,
			    c.v[0], c.v[1], c.v[2], want.v[0], want.v[1], want.v[2]);
		}
	}
	check(n && !wrong, "%lu Bilder, %lu falsche", n, wrong);
out:
	if (D.pipeline_cap && ui) {
		s = rgb_only(ui);
		show_scene(&s, false);
		set_pipeline_cap(false);
	}
	crc_drain();
	buf_free(v);
	buf_free(ui);
}

/* ---------------------------------------------------------------- Ablauf */

static const struct test {
	const char *name;
	void (*f)(void);
	void (*fn)(unsigned long);
	bool needs_crc, needs_yuv;
	const char *help;
} tests[] = {
	{ "info", test_info, NULL, false, false, "Ebenen, Formate, Eigenschaften (sendet kein Bild)" },
	{ "crc", test_crc, NULL, false, false, "Schritt 3: CRC stabil und empfindlich? Alle Modi, bester gewinnt" },
	{ "fenster", test_fenster, NULL, true, false, "Schritt 3: Farbfenster unter/über der Oberfläche, Überblendung" },
	{ "muster", test_muster, NULL, true, true, "Schritt 4: eingebautes DMA-Muster, liest keinen Speicher" },
	{ "nv12", test_nv12, NULL, true, true, "Schritt 4: NV12/NV21 1:1, Lage, Reihenfolge, Beschneidung, Alpha" },
	{ "flips", NULL, test_flips, true, true, "Schritt 4/5: N Bilder 1080p skaliert (Vorgabe 10000)" },
	{ "anaus", NULL, test_anaus, true, true, "Schritt 4: Video-Ebene N× an und aus (Vorgabe 1000)" },
	{ "farben", test_farben, NULL, true, true, "Schritt 5: Farbmatrix 601/709/2020, begrenzt/voll" },
	{ "skalieren", test_skalieren, NULL, true, true, "Schritt 5: Skalierer 4:1 bis 1:8" },
	{ "rand", test_rand, NULL, true, true, "Schritt 5: über den Rand (KWin: 1081 breit), krumme Ausschnitte" },
	{ "drehen", test_drehen, NULL, true, true, "Schritt 5: acht Lagen, nennt die wirklich gezeigte" },
	{ "takte", NULL, test_takte, true, true, "Schritt 6: Taktbedarf springt, N Runden zu 6 Bildern (Vorgabe 500), braucht bts=2" },
	{ "ruhe", NULL, test_ruhe, true, true, "Schritt 7: N× Hibernation, N× Display aus/an (Vorgabe 100)" },
	{ "halten", NULL, test_halten, true, true, "Schritt 7/8: Szene N s halten, jede Sekunde prüfen (Vorgabe 60)" },
	{ "lut", test_lut, NULL, true, true, "Schritt 8: Farbkette Fixed Matrix → 1D LUT, Werte in 10 Bit" },
	{ "kurve", NULL, test_kurve, true, true, "Schritt 8: Ab welchem Bild gilt eine neue Kurve? N Runden (Vorgabe 5)" },
};

static void usage(void)
{
	printf("ebene-test [Optionen] TEST[=N] ...\n"
	       "  --karte /dev/dri/cardN   sonst die Karte gs101-drm\n"
	       "  --hz 60|90               Bildrate (Vorgabe: bevorzugter Modus)\n"
	       "  --crc 1|2                CRC-Modus (Vorgabe: der empfindlichste)\n"
	       "  --heap NAME              NV12 aus /dev/dma_heap/NAME importieren (z. B. system)\n"
	       "  --ohne-farbkette         ruhe und halten ohne COLOR_PIPELINE (HDR-Block unberührt)\n"
	       "Tests:\n");
	for (unsigned int i = 0; i < ARRAY(tests); i++)
		printf("  %-10s %s\n", tests[i].name, tests[i].help);
	printf("Ende 0 = alles ok, 1 = Fehler, 2 = nicht gelaufen\n");
}

int main(int argc, char **argv)
{
	struct sigaction sa = { .sa_handler = on_signal };
	const char *card = NULL;
	unsigned int hz = 0;
	int i;

	for (i = 1; i < argc && !strncmp(argv[i], "--", 2); i++) {
		if (!strcmp(argv[i], "--karte") && i + 1 < argc) {
			card = argv[++i];
		} else if (!strcmp(argv[i], "--hz") && i + 1 < argc) {
			hz = atoi(argv[++i]);
		} else if (!strcmp(argv[i], "--heap") && i + 1 < argc) {
			heap_name = argv[++i];
		} else if (!strcmp(argv[i], "--crc") && i + 1 < argc) {
			C.forced = atoi(argv[++i]);
			if (C.forced < 1 || C.forced > 2) {
				usage();
				return 2;
			}
		} else if (!strcmp(argv[i], "--ohne-farbkette")) {
			no_pipeline = true;
		} else {
			usage();
			return 2;
		}
	}
	if (i >= argc) {
		usage();
		return 2;
	}
	sigaction(SIGINT, &sa, NULL);
	sigaction(SIGTERM, &sa, NULL);
	sigaction(SIGHUP, &sa, NULL);
	setvbuf(stdout, NULL, _IOLBF, 0);
	if (!drm_open(card, hz))
		return 2;
	C.gs101 = !strcmp(D.driver, "gs101-drm");

	/* sauberer Anfang: alte Farbkette und Ebenen weg */
	display_off();
	if (D.pipeline_cap && !set_pipeline_cap(false)) {
		say("Farbkette lässt sich nicht abmelden\n");
		return 2;
	}
	for (; i < argc && !stop_now; i++) {
		char name[32];
		unsigned long n = 0;
		char *eq;
		unsigned int k;

		snprintf(name, sizeof(name), "%s", argv[i]);
		eq = strchr(name, '=');
		if (eq) {
			*eq = 0;
			n = strtoul(eq + 1, NULL, 10);
		}
		for (k = 0; k < ARRAY(tests) && strcmp(tests[k].name, name); k++)
			;
		if (k == ARRAY(tests)) {
			usage();
			display_off();
			return 2;
		}
		say("== %s: %s\n", name, tests[k].help);
		if (tests[k].needs_yuv && !have_nv12()) {
			check(false, "keine Ebenen mit NV12 (gs101_drm.video_ebene=1 beim Laden?)");
			continue;
		}
		if (tests[k].needs_crc && !crc_choose(false))
			break;
		counters_start();
		if (tests[k].f)
			tests[k].f();
		else
			tests[k].fn(n);
		counters_end();
	}
	if (C.gs101) {
		dbg_write("fenster-test", "off");
		dbg_write("crc", "0");
	}
	display_off();
	say("Ergebnis: %d ok, %d Fehler, %d ausgelassen%s\n", n_ok, n_bad, n_skip,
	    stop_now ? " (abgebrochen)" : "");
	return n_bad || stop_now ? 1 : 0;
}
