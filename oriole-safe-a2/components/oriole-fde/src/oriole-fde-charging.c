// SPDX-License-Identifier: GPL-3.0-or-later
/*
 * Charging display of the powered-off Pixel 6 in the initramfs (encrypted root: the Python program
 * oriole-charging-mode from oriole-system is not reachable before unlocking). Same picture and same
 * behaviour as that program (modelled on Android's healthd_mode_charger.cpp):
 *   - battery icon with charge level, display off after 12 s; short press of the power button = display on/off
 *   - hold the power button for 2 s = boot normally (the program exits with 0, the hook then asks for the PIN)
 *   - cable unplugged = power off after 10 s
 *   CPU cores 1-3 and 5-7 are offline meanwhile (init.gs101.rc, "on charger").
 * Font: glyphs.h (pre-rendered with cairo/Noto Sans as in the Python program, see tools/glyphs.py).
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

#include "glyphs.h"

#define BATTERY		"/sys/class/power_supply/max170xx_battery/"
#define CHARGER		"/sys/class/power_supply/max77759-charger/online"
#define BACKLIGHT	"/sys/class/backlight/s6e3fc3/brightness"
#define FB		"/sys/class/graphics/fb0/"
#define DISPLAY_S	12.0
#define HOLD_S		2.0
#define CABLE_OFF_S	10.0
#define CABLE_OFF_DISPLAY_S 3.0
#define BRIGHT		250

static const int cores_off[] = { 1, 2, 3, 5, 6, 7 };
static int B = 1080, H = 2400, STRIDE = 4320;
static float *canvas;	/* RGB, 3 floats per pixel */

static int read_str(const char *p, char *buf, size_t n)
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

static void write_str(const char *p, const char *w)
{
	int fd = open(p, O_WRONLY | O_CLOEXEC);

	if (fd < 0 || write(fd, w, strlen(w)) < 0)
		fprintf(stderr, "oriole-fde-charging: %s: %s\n", p, strerror(errno));
	if (fd >= 0)
		close(fd);
}

static double now(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

/* ---- Drawing (like cairo: anti-aliasing from the distance to the shape) ---- */
static void blend(int x, int y, const float c[3], float a)
{
	float *p;
	int i;

	if (a <= 0 || x < 0 || y < 0 || x >= B || y >= H)
		return;
	if (a > 1)
		a = 1;
	p = canvas + 3 * ((size_t)y * B + x);
	for (i = 0; i < 3; i++)
		p[i] = p[i] * (1 - a) + c[i] * a;
}

/* signed distance to a rounded rectangle (x, y, w, h, r) */
static float rr_distance(float px, float py, float x, float y, float w, float h, float r)
{
	float qx = fabsf(px - (x + w / 2)) - (w / 2 - r), qy = fabsf(py - (y + h / 2)) - (h / 2 - r);
	float ax = qx > 0 ? qx : 0, ay = qy > 0 ? qy : 0, m = qx > qy ? qx : qy;

	return sqrtf(ax * ax + ay * ay) + (m < 0 ? m : 0) - r;
}

static float clamp01(float v)
{
	return v < 0 ? 0 : v > 1 ? 1 : v;
}

static void fill_rounded(float x, float y, float w, float h, float r, const float c[3])
{
	int px, py;

	for (py = (int)y - 1; py <= (int)(y + h) + 1; py++)
		for (px = (int)x - 1; px <= (int)(x + w) + 1; px++)
			blend(px, py, c, clamp01(0.5f - rr_distance(px + 0.5f, py + 0.5f, x, y, w, h, r)));
}

static void stroke_rounded(float x, float y, float w, float h, float r, float width, const float c[3])
{
	int px, py, m = (int)width;

	for (py = (int)y - m; py <= (int)(y + h) + m; py++)
		for (px = (int)x - m; px <= (int)(x + w) + m; px++) {
			float d = rr_distance(px + 0.5f, py + 0.5f, x, y, w, h, r);

			blend(px, py, c, clamp01(0.5f - (fabsf(d) - width / 2)));
		}
}

/* fill level: rectangle (x, top, w, bottom) inside the inner rounded shape */
static void fill_level(float x, float y, float w, float h, float r, float top, const float c[3])
{
	int px, py;

	for (py = (int)top; py <= (int)(y + h) + 1; py++)
		for (px = (int)x - 1; px <= (int)(x + w) + 1; px++) {
			float a = clamp01(0.5f - rr_distance(px + 0.5f, py + 0.5f, x, y, w, h, r));

			a *= clamp01(py + 1 - top);
			blend(px, py, c, a);
		}
}

static int in_polygon(float px, float py, const float (*p)[2], int n)
{
	int i, j, in = 0;

	for (i = 0, j = n - 1; i < n; j = i++)
		if ((p[i][1] > py) != (p[j][1] > py) &&
		    px < (p[j][0] - p[i][0]) * (py - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0])
			in = !in;
	return in;
}

static void fill_polygon(const float (*p)[2], int n, const float c[3])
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
					t += in_polygon(px + (sx + 0.5f) / 4, py + (sy + 0.5f) / 4, p, n);
			blend(px, py, c, t / 16.0f);
		}
}

