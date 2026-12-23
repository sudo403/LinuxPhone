// SPDX-License-Identifier: GPL-3.0-or-later
/*
 * Ladeanzeige des ausgeschalteten Pixel 6 im Initramfs (verschlüsselte Wurzel: das Python-Programm
 * oriole-charging-mode aus oriole-system ist vor dem Entsperren nicht erreichbar). Gleiches Bild und gleiches
 * Verhalten wie dort (Vorbild Androids healthd_mode_charger.cpp):
 *   - Akkusymbol mit Ladestand, nach 12 s Anzeige aus; Einschalttaste kurz = Anzeige an/aus
 *   - Einschalttaste 2 s halten = normal starten (Programm endet mit 0, der Hook fragt danach die PIN ab)
 *   - Kabel ab = nach 10 s ausschalten
 *   Kerne 1–3 und 5–7 sind solange aus (init.gs101.rc, "on charger").
 * Schrift: glyphen.h (vorgerendert mit cairo/Noto Sans wie im Python-Programm).
 */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/kd.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/reboot.h>
#include <sys/select.h>
#include <time.h>
#include <unistd.h>

#include "glyphen.h"

#define BATTERY		"/sys/class/power_supply/max170xx_battery/"
#define CHARGER		"/sys/class/power_supply/max77759-charger/online"
#define BACKLIGHT	"/sys/class/backlight/s6e3fc3/brightness"
#define FB		"/sys/class/graphics/fb0/"
#define DISPLAY_S	12.0
#define HOLD_S		2.0
#define CABLE_OFF_S	10.0
#define CABLE_OFF_DISPLAY_S 3.0
#define BRIGHT		250

static const int cores_aus[] = { 1, 2, 3, 5, 6, 7 };
static int B = 1080, H = 2400, STRIDE = 4320;
static float *bild;	/* RGB, 3 floats je Pixel */

static int lies(const char *p, char *buf, size_t n)
{
	int fd = open(p, O_RDONLY | O_CLOEXEC);
	ssize_t r;

	if (fd < 0)
		return -1;
	r = read(fd, buf, n - 1);
	close(fd);
	if (r < 0)
		return -1;
	buf[r] = 0;
	buf[strcspn(buf, "\n")] = 0;
	return 0;
}

static void schreib(const char *p, const char *w)
{
	int fd = open(p, O_WRONLY | O_CLOEXEC);

	if (fd < 0 || write(fd, w, strlen(w)) < 0)
		fprintf(stderr, "ladeanzeige: %s: %s\n", p, strerror(errno));
	if (fd >= 0)
		close(fd);
}

