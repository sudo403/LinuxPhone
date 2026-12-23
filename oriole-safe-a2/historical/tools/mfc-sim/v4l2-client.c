// SPDX-License-Identifier: GPL-2.0-only
/*
 * Eigener V4L2-Client für Abläufe, die ffmpeg und GStreamer nicht benutzen:
 *   reuse DEC A B      – ein Strom, dann beide Warteschlangen neu, dann der andere (auch mitten drin)
 *   bframes ENC        – B-Bilder mit zu wenigen OUTPUT-Puffern
 *   rennen DEC A ENC   – ioctls aus mehreren Threads gleichzeitig (ENC „-“: nur der Decoder)
 *   capoff DEC A       – STREAMOFF(CAPTURE), während der Kopf wartet
 *   schleife DEC A     – bis zum Ende, STOP, Neustart ohne neuen Kopf, wie Firefox bei „loop“
 *   voll ENC           – Bilder, die nicht in den CAPTURE-Puffer passen
 * A und B sind H.264-Ströme (Annex B). Rückgabe 0 = bestanden.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

#define OUT V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE
#define CAP V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE
#define N(a) (sizeof(a) / sizeof((a)[0]))

struct q { uint32_t type; unsigned int n; struct { void *p; uint32_t len; } b[32]; };
struct strom { uint8_t *d; size_t len; size_t au[4096]; int n; };

static int x(int fd, unsigned long c, void *a)
{
	int r;

	do r = ioctl(fd, c, a); while (r < 0 && errno == EINTR);
	return r;
}

/* Zugriffseinheiten: neues Bild bei NAL 1/5 mit first_mb = 0, davor die Köpfe */
static struct strom *lies(const char *name)
{
	struct strom *s = calloc(1, sizeof(*s));
	FILE *f = fopen(name, "rb");
	size_t i, start = 0;
	bool bild = false;

	if (!f) { perror(name); exit(2); }
	fseek(f, 0, SEEK_END); s->len = ftell(f); rewind(f);
	s->d = malloc(s->len + 8);
	if (fread(s->d, 1, s->len, f) != s->len) exit(2);
	fclose(f);
	for (i = 0; i + 5 < s->len; i++) {
		if (s->d[i] || s->d[i + 1] || s->d[i + 2] != 1) continue;
		int t = s->d[i + 3] & 31;
		bool erst = (t == 1 || t == 5) && (s->d[i + 4] & 0x80);
		if (bild && (erst || (t >= 6 && t <= 9))) {
			s->au[s->n++] = start; start = i && !s->d[i - 1] ? i - 1 : i; bild = false;
		}
		if (t == 1 || t == 5) bild = true;
		i += 3;
	}
	s->au[s->n++] = start; s->au[s->n] = s->len;
	return s;
}

static int fmt(int fd, uint32_t type, uint32_t four, int w, int h, struct v4l2_format *f)
{
	memset(f, 0, sizeof(*f));
	f->type = type;
	f->fmt.pix_mp.pixelformat = four; f->fmt.pix_mp.width = w; f->fmt.pix_mp.height = h;
	f->fmt.pix_mp.num_planes = 1;
	return x(fd, VIDIOC_S_FMT, f);
}

static int puffer(int fd, struct q *q, uint32_t type, unsigned int n)
{
	struct v4l2_requestbuffers r = { .count = n, .type = type, .memory = V4L2_MEMORY_MMAP };
	unsigned int i;

	for (i = 0; i < q->n; i++) munmap(q->b[i].p, q->b[i].len);
	q->n = 0; q->type = type;
	if (x(fd, VIDIOC_REQBUFS, &r)) return -1;
	for (i = 0; i < r.count && i < N(q->b); i++) {
		struct v4l2_plane pl = {};
		struct v4l2_buffer b = { .index = i, .type = type, .memory = V4L2_MEMORY_MMAP, .length = 1, .m.planes = &pl };

		if (x(fd, VIDIOC_QUERYBUF, &b)) return -1;
		q->b[i].len = pl.length;
		q->b[i].p = mmap(NULL, pl.length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, pl.m.mem_offset);
		if (q->b[i].p == MAP_FAILED) return -1;
		q->n++;
	}
	return r.count;
}

