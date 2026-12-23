// SPDX-License-Identifier: GPL-3.0-or-later
/*
 * oriole-weaver: Androids Weaver im Titan M2 über /dev/gsc0 (Kernel ab r327).
 *
 * Weg wie Android: libnos_datagram_citadel -> ioctl(GSC_IOC_GSA_NOS_CALL) mit
 * App 3 (APP_ID_WEAVER) und der Methodennummer als Parameter (REA
 * nos_app_weaver.so: GetConfig 0, Write 1, Read 2, EraseValue 3). Anfragen und
 * Antworten sind Protobuf (AOSP nugget/proto/nugget/app/weaver/weaver.proto),
 * hier von Hand kodiert; Antwortpuffer 64 Bytes wie response_buffer_size.
 *
 *   oriole-weaver config
 *   oriole-weaver read  SLOT KEYHEX          -> Wert (hex) | wrong-key/throttle MS
 *   oriole-weaver write SLOT KEYHEX VALUEHEX
 *   oriole-weaver erase SLOT                 (EraseValue: Schlüssel bleibt, Wert = 0)
 *
 * Exit: 0 ok, 2 falscher Schlüssel, 3 Wartezeit (throttle), 1 sonstiger Fehler.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define GSC_IOC_MAGIC 'c'
struct gsc_ioc_nos_call_req {
	uint8_t app_id;
	uint8_t reserved;
	uint16_t params;
	uint32_t arg_len;
	uint64_t buf;
	uint32_t reply_len;
	uint32_t call_status;
};
#define GSC_IOC_GSA_NOS_CALL _IOW(GSC_IOC_MAGIC, 3, struct gsc_ioc_nos_call_req)

#define APP_ID_WEAVER 0x03
enum { M_GET_CONFIG = 0, M_WRITE = 1, M_READ = 2, M_ERASE_VALUE = 3 };
#define REPLY_MAX 64
#define DATA_MAX 32

/* ---- Protobuf (nur varint und bytes) ---------------------------------- */
static size_t pb_varint(uint8_t *p, uint64_t v)
{
	size_t n = 0;

	do {
		p[n] = v & 0x7f;
		v >>= 7;
		if (v)
			p[n] |= 0x80;
		n++;
	} while (v);
	return n;
}

static size_t pb_u32(uint8_t *p, unsigned int field, uint32_t v)
{
	size_t n;

	if (!v)		/* proto3: Nullwerte entfallen */
		return 0;
	n = pb_varint(p, field << 3 | 0);
	return n + pb_varint(p + n, v);
}

static size_t pb_bytes(uint8_t *p, unsigned int field, const uint8_t *b, size_t len)
{
	size_t n;

	if (!len)
		return 0;
	n = pb_varint(p, field << 3 | 2);
	n += pb_varint(p + n, len);
	memcpy(p + n, b, len);
	return n + len;
}

struct pb_feld {
	uint64_t v;		/* varint */
	const uint8_t *b;	/* bytes */
	size_t len;
	int da;
};

/* liest Felder 1..7; unbekannte Typen -> Fehler */
static int pb_lesen(const uint8_t *p, size_t len, struct pb_feld f[8])
{
	size_t i = 0;

	memset(f, 0, sizeof(*f) * 8);
	while (i < len) {
		uint64_t tag = 0, v = 0;
		int s = 0;

		do {
			if (i >= len || s > 63)
				return -1;
			tag |= (uint64_t)(p[i] & 0x7f) << s;
			s += 7;
		} while (p[i++] & 0x80);
		s = 0;
		if ((tag & 7) != 0 && (tag & 7) != 2)
			return -1;
		do {
			if (i >= len || s > 63)
				return -1;
			v |= (uint64_t)(p[i] & 0x7f) << s;
			s += 7;
		} while (p[i++] & 0x80);
		if ((tag & 7) == 2) {
			if (v > len - i)
				return -1;
			if ((tag >> 3) < 8) {
				f[tag >> 3].b = p + i;
				f[tag >> 3].len = v;
				f[tag >> 3].da = 1;
			}
			i += v;
		} else if ((tag >> 3) < 8) {
			f[tag >> 3].v = v;
			f[tag >> 3].da = 1;
		}
	}
	return 0;
}