static const struct glyph *find_glyph(unsigned cp)
{
	size_t i;

	for (i = 0; i < sizeof(glyphs) / sizeof(glyphs[0]); i++)
		if (glyphs[i].cp == cp)
			return &glyphs[i];
	return NULL;
}

static void draw_glyph(const struct glyph *g, double pen, double baseline, const float c[3])
{
	int x0 = (int)lround(pen) + g->ox, y0 = (int)lround(baseline) + g->oy, x, y;

	for (y = 0; y < g->h; y++)
		for (x = 0; x < g->w; x++)
			blend(x0 + x, y0 + y, c, g->pix[y * g->w + x] / 255.0f);
}

/* line centred like line() in the Python program: x = w/2 - width/2 - x_bearing */
static void draw_text(const unsigned *cps, int n, double baseline, const float c[3])
{
	const struct glyph *g[8];
	double width = 0, pen;
	int i;

	for (i = 0; i < n; i++)
		if (!(g[i] = find_glyph(cps[i])))
			return;
	for (i = 0; i < n - 1; i++)
		width += g[i]->adv;
	width += g[n - 1]->xb + g[n - 1]->bw - g[0]->xb;
	pen = B / 2.0 - width / 2 - g[0]->xb;
	for (i = 0; i < n; i++) {
		draw_glyph(g[i], pen, baseline, c);
		pen += g[i]->adv;
	}
}

static void render(int percent, int charging, int with_line)
{
	static const float grey[3] = { 0.85f, 0.85f, 0.85f }, white[3] = { 1, 1, 1 },
		red[3] = { 0.9f, 0.25f, 0.2f }, green[3] = { 0.3f, 0.75f, 0.4f };
	float x = B / 2.0f - 130, y = H / 2.0f - 330, w = 260, ht = 460, r = 44;
	unsigned cps[8];
	int n = 0;

	memset(canvas, 0, sizeof(float) * 3 * B * H);
	fill_rounded(B / 2.0f - 50, y - 34, 100, 50, 14, grey);
	stroke_rounded(x, y, w, ht, r, 14, grey);
	if (percent >= 0) {
		float full = (ht - 40) * percent / 100.0f;

		fill_level(x + 20, y + 20, w - 40, ht - 40, r - 18, y + ht - 20 - full, percent < 15 ? red : green);
	}
	if (charging) {
		static const float d[6][2] = { { 20, -110 }, { -60, 20 }, { -5, 20 }, { -20, 110 }, { 60, -20 }, { 5, -20 } };
		float p[6][2];
		int i;

		for (i = 0; i < 6; i++) {
			p[i][0] = B / 2.0f + d[i][0];
			p[i][1] = y + ht / 2 + d[i][1];
		}
		fill_polygon(p, 6, white);
	}
	if (percent < 0) {
		cps[n++] = 0x2013;
	} else {
		char z[12];
		int i;

		snprintf(z, sizeof(z), "%d", percent > 100 ? 100 : percent);
		for (i = 0; z[i]; i++)
			cps[n++] = (unsigned char)z[i];
		cps[n++] = ' ';
		cps[n++] = '%';
	}
	draw_text(cps, n, y + ht + 190, white);
	if (with_line) {
		double s = B / 2.0 - starting_line.bw / 2 - starting_line.xb;

		draw_glyph(&starting_line, s, y + ht + 290, white);
	}
}