static int rein(int fd, uint32_t type, int i, uint32_t used, uint32_t len, uint64_t us)
{
	struct v4l2_plane pl = { .bytesused = used, .length = len };
	struct v4l2_buffer b = { .index = i, .type = type, .memory = V4L2_MEMORY_MMAP, .length = 1, .m.planes = &pl };

	b.timestamp.tv_sec = us / 1000000; b.timestamp.tv_usec = us % 1000000;
	return x(fd, VIDIOC_QBUF, &b);
}

static int raus(int fd, uint32_t type, uint32_t *used, uint32_t *flags)
{
	struct v4l2_plane pl = {};
	struct v4l2_buffer b = { .type = type, .memory = V4L2_MEMORY_MMAP, .length = 1, .m.planes = &pl };

	if (x(fd, VIDIOC_DQBUF, &b)) return -1;
	if (used) *used = pl.bytesused;
	if (flags) *flags = b.flags;
	return b.index;
}

static void lauf(int fd, uint32_t type, bool an)
{
	int t = type;

	if (x(fd, an ? VIDIOC_STREAMON : VIDIOC_STREAMOFF, &t)) printf("  STREAM%s %u: %s\n", an ? "ON" : "OFF", type, strerror(errno));
}

static uint32_t summe(uint32_t h, const uint8_t *p, size_t n)
{
	while (n--) h = (h ^ *p++) * 16777619u;
	return h;
}

/* Einen Strom dekodieren; stop > 0: nach so vielen Bildern mitten drin aufhören */
static int dekodiere(int fd, struct q *o, struct q *c, struct strom *s, int stop, uint32_t *h, int *w, int *hh)
{
	struct v4l2_format f;
	struct v4l2_decoder_cmd cmd = { .cmd = V4L2_DEC_CMD_STOP };
	int next = 0, bilder = 0, frei[32], nf = 0, i;
	bool ende = false, an = false;
	uint32_t hoehe = 0, stride = 0;

	*h = 2166136261u;
	if (puffer(fd, o, OUT, 0) < 0 || fmt(fd, OUT, V4L2_PIX_FMT_H264, 64, 64, &f) || puffer(fd, o, OUT, 4) < 0) { perror("  OUTPUT"); return -1; }
	for (i = 0; i < (int)o->n; i++) frei[nf++] = i;
	lauf(fd, OUT, true);
	for (;;) {
		struct pollfd p = { .fd = fd, .events = POLLIN | POLLOUT | POLLPRI };
		struct v4l2_event ev;
		uint32_t used, flags;

		while (nf && next < s->n) {
			size_t len = s->au[next + 1] - s->au[next];

			i = frei[--nf];
			if (len > o->b[i].len) { printf("  Puffer zu klein: %zu > %u\n", len, o->b[i].len); return -1; }
			memcpy(o->b[i].p, s->d + s->au[next], len);
			if (rein(fd, OUT, i, len, o->b[i].len, next * 33333ull)) { perror("  QBUF OUTPUT"); return -1; }
			next++;
		}
		if (next == s->n && !ende) { ende = true; if (x(fd, VIDIOC_DECODER_CMD, &cmd)) perror("  STOP"); }
		if (poll(&p, 1, 5000) <= 0) { printf("  HAENGER nach %d Bildern\n", bilder); return -1; }
		if (p.revents & POLLPRI) while (!x(fd, VIDIOC_DQEVENT, &ev)) {
			if (ev.type != V4L2_EVENT_SOURCE_CHANGE) continue;
			if (an) lauf(fd, CAP, false);
			puffer(fd, c, CAP, 0);
			memset(&f, 0, sizeof(f)); f.type = CAP;
			x(fd, VIDIOC_G_FMT, &f);
			stride = f.fmt.pix_mp.plane_fmt[0].bytesperline; hoehe = f.fmt.pix_mp.height;
			*w = f.fmt.pix_mp.width; *hh = hoehe;
			if (puffer(fd, c, CAP, 4) < 0) { perror("  CAPTURE"); return -1; }
			for (i = 0; i < (int)c->n; i++) rein(fd, CAP, i, 0, c->b[i].len, 0);
			lauf(fd, CAP, true); an = true;
		}
		while ((i = raus(fd, OUT, NULL, NULL)) >= 0) frei[nf++] = i;
		while (an && (i = raus(fd, CAP, &used, &flags)) >= 0) {
			if (used) {
				for (uint32_t y = 0; y < hoehe / 16 * 16; y++) *h = summe(*h, (uint8_t *)c->b[i].p + y * stride, *w);
				bilder++;
			}
			if ((flags & V4L2_BUF_FLAG_LAST) && ende) return bilder;
			if (stop && bilder >= stop) return bilder;
			rein(fd, CAP, i, 0, c->b[i].len, 0);
		}
	}
}

