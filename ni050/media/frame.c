// SPDX-License-Identifier: GPL-2.0-only
/* One mapped GS101 frame. Media graph and sensor mode must already match.
 * No debugfs, no arbitrary register access and no automatic discovery/start. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

static const struct {
	const char *order;
	uint32_t pixel;
} bayer[] = {
	{"RGGB", V4L2_PIX_FMT_SRGGB10P}, {"GBRG", V4L2_PIX_FMT_SGBRG10P},
	{"GRBG", V4L2_PIX_FMT_SGRBG10P}, {"BGGR", V4L2_PIX_FMT_SBGGR10P}
};

static int valid(unsigned w, unsigned h, unsigned stride)
{
	return w >= 64 && w <= 8192 && !(w % 4) && h >= 64 && h <= 8192 &&
	       !(h % 2) && stride == (((w * 5 / 4) + 15) & ~15u);
}

static unsigned unpack(const uint8_t *p, unsigned x)
{
	const uint8_t *g = p + x / 4 * 5;
	return (g[x % 4] << 2) | ((g[4] >> (2 * (x % 4))) & 3);
}

/* Half-size RGB, preserving 10-bit precision. No assumed black level or WB. */
static int convert(const uint8_t *data, unsigned w, unsigned h, unsigned stride,
		   const char *order)
{
	uint8_t row[8192 * 3];
	printf("P6\n%u %u\n1023\n", w / 2, h / 2);
	for (unsigned y = 0; y < h; y += 2) {
		for (unsigned x = 0; x < w; x += 2) {
			unsigned rgb[3] = {};
			for (unsigned i = 0; i < 4; i++) {
				unsigned c = order[i] == 'R' ? 0 : order[i] == 'B' ? 2 : 1;
				rgb[c] += unpack(data + (y + i / 2) * stride, x + i % 2);
			}
			rgb[1] = (rgb[1] + 1) / 2;
			for (unsigned k = 0; k < 3; k++) {
				row[3*x + k*2] = rgb[k] >> 8;
				row[3*x + k*2 + 1] = rgb[k];
			}
		}
		if (fwrite(row, 3, w, stdout) != w)
			return 1;
	}
	return fflush(stdout) != 0;
}

static int capture(int fd)
{
	struct v4l2_capability cap = {};
	struct v4l2_format fmt = {.type = V4L2_BUF_TYPE_VIDEO_CAPTURE};
	struct v4l2_pix_format *f = &fmt.fmt.pix;
	struct v4l2_requestbuffers req = {
		.type = fmt.type, .memory = V4L2_MEMORY_MMAP, .count = 3
	};
	struct v4l2_buffer buf = {.type = fmt.type, .memory = req.memory};
	struct pollfd event = {.fd = fd, .events = POLLIN};
	void *maps[3] = {};
	size_t len[3] = {};
	uint8_t *copy = NULL;
	int rc = 1;
	const char *order = NULL;

	if (ioctl(fd, VIDIOC_QUERYCAP, &cap) ||
	    memcmp(cap.driver, "gs101-csis", sizeof("gs101-csis")) ||
	    ioctl(fd, VIDIOC_G_FMT, &fmt) ||
	    !valid(f->width, f->height, f->bytesperline))
		return 1;
	for (unsigned i = 0; i < 4; i++)
		if (bayer[i].pixel == f->pixelformat)
			order = bayer[i].order;
	size_t bytes = f->bytesperline * f->height;
	if (!order || f->sizeimage < bytes || f->sizeimage > 96u << 20 ||
	    ioctl(fd, VIDIOC_REQBUFS, &req) || req.count != 3)
		return 1;
	copy = malloc(bytes);
	if (!copy)
		return 1;
	for (unsigned i = 0; i < 3; i++) {
		struct v4l2_buffer b = {.type = fmt.type, .memory = req.memory, .index = i};
		if (ioctl(fd, VIDIOC_QUERYBUF, &b) || b.length < bytes || b.length > 96u << 20)
			goto out;
		len[i] = b.length;
		maps[i] = mmap(NULL, b.length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, b.m.offset);
		if (maps[i] == MAP_FAILED || ioctl(fd, VIDIOC_QBUF, &b))
			goto out;
	}
	if (ioctl(fd, VIDIOC_STREAMON, &fmt.type))
		goto out;
	if (poll(&event, 1, 2500) == 1 && event.revents == POLLIN &&
	    !ioctl(fd, VIDIOC_DQBUF, &buf) && buf.index < 3 &&
	    !(buf.flags & V4L2_BUF_FLAG_ERROR) &&
	    buf.bytesused >= bytes && buf.bytesused <= len[buf.index]) {
		memcpy(copy, maps[buf.index], bytes); /* never include trailing PDAF */
		rc = 0;
	}
	if (ioctl(fd, VIDIOC_STREAMOFF, &fmt.type))
		rc = 1;
out:
	for (unsigned i = 0; i < 3; i++)
		if (maps[i] && maps[i] != MAP_FAILED)
			munmap(maps[i], len[i]);
	if (!rc)
		rc = convert(copy, f->width, f->height, f->bytesperline, order);
	free(copy);
	return rc;
}

int main(int argc, char **argv)
{
	if (argc == 3 && !strcmp(argv[1], "--capture-one")) {
		struct stat st;
		if (strncmp(argv[2], "/dev/video", 10) || !argv[2][10] ||
		    strspn(argv[2] + 10, "0123456789") != strlen(argv[2] + 10) ||
		    lstat(argv[2], &st) || !S_ISCHR(st.st_mode))
			return 1;
		int fd = open(argv[2], O_RDWR | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
		if (fd < 0)
			return 1;
		int rc = capture(fd);
		close(fd);
		return rc;
	}
	if (argc == 5 && !strcmp(argv[1], "--raw10")) {
		char *a, *b;
		unsigned long w = strtoul(argv[2], &a, 10), h = strtoul(argv[3], &b, 10);
		unsigned stride = (w * 5 / 4 + 15) & ~15u;
		if (*a || *b || w > 8192 || h > 8192 || !valid(w, h, stride))
			return 2;
		for (unsigned i = 0; i < 4; i++) {
			if (strcmp(argv[4], bayer[i].order))
				continue;
			size_t bytes = h * stride;
			uint8_t *raw = malloc(bytes);
			int rc = !raw || fread(raw, 1, bytes, stdin) != bytes ||
				 fgetc(stdin) != EOF || ferror(stdin) ||
				 convert(raw, w, h, stride, argv[4]);
			free(raw);
			return rc;
		}
	}
	fprintf(stderr, "--raw10 W H RGGB < frame.raw > image.ppm | --capture-one /dev/videoN\n");
	return 2;
}