static double jetzt(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

/* ---- Zeichnen (wie cairo: Kantenglättung über den Abstand zur Form) ---- */
static void mische(int x, int y, const float c[3], float a)
{
	float *p;
	int i;

	if (a <= 0 || x < 0 || y < 0 || x >= B || y >= H)
		return;
	if (a > 1)
		a = 1;
	p = bild + 3 * ((size_t)y * B + x);
	for (i = 0; i < 3; i++)
		p[i] = p[i] * (1 - a) + c[i] * a;
}

/* vorzeichenbehafteter Abstand zu einem abgerundeten Rechteck (x, y, w, h, r) */
static float rr_abstand(float px, float py, float x, float y, float w, float h, float r)
{
	float qx = fabsf(px - (x + w / 2)) - (w / 2 - r), qy = fabsf(py - (y + h / 2)) - (h / 2 - r);
	float ax = qx > 0 ? qx : 0, ay = qy > 0 ? qy : 0, m = qx > qy ? qx : qy;

	return sqrtf(ax * ax + ay * ay) + (m < 0 ? m : 0) - r;
}

static float klemme(float v)
{
	return v < 0 ? 0 : v > 1 ? 1 : v;
}

static void box_fuellen(float x, float y, float w, float h, float r, const float c[3])
{
	int px, py;

	for (py = (int)y - 1; py <= (int)(y + h) + 1; py++)
		for (px = (int)x - 1; px <= (int)(x + w) + 1; px++)
			mische(px, py, c, klemme(0.5f - rr_abstand(px + 0.5f, py + 0.5f, x, y, w, h, r)));
}

static void box_rand(float x, float y, float w, float h, float r, float breite, const float c[3])
{
	int px, py, m = (int)breite;

	for (py = (int)y - m; py <= (int)(y + h) + m; py++)
		for (px = (int)x - m; px <= (int)(x + w) + m; px++) {
			float d = rr_abstand(px + 0.5f, py + 0.5f, x, y, w, h, r);

			mische(px, py, c, klemme(0.5f - (fabsf(d) - breite / 2)));
		}
}

/* Füllstand: Rechteck (x, oben, w, unten) innerhalb der inneren abgerundeten Form */
static void balken(float x, float y, float w, float h, float r, float oben, const float c[3])
{
	int px, py;

	for (py = (int)oben; py <= (int)(y + h) + 1; py++)
		for (px = (int)x - 1; px <= (int)(x + w) + 1; px++) {
			float a = klemme(0.5f - rr_abstand(px + 0.5f, py + 0.5f, x, y, w, h, r));

			a *= klemme(py + 1 - oben);
			mische(px, py, c, a);
		}
}

static int im_vieleck(float px, float py, const float (*p)[2], int n)
{
	int i, j, in = 0;

	for (i = 0, j = n - 1; i < n; j = i++)
		if ((p[i][1] > py) != (p[j][1] > py) &&
		    px < (p[j][0] - p[i][0]) * (py - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0])
			in = !in;
	return in;
}

static void vieleck(const float (*p)[2], int n, const float c[3])
{
	float x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
	int i, px, py, sx, sy;

	for (i = 0; i < n; i++) {
		x0 = fminf(x0, p[i][0]); x1 = fmaxf(x1, p[i][0]);
		y0 = fminf(y0, p[i][1]); y1 = fmaxf(y1, p[i][1]);
	}
	for (py = (int)y0 - 1; py <= (int)y1 + 1; py++)
		for (px = (int)x0 - 1; px <= (int)x1 + 1; px++) {
			int t = 0;

			for (sy = 0; sy < 4; sy++)
				for (sx = 0; sx < 4; sx++)
					t += im_vieleck(px + (sx + 0.5f) / 4, py + (sy + 0.5f) / 4, p, n);
			mische(px, py, c, t / 16.0f);
		}
}

static const struct glyph *glyph_fuer(unsigned cp)
{
	size_t i;

	for (i = 0; i < sizeof(glyphen) / sizeof(glyphen[0]); i++)
		if (glyphen[i].cp == cp)
			return &glyphen[i];
	return NULL;
}

static void glyph_malen(const struct glyph *g, double stift, double grundlinie, const float c[3])
{
	int x0 = (int)lround(stift) + g->ox, y0 = (int)lround(grundlinie) + g->oy, x, y;

	for (y = 0; y < g->h; y++)
		for (x = 0; x < g->w; x++)
			mische(x0 + x, y0 + y, c, g->pix[y * g->w + x] / 255.0f);
}

/* Zeile zentriert wie line() im Python-Programm: x = b/2 - Breite/2 - x_bearing */
static void text(const unsigned *cps, int n, double grundlinie, const float c[3])
{
	const struct glyph *g[8];
	double breite = 0, stift;
	int i;

	for (i = 0; i < n; i++)
		if (!(g[i] = glyph_fuer(cps[i])))
			return;
	for (i = 0; i < n - 1; i++)
		breite += g[i]->adv;
	breite += g[n - 1]->xb + g[n - 1]->bw - g[0]->xb;
	stift = B / 2.0 - breite / 2 - g[0]->xb;
	for (i = 0; i < n; i++) {
		glyph_malen(g[i], stift, grundlinie, c);
		stift += g[i]->adv;
	}
}

static void malen(int prozent, int laedt, int mit_zeile)
{
	static const float grau[3] = { 0.85f, 0.85f, 0.85f }, weiss[3] = { 1, 1, 1 },
		rot[3] = { 0.9f, 0.25f, 0.2f }, gruen[3] = { 0.3f, 0.75f, 0.4f };
	float x = B / 2.0f - 130, y = H / 2.0f - 330, w = 260, ht = 460, r = 44;
	unsigned cps[8];
	int n = 0;

	memset(bild, 0, sizeof(float) * 3 * B * H);
	box_fuellen(B / 2.0f - 50, y - 34, 100, 50, 14, grau);
	box_rand(x, y, w, ht, r, 14, grau);
	if (prozent >= 0) {
		float voll = (ht - 40) * prozent / 100.0f;

		balken(x + 20, y + 20, w - 40, ht - 40, r - 18, y + ht - 20 - voll, prozent < 15 ? rot : gruen);
	}
	if (laedt) {
		static const float d[6][2] = { { 20, -110 }, { -60, 20 }, { -5, 20 }, { -20, 110 }, { 60, -20 }, { 5, -20 } };
		float p[6][2];
		int i;

		for (i = 0; i < 6; i++) {
			p[i][0] = B / 2.0f + d[i][0];
			p[i][1] = y + ht / 2 + d[i][1];
		}
		vieleck(p, 6, weiss);
	}
	if (prozent < 0) {
		cps[n++] = 0x2013;
	} else {
		char z[12];
		int i;

		snprintf(z, sizeof(z), "%d", prozent > 100 ? 100 : prozent);
		for (i = 0; z[i]; i++)
			cps[n++] = (unsigned char)z[i];
		cps[n++] = ' ';
		cps[n++] = '%';
	}
	text(cps, n, y + ht + 190, weiss);
	if (mit_zeile) {
		double s = B / 2.0 - zeile.bw / 2 - zeile.xb;

		glyph_malen(&zeile, s, y + ht + 290, weiss);
	}
}

static void zeigen(int fbfd)
{
	unsigned char *z = calloc(1, STRIDE);
	int x, y;

	if (!z)
		return;
	lseek(fbfd, 0, SEEK_SET);
	for (y = 0; y < H; y++) {
		const float *p = bild + 3 * (size_t)y * B;

		for (x = 0; x < B; x++) {	/* XRGB8888: B, G, R, X */
			z[4 * x + 0] = (unsigned char)lroundf(p[3 * x + 2] * 255);
			z[4 * x + 1] = (unsigned char)lroundf(p[3 * x + 1] * 255);
			z[4 * x + 2] = (unsigned char)lroundf(p[3 * x + 0] * 255);
			z[4 * x + 3] = 0;
		}
		if (write(fbfd, z, STRIDE) != STRIDE)
			break;
	}
	free(z);
}

/* ---- Zustand ---- */
static void akku(int *prozent, int *laedt)
{
	char b[32];

	*prozent = lies(BATTERY "capacity", b, sizeof(b)) ? -1 : atoi(b);
	*laedt = !lies(BATTERY "status", b, sizeof(b)) && !strcmp(b, "Charging");
}

static int am_kabel(void)
{
	char b[8];

	return !lies(CHARGER, b, sizeof(b)) && b[0] == '1';
}

static void kerne(int an)
{
	char p[64];
	size_t i;

	for (i = 0; i < sizeof(cores_aus) / sizeof(cores_aus[0]); i++) {
		snprintf(p, sizeof(p), "/sys/devices/system/cpu/cpu%d/online", cores_aus[i]);
		schreib(p, an ? "1" : "0");
	}
}

static int tasten_oeffnen(void)
{
	char p[300], name[64];
	struct dirent *e;
	int t, fd;

	for (t = 0; t < 60; t++) {
		DIR *d = opendir("/sys/class/input");

		while (d && (e = readdir(d))) {
			if (strncmp(e->d_name, "event", 5))
				continue;
			snprintf(p, sizeof(p), "/sys/class/input/%s/device/name", e->d_name);
			if (lies(p, name, sizeof(name)) || strcmp(name, "gpio-keys"))
				continue;
			snprintf(p, sizeof(p), "/dev/input/%s", e->d_name);
			fd = open(p, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
			if (fd >= 0)
				ioctl(fd, EVIOCGRAB, 1);
			closedir(d);
			return fd;
		}
		if (d)
			closedir(d);
		usleep(500000);
	}
	return -1;
}

int main(int argc, char **argv)
{
	char b[64];
	int fbfd = -1, tfd, an = -1, prozent, laedt, war_an = 0, t, letzt_p = -2, letzt_l = -1;
	double bis, gedrueckt = -1, abgezogen = -1;

	/* „ladeanzeige bild DATEI.ppm PROZENT [laedt]“: Bild zum Vergleich mit dem Python-Programm */
	if (argc >= 4 && !strcmp(argv[1], "bild")) {
		FILE *f = fopen(argv[2], "wb");
		int i;

		bild = calloc((size_t)B * H * 3, sizeof(float));
		if (!f || !bild)
			return 1;
		malen(atoi(argv[3]), argc > 4, argc > 5);
		fprintf(f, "P6 %d %d 255\n", B, H);
		for (i = 0; i < B * H * 3; i++)
			fputc((int)lroundf(bild[i] * 255), f);
		fclose(f);
		return 0;
	}

	/* Live-Betrieb nur ausdrücklich („start“), nie aus Versehen auf einem anderen Rechner */
	if (argc != 2 || strcmp(argv[1], "start")) {
		fprintf(stderr, "Aufruf: ladeanzeige start | ladeanzeige bild DATEI.ppm PROZENT [laedt [zeile]]\n");
		return 1;
	}
	for (t = 0; t < 60; t++) {	/* Anzeige und Hintergrundlicht kommen mit gs101_drm und dem Panel */
		if (!access("/dev/fb0", W_OK) && !access(BACKLIGHT, W_OK))
			break;
		usleep(500000);
	}
	if (!lies(FB "virtual_size", b, sizeof(b)))
		sscanf(b, "%d,%d", &B, &H);
	if (!lies(FB "stride", b, sizeof(b)))
		STRIDE = atoi(b);
	bild = calloc((size_t)B * H * 3, sizeof(float));
	fbfd = open("/dev/fb0", O_WRONLY | O_CLOEXEC);
	if (!bild || fbfd < 0) {
		fprintf(stderr, "ladeanzeige: keine Anzeige\n");
		return 2;
	}
	t = open("/dev/tty0", O_RDWR | O_NOCTTY | O_CLOEXEC);
	if (t >= 0) {
		ioctl(t, KDSETMODE, KD_GRAPHICS);	/* sonst übermalt die Textkonsole das Bild */
		close(t);
	}
	fprintf(stderr, "ladeanzeige: Anzeige statt Start (%dx%d, Stride %d)\n", B, H, STRIDE);
	tfd = tasten_oeffnen();
	kerne(0);
	bis = jetzt() + DISPLAY_S;
	for (;;) {
		double nu = jetzt(), warte;
		fd_set m;
		struct timeval tv;

		if (am_kabel()) {
			abgezogen = -1;
		} else if (abgezogen < 0) {
			abgezogen = nu;
			bis = nu + CABLE_OFF_DISPLAY_S;
		} else if (nu - abgezogen >= CABLE_OFF_S) {
			fprintf(stderr, "ladeanzeige: Kabel ab, schalte aus\n");
			schreib(FB "blank", "0");
			schreib(FB "blank", "4");
			sync();
			reboot(RB_POWER_OFF);
			return 1;
		}
		if (gedrueckt >= 0 && nu - gedrueckt >= HOLD_S) {
			fprintf(stderr, "ladeanzeige: Einschalttaste gehalten, starte normal\n");
			kerne(1);
			akku(&prozent, &laedt);
			malen(prozent, laedt, 1);
			zeigen(fbfd);
			schreib(FB "blank", "0");
			schreib(BACKLIGHT, "250");
			if (tfd >= 0)
				ioctl(tfd, EVIOCGRAB, 0);
			return 0;
		}
		if (nu < bis) {
			akku(&prozent, &laedt);
			if (prozent != letzt_p || laedt != letzt_l || an != 1) {
				malen(prozent, laedt, 0);
				zeigen(fbfd);
				letzt_p = prozent;
				letzt_l = laedt;
			}
			if (an != 1) {
				schreib(FB "blank", "0");
				snprintf(b, sizeof(b), "%d", BRIGHT);
				schreib(BACKLIGHT, b);
				an = 1;
			}
		} else if (an != 0) {
			/* steht das Bild, ruht die Anzeige schon in der Hibernation: erst kurz wecken */
			schreib(FB "blank", "0");
			schreib(FB "blank", "4");
			an = 0;
		}
		warte = gedrueckt < 0 ? 1.0 : fmax(0.05, HOLD_S - (nu - gedrueckt));
		if (tfd < 0) {
			usleep((useconds_t)(warte * 1e6));
			continue;
		}
		FD_ZERO(&m);
		FD_SET(tfd, &m);
		tv.tv_sec = (time_t)warte;
		tv.tv_usec = (suseconds_t)((warte - tv.tv_sec) * 1e6);
		if (select(tfd + 1, &m, NULL, NULL, &tv) > 0) {
			struct input_event ev[64];
			ssize_t r = read(tfd, ev, sizeof(ev));
			int i;

			for (i = 0; r > 0 && i < (int)(r / sizeof(ev[0])); i++) {
				if (ev[i].type != EV_KEY || ev[i].code != KEY_POWER)
					continue;
				if (ev[i].value == 1) {
					gedrueckt = jetzt();
					war_an = an == 1;
					bis = gedrueckt + DISPLAY_S;
				} else if (ev[i].value == 0 && gedrueckt >= 0) {
					gedrueckt = -1;
					bis = war_an ? 0 : jetzt() + DISPLAY_S;
				}
			}
		}
	}
}