static int oeffne(const char *n)
{
	struct v4l2_event_subscription s = { .type = V4L2_EVENT_SOURCE_CHANGE };
	int fd = open(n, O_RDWR | O_NONBLOCK);

	if (fd < 0) { perror(n); exit(2); }
	x(fd, VIDIOC_SUBSCRIBE_EVENT, &s);
	return fd;
}

static void neu(int fd, struct q *o, struct q *c)
{
	lauf(fd, OUT, false); lauf(fd, CAP, false);
	puffer(fd, o, OUT, 0); puffer(fd, c, CAP, 0);
}

static int t_reuse(char **a)
{
	struct strom *s[2] = { lies(a[1]), lies(a[2]) };
	uint32_t soll[2], h;
	int n[2], w, hh, k, r, fd, fehler = 0;
	static struct q o, c;

	for (k = 0; k < 2; k++) {
		fd = oeffne(a[0]); memset(&o, 0, sizeof(o)); memset(&c, 0, sizeof(c));
		n[k] = dekodiere(fd, &o, &c, s[k], 0, &soll[k], &w, &hh);
		printf("  Soll %d: %d Bilder %dx%d %08x\n", k, n[k], w, hh, soll[k]);
		neu(fd, &o, &c); close(fd);
		if (n[k] <= 0) return 1;
	}
	fd = oeffne(a[0]); memset(&o, 0, sizeof(o)); memset(&c, 0, sizeof(c));
	for (k = 0; k < 12; k++) {
		int stop = k % 3 == 1 ? 7 : k % 3 == 2 ? 1 : 0;

		r = dekodiere(fd, &o, &c, s[k & 1], stop, &h, &w, &hh);
		if (r < 0 || (!stop && (r != n[k & 1] || h != soll[k & 1]))) {
			printf("  Lauf %d (stop %d): %d Bilder %dx%d %08x FALSCH\n", k, stop, r, w, hh, h); fehler++;
			if (r < 0) return 1;
		}
		neu(fd, &o, &c);
	}
	close(fd);
	return fehler;
}

static int ctrl(int fd, uint32_t id, int v)
{
	struct v4l2_control c = { .id = id, .value = v };

	return x(fd, VIDIOC_S_CTRL, &c);
}

