// SPDX-License-Identifier: GPL-3.0-or-later
/* Weaver client for the Titan M2 via /dev/gsc0 - shared by oriole-weaver and oriole-fde (see oriole-weaver.c) */
#ifndef ORIOLE_WEAVER_H
#define ORIOLE_WEAVER_H
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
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
/*
 * Methods as in Android's weaver.proto (embedded in libnosprotos.so): GetConfig 0, Write 1, Read 2,
 * EraseValue 3, WarmUp 4, GetTimeout 5. ReadResponse: error 1, throttle32 2, value 3, throttle64 4;
 * GetTimeoutRequest: slot 1; GetTimeoutResponse: status 1 (0 OK, 1 FAILED), timeout64 2 (ms).
 */
enum { M_GET_CONFIG = 0, M_WRITE = 1, M_READ = 2, M_ERASE_VALUE = 3, M_WARM_UP = 4, M_GET_TIMEOUT = 5 };
#define REPLY_MAX 64
#define DATA_MAX 32

/* ---- Protobuf (varint and bytes only) ---------------------------------- */
static inline size_t pb_varint(uint8_t *p, uint64_t v)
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

static inline size_t pb_u32(uint8_t *p, unsigned int field, uint32_t v)
{
	size_t n;

	if (!v)		/* proto3: zero values are omitted */
		return 0;
	n = pb_varint(p, field << 3 | 0);
	return n + pb_varint(p + n, v);
}

static inline size_t pb_bytes(uint8_t *p, unsigned int field, const uint8_t *b, size_t len)
{
	size_t n;

	if (!len)
		return 0;
	n = pb_varint(p, field << 3 | 2);
	n += pb_varint(p + n, len);
	memcpy(p + n, b, len);
	return n + len;
}

struct pb_field {
	uint64_t v;		/* varint */
	const uint8_t *b;	/* bytes */
	size_t len;
	int present;
};

/* parses fields 1..7; unknown wire types -> error */
static inline int pb_parse(const uint8_t *p, size_t len, struct pb_field f[8])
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
				f[tag >> 3].present = 1;
			}
			i += v;
		} else if ((tag >> 3) < 8) {
			f[tag >> 3].v = v;
			f[tag >> 3].present = 1;
		}
	}
	return 0;
}

/* ---- Call ----------------------------------------------------------- */
static inline int weaver_call(uint16_t method, const uint8_t *req, size_t req_len,
		       uint8_t *rsp, size_t *rsp_len)
{
	(void)method; (void)req; (void)req_len;
	(void)rsp; (void)rsp_len;
	return -EACCES;
}

/*
 * Throttle time of a ReadResponse in ms: throttle64 if present, otherwise throttle32. Like Android's HAL
 * (WeaverAidl.cpp); the chip sets throttle32 to 0xffffffff when the time does not fit into 32 bits.
 */
static inline uint64_t weaver_throttle_ms(const struct pb_field f[8])
{
	return f[4].present ? f[4].v : f[2].v;
}

/* Weaver.Read: 0 = value in val, 1 = wrong key, 2 = throttled; *ms = throttle time; <0 error */
static inline int weaver_read(uint32_t slot, const uint8_t *key, size_t kl, uint8_t *val, size_t *vl, uint64_t *ms)
{
	uint8_t req[96] = { 0 }, rsp[REPLY_MAX];
	struct pb_field f[8];
	size_t n, rl = 0;
	int ret;

	n = pb_u32(req, 1, slot);
	n += pb_bytes(req + n, 2, key, kl);
	ret = weaver_call(M_READ, req, n, rsp, &rl);
	if (ret)
		return ret;
	if (pb_parse(rsp, rl, f))
		return -EPROTO;
	*ms = weaver_throttle_ms(f);
	if (f[1].v == 1 || f[1].v == 2)
		return f[1].v;
	if (f[1].v != 0 || f[3].len > *vl)
		return -EPROTO;
	memcpy(val, f[3].b, f[3].len);
	*vl = f[3].len;
	memset(rsp, 0, sizeof(rsp));
	return 0;
}

/* Weaver.GetTimeout: 0 = *ms is the remaining throttle time of the slot, 1 = the chip reports FAILED; <0 error */
static inline int weaver_get_timeout(uint32_t slot, uint64_t *ms)
{
	uint8_t req[16] = { 0 }, rsp[REPLY_MAX];
	struct pb_field f[8];
	size_t n, rl = 0;
	int ret;

	n = pb_u32(req, 1, slot);
	ret = weaver_call(M_GET_TIMEOUT, req, n, rsp, &rl);
	if (ret)
		return ret;
	if (pb_parse(rsp, rl, f))
		return -EPROTO;
	*ms = f[2].v;
	return f[1].v ? 1 : 0;
}

static inline int weaver_write(uint32_t slot, const uint8_t *key, size_t kl, const uint8_t *val, size_t vl)
{
	uint8_t req[96] = { 0 }, rsp[REPLY_MAX];
	size_t n, rl = 0;
	int ret;

	n = pb_u32(req, 1, slot);
	n += pb_bytes(req + n, 2, key, kl);
	n += pb_bytes(req + n, 3, val, vl);
	ret = weaver_call(M_WRITE, req, n, rsp, &rl);
	memset(req, 0, sizeof(req));
	return ret;
}
#endif
