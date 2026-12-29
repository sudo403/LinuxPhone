// SPDX-License-Identifier: GPL-2.0-only
/* Offline GPT audit or read-only initramfs. No mount, BLKROSET or SCSI pass-through. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/fs.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#include "ni050-disk.h"

struct drive {
	int fd;
	unsigned bs;
	u64 blocks, boot;
};
static struct drive lu[NI_LUS];
static struct ni_table table;

static void stop(const char *reason)
{
	fprintf(stderr, "NI060 STOP %s\n", reason);
	exit(1);
}

static int block(void *arg, u64 n, u8 *dest)
{
	struct drive *d = arg;
	if (n >= d->blocks || n > INT64_MAX / d->bs)
		return -1;
	return pread(d->fd, dest, d->bs, n * d->bs) != d->bs;
}

static u64 attribute(const char *dir, const char *name)
{
	char file[PATH_MAX], buf[64], *end;
	if (snprintf(file, sizeof file, "%s/%s", dir, name) >= (int)sizeof file)
		stop("path");
	int fd = open(file, O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
	if (fd < 0) stop("sysfs");
	ssize_t n = read(fd, buf, sizeof buf - 1);
	close(fd);
	if (n <= 0 || n >= (ssize_t)sizeof buf - 1 || buf[n-1] != '\n')
		stop("attribute");
	buf[n-1] = 0;
	errno = 0;
	u64 value = strtoull(buf, &end, 0);
	if (errno || end == buf || *end || *buf == '-') stop("number");
	return value;
}

static void hardware(unsigned *manufacturer, unsigned *version)
{
	char compatible[128], controller[PATH_MAX] = "";
	int fd = open("/proc/device-tree/compatible", O_RDONLY|O_CLOEXEC);
	if (fd < 0 || read(fd, compatible, sizeof compatible) < (ssize_t)sizeof("google,gs101-oriole")
	    || memcmp(compatible, "google,gs101-oriole", sizeof("google,gs101-oriole")))
		stop("board");
	close(fd);
	for (int i = 0; i < 26; i++) {
		char sys[64], path[PATH_MAX], dev[32];
		snprintf(sys, sizeof sys, "/sys/class/block/sd%c/device", 'a'+i);
		if (!realpath(sys, path)) continue;
		char *host = strstr(path, "/14700000.ufs/host");
		if (!host) continue;
		char *last = strrchr(path, '/');
		unsigned h, channel, id, lun;
		char tail;
		if (sscanf(last+1, "%u:%u:%u:%u%c", &h, &channel, &id, &lun, &tail) != 4
		    || channel || id || lun >= NI_LUS || lu[lun].fd >= 0)
			stop("unexpected LU");
		struct drive *d = &lu[lun];
		u64 shift = attribute(path, "unit_descriptor/logical_block_size");
		d->blocks = attribute(path, "unit_descriptor/logical_block_count");
		d->boot = attribute(path, "unit_descriptor/boot_lun_id");
		if (attribute(path, "unit_descriptor/lu_enable") != 1 || shift < 9 || shift > 12
		    || !ni_geometry(d->blocks, 1u << shift) || d->boot > 2)
			stop("descriptor");
		host[sizeof("/14700000.ufs")-1] = 0;
		if (*controller && strcmp(controller, path)) stop("controller");
		strcpy(controller, path);
		snprintf(dev, sizeof dev, "/dev/sd%c", 'a'+i);
		struct stat st;
		d->fd = open(dev, O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
		int ro = 0;
		u64 bytes;
		if (d->fd < 0 || fstat(d->fd, &st) || !S_ISBLK(st.st_mode)
		    || major(st.st_rdev) != 8 || minor(st.st_rdev) != 16u * (unsigned)i
		    || ioctl(d->fd, BLKROGET, &ro) || !ro
		    || ioctl(d->fd, BLKSSZGET, &d->bs) || d->bs != (1u << shift)
		    || ioctl(d->fd, BLKGETSIZE64, &bytes) || bytes != d->blocks * d->bs)
			stop("require read-only whole LU and matching geometry");
	}
	if (!*controller || attribute(controller, "device_descriptor/number_of_luns") != NI_LUS)
		stop("LU count");
	*manufacturer = attribute(controller, "device_descriptor/manufacturer_id");
	*version = attribute(controller, "device_descriptor/specification_version");
}

int main(int argc, char **argv)
{
	unsigned manufacturer = 0, version = 0;
	for (unsigned i = 0; i < NI_LUS; i++) lu[i].fd = -1;
	if (argc == 2 && !strcmp(argv[1], "--read-only-ufs")) {
		hardware(&manufacturer, &version);
	} else if (argc == 6 && !strcmp(argv[1], "--fixture")) {
		for (unsigned i = 0; i < NI_LUS; i++) {
			struct stat st;
			struct drive *d = &lu[i];
			if (lstat(argv[i+2], &st) || !S_ISREG(st.st_mode)) stop("fixture");
			d->fd = open(argv[i+2], O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
			if (d->fd < 0 || fstat(d->fd, &st) || !S_ISREG(st.st_mode)
			    || st.st_size % 4096) stop("fixture");
			d->bs = 4096;
			d->blocks = st.st_size / d->bs;
		}
	} else stop("usage: --read-only-ufs OR --fixture LU0 LU1 LU2 LU3");
	printf("NI050 UFS %04x %04x %u\n", manufacturer, version, NI_LUS);
	for (unsigned i = 0; i < NI_LUS; i++) {
		struct drive *d = &lu[i];
		if (d->fd < 0 || !ni_geometry(d->blocks, d->bs)) stop("geometry");
		printf("NI050 GEOMETRY %u %u %llu %llu\n", i, d->bs, d->blocks, d->boot);
	}
	for (unsigned i = 0; i < NI_LUS; i++) {
		struct drive *d = &lu[i];
		const char *err = ni_parse(&table, d->blocks, d->bs, block, d);
		if (err) stop(err);
		printf("NI050 LU %u %u %llu\n", i, d->bs, d->blocks);
		printf("NI050 GPT %u %llu %llu\n", i, ni_le64(table.h[0]+40), ni_le64(table.h[0]+48));
		unsigned count = 0;
		for (unsigned j = 0; j < NI_COUNT; j++) {
			u8 *p = table.entries + NI_ENTRY*j;
			if (!ni_le64(p+32)) continue;
			const char *name = ni_name(p);
			if (!strcmp(name, "unknown")) stop("unknown label");
			printf("NI050 PART %u %u %llu %llu %s\n", i, j+1, ni_le64(p+32), ni_le64(p+40), name);
			count++;
		}
		printf("NI050 END %u %u\n", i, count);
		close(d->fd);
	}
	puts("NI050 COMPLETE");
	return fflush(stdout) != 0;
}