/* Bilder enkodieren; rauschen: nicht komprimierbar. Rückgabe: Bilder mit Inhalt, -1 bei Hänger */
static int enkodiere(int fd, struct q *o, struct q *c, uint32_t codec, int w, int h, int puf, int zahl, int bpos, int b, bool rauschen, int *kaputt, int *unruhe)
{
	struct v4l2_format f;
	struct v4l2_encoder_cmd cmd = { .cmd = V4L2_ENC_CMD_STOP };
	int next = 0, bilder = 0, zurueck = 0, i, frei[32], nf = 0;
	bool ende = false;
	uint32_t seed = 1;

	*kaputt = 0;
	if (fmt(fd, CAP, codec, w, h, &f) || fmt(fd, OUT, V4L2_PIX_FMT_NV12, w, h, &f)) { perror("  S_FMT"); return -1; }
	if (bpos == 0 && ctrl(fd, V4L2_CID_MPEG_VIDEO_B_FRAMES, b)) perror("  B_FRAMES");
	i = puffer(fd, o, OUT, puf);
	if (bpos == 1 && ctrl(fd, V4L2_CID_MPEG_VIDEO_B_FRAMES, b)) perror("  B_FRAMES");
	if (i < 0 || puffer(fd, c, CAP, 4) < 0) { perror("  REQBUFS"); return -1; }
	printf("  %d OUTPUT-Puffer (%d verlangt), B=%d %s\n", i, puf, b, bpos ? "danach gesetzt" : "vorher gesetzt");
	for (i = 0; i < (int)c->n; i++) rein(fd, CAP, i, 0, c->b[i].len, 0);
	for (i = 0; i < (int)o->n; i++) frei[nf++] = i;
	lauf(fd, OUT, true); lauf(fd, CAP, true);
	for (;;) {
		struct pollfd p = { .fd = fd, .events = POLLIN | POLLOUT };
		uint32_t used, flags;

		while (nf && next < zahl) {
			uint8_t *d;
			uint32_t k, len;

			i = frei[--nf]; d = o->b[i].p; len = o->b[i].len;
			if (rauschen) for (k = 0; k + 4 <= len; k += 4) { seed = seed * 1664525u + 1013904223u; *(uint32_t *)(d + k) = seed ^ (seed >> 15); }
			else for (k = 0; k < len; k += 64) memset(d + k, (k / 64 + next * 3) & 0xff, 64);
			if (rein(fd, OUT, i, len, len, next * 33333ull)) { perror("  QBUF OUTPUT"); return -1; }
			next++;
			if (unruhe && next == zahl / 3) { ctrl(fd, V4L2_CID_MPEG_VIDEO_B_FRAMES, *unruhe); ctrl(fd, V4L2_CID_MPEG_VIDEO_GOP_SIZE, 12); }
		}
		if (next == zahl && !ende) { ende = true; x(fd, VIDIOC_ENCODER_CMD, &cmd); }
		if (poll(&p, 1, 6000) <= 0) { printf("  HAENGER: %d gesendet, %d zurueck, %d Bilder\n", next, zurueck, bilder); return -1; }
		if (p.revents & POLLERR) { printf("  Fehler am Gerät nach %d Bildern\n", bilder); return -1; }
		while ((i = raus(fd, OUT, NULL, NULL)) >= 0) { frei[nf++] = i; zurueck++; }
		while ((i = raus(fd, CAP, &used, &flags)) >= 0) {
			if (flags & V4L2_BUF_FLAG_ERROR) (*kaputt)++;
			else if (used) bilder++;
			if (flags & V4L2_BUF_FLAG_LAST) {
				while ((i = raus(fd, OUT, NULL, NULL)) >= 0) zurueck++;
				if (zurueck != zahl) { printf("  nur %d von %d OUTPUT-Puffern zurueck\n", zurueck, zahl); return -1; }
				return bilder;
			}
			rein(fd, CAP, i, 0, c->b[i].len, 0);
		}
	}
}

static int t_bframes(char **a)
{
	static struct q o, c;
	int fehler = 0, k, r, kaputt, b2;

	for (k = 0; k < 8; k++) {
		int fd = oeffne(a[0]);

		b2 = k % 3;
		memset(&o, 0, sizeof(o)); memset(&c, 0, sizeof(c));
		r = enkodiere(fd, &o, &c, k & 4 ? V4L2_PIX_FMT_HEVC : V4L2_PIX_FMT_H264, 640, 480, 1 + (k & 1), 40, (k >> 1) & 1, 2, false, &kaputt, k > 3 ? &b2 : NULL);
		if (r != 40 || kaputt) { printf("  Lauf %d: %d Bilder, %d fehlerhaft FALSCH\n", k, r, kaputt); fehler++; }
		close(fd);
	}
	return fehler;
}