/* ---- Aufruf ----------------------------------------------------------- */
static int weaver_call(uint16_t method, const uint8_t *req, size_t req_len,
		       uint8_t *rsp, size_t *rsp_len)
{
	uint8_t buf[256];
	struct gsc_ioc_nos_call_req r = { 0 };
	int fd, ret;

	if (req_len > sizeof(buf))
		return -E2BIG;
	memcpy(buf, req, req_len);
	fd = open("/dev/gsc0", O_RDWR | O_CLOEXEC);
	if (fd < 0)
		return -errno;
	r.app_id = APP_ID_WEAVER;
	r.params = method;
	r.arg_len = req_len;
	r.buf = (uintptr_t)buf;
	r.reply_len = REPLY_MAX;
	ret = ioctl(fd, GSC_IOC_GSA_NOS_CALL, &r);
	ret = ret < 0 ? -errno : 0;
	close(fd);
	if (ret)
		return ret;
	if (r.call_status) {
		fprintf(stderr, "oriole-weaver: Titan meldet Status 0x%x\n", r.call_status);
		return -EIO;
	}
	if (r.reply_len > REPLY_MAX)
		return -EIO;
	memcpy(rsp, buf, r.reply_len);
	*rsp_len = r.reply_len;
	return 0;
}

static int hex_lesen(const char *s, uint8_t *out, size_t max)
{
	size_t n = strlen(s), i;

	if (n % 2 || n / 2 > max)
		return -1;
	for (i = 0; i < n / 2; i++) {
		unsigned int b;

		if (sscanf(s + 2 * i, "%2x", &b) != 1)
			return -1;
		out[i] = b;
	}
	return n / 2;
}

static uint32_t zahl(const char *s)
{
	char *e;
	unsigned long v = strtoul(s, &e, 10);

	if (*e || v > 0xffffffffUL) {
		fprintf(stderr, "oriole-weaver: keine Zahl: %s\n", s);
		exit(1);
	}
	return v;
}

static int fehler(int ret)
{
	fprintf(stderr, "oriole-weaver: %s\n", strerror(-ret));
	return 1;
}

int main(int argc, char **argv)
{
	uint8_t req[128] = { 0 }, rsp[REPLY_MAX], key[DATA_MAX], val[DATA_MAX];
	struct pb_feld f[8];
	size_t n = 0, rl = 0;
	int kl, vl, ret, i;

	if (argc == 2 && !strcmp(argv[1], "config")) {
		ret = weaver_call(M_GET_CONFIG, req, 0, rsp, &rl);
		if (ret)
			return fehler(ret);
		if (pb_lesen(rsp, rl, f))
			return fehler(-EPROTO);
		printf("slots %llu key_size %llu value_size %llu\n",
		       (unsigned long long)f[1].v, (unsigned long long)f[2].v,
		       (unsigned long long)f[3].v);
		return 0;
	}
	if (argc == 4 && !strcmp(argv[1], "read")) {
		kl = hex_lesen(argv[3], key, sizeof(key));
		if (kl <= 0)
			return fehler(-EINVAL);
		n = pb_u32(req, 1, zahl(argv[2]));
		n += pb_bytes(req + n, 2, key, kl);
		ret = weaver_call(M_READ, req, n, rsp, &rl);
		if (ret)
			return fehler(ret);
		if (pb_lesen(rsp, rl, f))
			return fehler(-EPROTO);
		if (f[1].v == 1) {	/* WRONG_KEY */
			printf("wrong-key %llu\n", (unsigned long long)f[2].v);
			return 2;
		}
		if (f[1].v == 2) {	/* THROTTLE */
			printf("throttle %llu\n", (unsigned long long)f[2].v);
			return 3;
		}
		if (f[1].v != 0)
			return fehler(-EPROTO);
		for (i = 0; i < (int)f[3].len; i++)
			printf("%02x", f[3].b[i]);
		printf("\n");
		return 0;
	}
	if (argc == 5 && !strcmp(argv[1], "write")) {
		kl = hex_lesen(argv[3], key, sizeof(key));
		vl = hex_lesen(argv[4], val, sizeof(val));
		if (kl <= 0 || vl <= 0)
			return fehler(-EINVAL);
		n = pb_u32(req, 1, zahl(argv[2]));
		n += pb_bytes(req + n, 2, key, kl);
		n += pb_bytes(req + n, 3, val, vl);
		ret = weaver_call(M_WRITE, req, n, rsp, &rl);
		return ret ? fehler(ret) : 0;
	}
	if (argc == 3 && !strcmp(argv[1], "erase")) {
		n = pb_u32(req, 1, zahl(argv[2]));
		ret = weaver_call(M_ERASE_VALUE, req, n, rsp, &rl);
		return ret ? fehler(ret) : 0;
	}
	fprintf(stderr, "Aufruf: oriole-weaver config | read SLOT KEYHEX | write SLOT KEYHEX VALUEHEX | erase SLOT\n");
	return 1;
}