static void present(int fbfd)
{
	unsigned char *z = calloc(1, STRIDE);
	int x, y;

	if (!z)
		return;
	lseek(fbfd, 0, SEEK_SET);
	for (y = 0; y < H; y++) {
		const float *p = canvas + 3 * (size_t)y * B;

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

/* ---- State ---- */
static void battery(int *percent, int *charging)
{
	char b[32];

	*percent = read_str(BATTERY "capacity", b, sizeof(b)) ? -1 : atoi(b);
	*charging = !read_str(BATTERY "status", b, sizeof(b)) && !strcmp(b, "Charging");
}

static int on_cable(void)
{
	char b[8];

	return !read_str(CHARGER, b, sizeof(b)) && b[0] == '1';
}

static void cores(int online)
{
	char p[64];
	size_t i;

	for (i = 0; i < sizeof(cores_off) / sizeof(cores_off[0]); i++) {
		snprintf(p, sizeof(p), "/sys/devices/system/cpu/cpu%d/online", cores_off[i]);
		write_str(p, online ? "1" : "0");
	}
}

static int open_keys(void)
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
			if (read_str(p, name, sizeof(name)) || strcmp(name, "gpio-keys"))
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
	int fbfd = -1, tfd, shown = -1, percent, charging, was_on = 0, t, last_p = -2, last_c = -1;
	double until, pressed = -1, unplugged = -1;

	/* "oriole-fde-charging image FILE.ppm PERCENT [charging [line]]": dump the picture for comparison with the Python program */
	if (argc >= 4 && !strcmp(argv[1], "image")) {
		FILE *f = fopen(argv[2], "wb");
		int i;

		canvas = calloc((size_t)B * H * 3, sizeof(float));
		if (!f || !canvas)
			return 1;
		render(atoi(argv[3]), argc > 4, argc > 5);
		fprintf(f, "P6 %d %d 255\n", B, H);
		for (i = 0; i < B * H * 3; i++)
			fputc((int)lroundf(canvas[i] * 255), f);
		fclose(f);
		return 0;
	}

	/* live mode only on request ("start"), never by accident on another machine */
	if (argc != 2 || strcmp(argv[1], "start")) {
		fprintf(stderr, "Usage: oriole-fde-charging start | oriole-fde-charging image FILE.ppm PERCENT [charging [line]]\n");
		return 1;
	}
	for (t = 0; t < 60; t++) {	/* display and backlight appear with gs101_drm and the panel */
		if (!access("/dev/fb0", W_OK) && !access(BACKLIGHT, W_OK))
			break;
		usleep(500000);
	}
	if (!read_str(FB "virtual_size", b, sizeof(b)))
		sscanf(b, "%d,%d", &B, &H);
	if (!read_str(FB "stride", b, sizeof(b)))
		STRIDE = atoi(b);
	canvas = calloc((size_t)B * H * 3, sizeof(float));
	fbfd = open("/dev/fb0", O_WRONLY | O_CLOEXEC);
	if (!canvas || fbfd < 0) {
		fprintf(stderr, "oriole-fde-charging: no display\n");
		return 2;
	}
	t = open("/dev/tty0", O_RDWR | O_NOCTTY | O_CLOEXEC);
	if (t >= 0) {
		ioctl(t, KDSETMODE, KD_GRAPHICS);	/* otherwise the text console paints over the picture */
		close(t);
	}
	fprintf(stderr, "oriole-fde-charging: display instead of boot (%dx%d, Stride %d)\n", B, H, STRIDE);
	tfd = open_keys();
	cores(0);
	until = now() + DISPLAY_S;
	for (;;) {
		double t_now = now(), wait_s;
		fd_set m;
		struct timeval tv;

		if (on_cable()) {
			unplugged = -1;
		} else if (unplugged < 0) {
			unplugged = t_now;
			until = t_now + CABLE_OFF_DISPLAY_S;
		} else if (t_now - unplugged >= CABLE_OFF_S) {
			fprintf(stderr, "oriole-fde-charging: cable unplugged, powering off\n");
			write_str(FB "blank", "0");
			write_str(FB "blank", "4");
			sync();
			reboot(RB_POWER_OFF);
			return 1;
		}
		if (pressed >= 0 && t_now - pressed >= HOLD_S) {
			fprintf(stderr, "oriole-fde-charging: power button held, booting normally\n");
			cores(1);
			battery(&percent, &charging);
			render(percent, charging, 1);
			present(fbfd);
			write_str(FB "blank", "0");
			write_str(BACKLIGHT, "250");
			if (tfd >= 0)
				ioctl(tfd, EVIOCGRAB, 0);
			return 0;
		}
		if (t_now < until) {
			battery(&percent, &charging);
			if (percent != last_p || charging != last_c || shown != 1) {
				render(percent, charging, 0);
				present(fbfd);
				last_p = percent;
				last_c = charging;
			}
			if (shown != 1) {
				write_str(FB "blank", "0");
				snprintf(b, sizeof(b), "%d", BRIGHT);
				write_str(BACKLIGHT, b);
				shown = 1;
			}
		} else if (shown != 0) {
			/* once the picture is static the display already rests in hibernation: wake it briefly first */
			write_str(FB "blank", "0");
			write_str(FB "blank", "4");
			shown = 0;
		}
		wait_s = pressed < 0 ? 1.0 : fmax(0.05, HOLD_S - (t_now - pressed));
		if (tfd < 0) {
			usleep((useconds_t)(wait_s * 1e6));
			continue;
		}
		FD_ZERO(&m);
		FD_SET(tfd, &m);
		tv.tv_sec = (time_t)wait_s;
		tv.tv_usec = (suseconds_t)((wait_s - tv.tv_sec) * 1e6);
		if (select(tfd + 1, &m, NULL, NULL, &tv) > 0) {
			struct input_event ev[64];
			ssize_t r = read(tfd, ev, sizeof(ev));
			int i;

			for (i = 0; r > 0 && i < (int)(r / sizeof(ev[0])); i++) {
				if (ev[i].type != EV_KEY || ev[i].code != KEY_POWER)
					continue;
				if (ev[i].value == 1) {
					pressed = now();
					was_on = shown == 1;
					until = pressed + DISPLAY_S;
				} else if (ev[i].value == 0 && pressed >= 0) {
					pressed = -1;
					until = was_on ? 0 : now() + DISPLAY_S;
				}
			}
		}
	}
}