static int t_voll(char **a)
{
	static struct q o, c;
	int fehler = 0, k, r, kaputt;

	for (k = 0; k < 2; k++) {
		int fd = oeffne(a[0]);

		memset(&o, 0, sizeof(o)); memset(&c, 0, sizeof(c));
		ctrl(fd, V4L2_CID_MPEG_VIDEO_BITRATE_MODE, V4L2_MPEG_VIDEO_BITRATE_MODE_CQ);
		ctrl(fd, V4L2_CID_MPEG_VIDEO_FRAME_RC_ENABLE, 0); ctrl(fd, V4L2_CID_MPEG_VIDEO_MB_RC_ENABLE, 0);
		ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_MIN_QP, 0);
		ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_I_FRAME_QP, 0); ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_P_FRAME_QP, 0); ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_B_FRAME_QP, 0);
		r = enkodiere(fd, &o, &c, V4L2_PIX_FMT_H264, 3840, 2160, 4, 8, 0, k ? 2 : 0, true, &kaputt, NULL);
		printf("  Lauf %d: %d Bilder, %d fehlerhaft\n", k, r, kaputt);
		if (r < 0 || r + kaputt != 8) fehler++;
		if (r < 0) return 1;
		neu(fd, &o, &c);
		/* danach muss es normal weitergehen */
		r = enkodiere(fd, &o, &c, V4L2_PIX_FMT_H264, 640, 480, 4, 20, 0, 0, false, &kaputt, NULL);
		if (r != 20 || kaputt) { printf("  danach: %d Bilder, %d fehlerhaft FALSCH\n", r, kaputt); fehler++; }
		close(fd);
	}
	return fehler;
}

static volatile bool schluss;
struct faden { int fd; bool enc; };

static void *stoere(void *v)
{
	struct faden *f = v;
	struct v4l2_format g;
	unsigned int r = 7;

	while (!schluss) {
		struct v4l2_decoder_cmd d = { .cmd = V4L2_DEC_CMD_STOP };
		struct v4l2_encoder_cmd e = { .cmd = V4L2_ENC_CMD_STOP };
		struct v4l2_selection s = { .type = V4L2_BUF_TYPE_VIDEO_OUTPUT, .target = V4L2_SEL_TGT_CROP, .r = { 0, 0, 64 + rand_r(&r) % 500, 64 + rand_r(&r) % 300 } };

		switch (rand_r(&r) % 6) {
		case 0: fmt(f->fd, OUT, f->enc ? V4L2_PIX_FMT_NV12 : V4L2_PIX_FMT_H264, 64 + rand_r(&r) % 1900, 64 + rand_r(&r) % 1000, &g); break;
		case 1: fmt(f->fd, CAP, f->enc ? V4L2_PIX_FMT_HEVC : V4L2_PIX_FMT_P010, 64 + rand_r(&r) % 1900, 64 + rand_r(&r) % 1000, &g); break;
		case 2: f->enc ? x(f->fd, VIDIOC_ENCODER_CMD, &e) : x(f->fd, VIDIOC_DECODER_CMD, &d); break;
		case 3: d.cmd = V4L2_DEC_CMD_START; e.cmd = V4L2_ENC_CMD_START; f->enc ? x(f->fd, VIDIOC_ENCODER_CMD, &e) : x(f->fd, VIDIOC_DECODER_CMD, &d); break;
		case 4: if (f->enc) x(f->fd, VIDIOC_S_SELECTION, &s); break;
		case 5: if (f->enc) ctrl(f->fd, V4L2_CID_MPEG_VIDEO_B_FRAMES, rand_r(&r) % 3); break;
		}
	}
	return NULL;
}

/* Nur auf Abstürze, Sperrfehler und Hänger des Treibers: die Ergebnisse sind hier beliebig */
static int t_rennen(char **a)
{
	struct strom *s = lies(a[1]);
	int k, art;
	unsigned int r = 3;

	for (art = 0; art < (a[2][0] == '-' ? 1 : 2); art++) {
		for (k = 0; k < 40; k++) {
			struct faden f = { oeffne(a[art ? 2 : 0]), art };
			static struct q o, c;
			pthread_t t[2];
			struct v4l2_format g;
			int i, j;

			memset(&o, 0, sizeof(o)); memset(&c, 0, sizeof(c));
			schluss = false;
			for (i = 0; i < 2; i++) pthread_create(&t[i], NULL, stoere, &f);
			for (j = 0; j < 4; j++) {
				if (art) fmt(f.fd, CAP, V4L2_PIX_FMT_H264, 640, 480, &g);
				fmt(f.fd, OUT, art ? V4L2_PIX_FMT_NV12 : V4L2_PIX_FMT_H264, 640, 480, &g);
				puffer(f.fd, &o, OUT, 3); puffer(f.fd, &c, CAP, 4);
				for (i = 0; i < (int)c.n; i++) rein(f.fd, CAP, i, 0, c.b[i].len, 0);
				for (i = 0; i < (int)o.n; i++) {
					uint32_t len = o.b[i].len;

					if (!art) { len = s->au[i + 1] - s->au[i]; if (len > o.b[i].len) len = o.b[i].len; memcpy(o.b[i].p, s->d + s->au[i], len); }
					rein(f.fd, OUT, i, len, o.b[i].len, i * 33333ull);
				}
				int ty = OUT; x(f.fd, VIDIOC_STREAMON, &ty); ty = CAP; x(f.fd, VIDIOC_STREAMON, &ty);
				usleep(rand_r(&r) % 20000);
				ty = rand_r(&r) & 1 ? OUT : CAP; x(f.fd, VIDIOC_STREAMOFF, &ty);
				ty = ty == OUT ? (int)CAP : (int)OUT; x(f.fd, VIDIOC_STREAMOFF, &ty);
			}
			schluss = true;
			for (i = 0; i < 2; i++) pthread_join(t[i], NULL);
			for (i = 0; i < (int)o.n; i++) munmap(o.b[i].p, o.b[i].len);
			for (i = 0; i < (int)c.n; i++) munmap(c.b[i].p, c.b[i].len);
			close(f.fd);
		}
	}
	return 0;
}

static int t_capoff(char **a)
{
	struct strom *s = lies(a[1]);
	int k, fehler = 0;

	for (k = 0; k < 200; k++) {
		int fd = oeffne(a[0]), ty;
		struct pollfd p = { .fd = fd, .events = POLLPRI };
		static struct q o, c;
		struct v4l2_format g;
		size_t len = s->au[1] - s->au[0];

		memset(&o, 0, sizeof(o)); memset(&c, 0, sizeof(c));
		fmt(fd, OUT, V4L2_PIX_FMT_H264, 640, 480, &g);
		puffer(fd, &o, OUT, 2); puffer(fd, &c, CAP, 4);
		ty = CAP; x(fd, VIDIOC_STREAMON, &ty);
		ty = OUT; x(fd, VIDIOC_STREAMON, &ty);
		memcpy(o.b[0].p, s->d, len);
		rein(fd, OUT, 0, len, o.b[0].len, 0);
		if (k % 4) usleep(k % 40);
		ty = CAP; x(fd, VIDIOC_STREAMOFF, &ty);
		if (poll(&p, 1, 2000) <= 0) fehler++;
		for (ty = 0; ty < (int)o.n; ty++) munmap(o.b[ty].p, o.b[ty].len);
		for (ty = 0; ty < (int)c.n; ty++) munmap(c.b[ty].p, c.b[ty].len);
		close(fd);
	}
	if (fehler) printf("  %d von 200 ohne Kopf\n", fehler);
	return fehler;
}

/*
 * Wie ein Video in Schleife: Ende abwarten, beide Warteschlangen aus und an,
 * mit denselben Puffern von vorn. Der Client hält immer ein paar Bilder fest.
 * SCHLEIFEN, HALTEN, PUFFER, PAUSE (µs je Paket), MITTE (Abbruch nach n Paketen).
 */
static int umgebung(const char *n, int v) { return getenv(n) ? atoi(getenv(n)) : v; }

static int t_schleife(char **a)
{
	struct strom *s = lies(a[1]);
	int runden = umgebung("SCHLEIFEN", 20), halten = umgebung("HALTEN", 3), puf = umgebung("PUFFER", 20);
	int pause = umgebung("PAUSE", 0), mitte = umgebung("MITTE", 0), fd = oeffne(a[0]), k, i, fehler = 0;
	static struct q o, c;
	struct v4l2_format f;
	int hand[64], nh = 0;
	bool an = false, drin[32] = {};

	fmt(fd, OUT, V4L2_PIX_FMT_H264, 1920, 1080, &f);
	if (puffer(fd, &o, OUT, 1) < 0) { perror("  OUTPUT"); return 1; }
	lauf(fd, OUT, true);
	for (k = 0; k < runden; k++) {
		int next = 0, bilder = 0, kaputt = 0;
		bool frei = true, stop = false, ende = false;
		int zahl = mitte && k % 2 ? mitte : s->n;

		while (!ende) {
			struct pollfd p = { .fd = fd, .events = POLLIN | POLLOUT | POLLPRI };
			struct v4l2_decoder_cmd cmd = { .cmd = V4L2_DEC_CMD_STOP };
			struct v4l2_event ev;
			uint32_t used, flags;

			if (frei && next < zahl) {
				size_t len = s->au[next + 1] - s->au[next];

				if (pause) usleep(pause);
				memcpy(o.b[0].p, s->d + s->au[next], len);
				if (rein(fd, OUT, 0, len, o.b[0].len, next * 16667ull)) { perror("  QBUF"); return 1; }
				frei = false; next++;
			} else if (frei && !stop) {
				stop = true;
				if (mitte && k % 2) break;
				x(fd, VIDIOC_DECODER_CMD, &cmd);
			}
			if (poll(&p, 1, 3000) <= 0) { printf("  Runde %d: HAENGER nach %d Bildern\n", k, bilder); return 1; }
			if (p.revents & POLLPRI) while (!x(fd, VIDIOC_DQEVENT, &ev)) {
				if (ev.type != V4L2_EVENT_SOURCE_CHANGE || an) continue;
				if (puffer(fd, &c, CAP, puf) < 0) { perror("  CAPTURE"); return 1; }
				for (i = 0; i < (int)c.n; i++) { rein(fd, CAP, i, 0, c.b[i].len, 0); drin[i] = true; }
				lauf(fd, CAP, true); an = true;
			}
			if (raus(fd, OUT, NULL, &flags) >= 0) { frei = true; if (flags & V4L2_BUF_FLAG_ERROR) kaputt++; }
			while (an && (i = raus(fd, CAP, &used, &flags)) >= 0) {
				drin[i] = false;
				if (used) { bilder++; hand[nh++] = i; }
				if (flags & V4L2_BUF_FLAG_LAST) ende = true;
				if (!used) { if (!ende) { rein(fd, CAP, i, 0, c.b[i].len, 0); drin[i] = true; } }
				while (nh > halten) {
					rein(fd, CAP, hand[0], 0, c.b[hand[0]].len, 0); drin[hand[0]] = true;
					memmove(hand, hand + 1, --nh * sizeof(*hand));
				}
			}
		}
		if (kaputt || (!(mitte && k % 2) && bilder != s->n)) {
			printf("  Runde %d: %d von %d Bildern, %d Pakete verworfen\n", k, bilder, s->n, kaputt); fehler++;
		}
		lauf(fd, OUT, false); lauf(fd, CAP, false);
		memset(drin, 0, sizeof(drin));
		for (i = 0; i < nh; i++) drin[hand[i]] = true;	/* beim Client, wie bei FFmpeg */
		for (i = 0; i < (int)c.n; i++) if (!drin[i]) { rein(fd, CAP, i, 0, c.b[i].len, 0); drin[i] = true; }
		lauf(fd, OUT, true); lauf(fd, CAP, true);
	}
	printf("  %d von %d Runden falsch\n", fehler, runden);
	return fehler;
}

int main(int argc, char **argv)
{
	static const struct { const char *n; int args; int (*f)(char **); } t[] = {
		{ "reuse", 3, t_reuse }, { "bframes", 1, t_bframes }, { "voll", 1, t_voll },
		{ "rennen", 3, t_rennen }, { "capoff", 2, t_capoff },
		{ "schleife", 2, t_schleife },
	};

	setvbuf(stdout, NULL, _IOLBF, 0);
	for (unsigned int i = 0; i < N(t); i++)
		if (argc == t[i].args + 2 && !strcmp(argv[1], t[i].n)) {
			int r = t[i].f(argv + 2);

			printf("%s: %s\n", r ? "FALSCH" : "GUT", t[i].n);
			return !!r;
		}
	fprintf(stderr, "Aufruf: reuse DEC A B | bframes ENC | voll ENC | rennen DEC A ENC | capoff DEC A | schleife DEC A\n");
	return 2;
}
