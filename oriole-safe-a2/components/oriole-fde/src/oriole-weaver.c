// SPDX-License-Identifier: GPL-3.0-or-later
/*
 * oriole-weaver: Android's Weaver in the Titan M2 via /dev/gsc0 (kernel r327 or later). Debug tool.
 *
 * Same path as Android: libnos_datagram_citadel -> ioctl(GSC_IOC_GSA_NOS_CALL) with
 * app 3 (APP_ID_WEAVER) and the method number as parameter (reverse engineered from
 * nos_app_weaver.so: GetConfig 0, Write 1, Read 2, EraseValue 3, WarmUp 4, GetTimeout 5). Requests and
 * replies are protobuf (AOSP nugget/proto/nugget/app/weaver/weaver.proto),
 * encoded by hand in weaver.h; reply buffer 64 bytes like response_buffer_size.
 *
 *   oriole-weaver config
 *   oriole-weaver read  SLOT KEYHEX          -> value (hex) | wrong-key/throttle MS
 *   oriole-weaver write SLOT KEYHEX VALUEHEX
 *   oriole-weaver erase SLOT                 (EraseValue: key stays, value = 0)
 *   oriole-weaver timeout SLOT               -> remaining throttle time in ms (GetTimeout)
 *
 * The Titan M2 counts a wrong key only once while it is among the last wrong keys it remembers;
 * repeating the same wrong key never leads to a throttle. Test throttling with different keys.
 *
 * Exit: 0 ok, 2 wrong key, 3 throttled, 1 any other error.
 */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "weaver.h"

static int parse_hex(const char *s, uint8_t *out, size_t max)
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

static uint32_t parse_number(const char *s)
{
	char *e;
	unsigned long v = strtoul(s, &e, 10);

	if (*e || v > 0xffffffffUL) {
		fprintf(stderr, "oriole-weaver: not a number: %s\n", s);
		exit(1);
	}
	return v;
}

static int fail(int ret)
{
	fprintf(stderr, "oriole-weaver: %s\n", strerror(-ret));
	return 1;
}

int main(int argc, char **argv)
{
	uint8_t req[128] = { 0 }, rsp[REPLY_MAX], key[DATA_MAX], val[DATA_MAX];
	struct pb_field f[8];
	size_t n = 0, rl = 0;
	int kl, vl, ret, i;

	if (argc == 2 && !strcmp(argv[1], "config")) {
		ret = weaver_call(M_GET_CONFIG, req, 0, rsp, &rl);
		if (ret)
			return fail(ret);
		if (pb_parse(rsp, rl, f))
			return fail(-EPROTO);
		printf("slots %llu key_size %llu value_size %llu\n",
		       (unsigned long long)f[1].v, (unsigned long long)f[2].v,
		       (unsigned long long)f[3].v);
		return 0;
	}
	if (argc == 4 && !strcmp(argv[1], "read")) {
		kl = parse_hex(argv[3], key, sizeof(key));
		if (kl <= 0)
			return fail(-EINVAL);
		n = pb_u32(req, 1, parse_number(argv[2]));
		n += pb_bytes(req + n, 2, key, kl);
		ret = weaver_call(M_READ, req, n, rsp, &rl);
		if (ret)
			return fail(ret);
		if (pb_parse(rsp, rl, f))
			return fail(-EPROTO);
		if (f[1].v == 1) {	/* WRONG_KEY */
			printf("wrong-key %llu\n", (unsigned long long)weaver_throttle_ms(f));
			return 2;
		}
		if (f[1].v == 2) {	/* THROTTLE */
			printf("throttle %llu\n", (unsigned long long)weaver_throttle_ms(f));
			return 3;
		}
		if (f[1].v != 0)
			return fail(-EPROTO);
		for (i = 0; i < (int)f[3].len; i++)
			printf("%02x", f[3].b[i]);
		printf("\n");
		return 0;
	}
	if (argc == 5 && !strcmp(argv[1], "write")) {
		kl = parse_hex(argv[3], key, sizeof(key));
		vl = parse_hex(argv[4], val, sizeof(val));
		if (kl <= 0 || vl <= 0)
			return fail(-EINVAL);
		n = pb_u32(req, 1, parse_number(argv[2]));
		n += pb_bytes(req + n, 2, key, kl);
		n += pb_bytes(req + n, 3, val, vl);
		ret = weaver_call(M_WRITE, req, n, rsp, &rl);
		return ret ? fail(ret) : 0;
	}
	if (argc == 3 && !strcmp(argv[1], "timeout")) {
		uint64_t ms = 0;

		ret = weaver_get_timeout(parse_number(argv[2]), &ms);
		if (ret < 0)
			return fail(ret);
		if (ret)
			return fail(-EIO);
		printf("%llu\n", (unsigned long long)ms);
		return 0;
	}
	if (argc == 3 && !strcmp(argv[1], "erase")) {
		n = pb_u32(req, 1, parse_number(argv[2]));
		ret = weaver_call(M_ERASE_VALUE, req, n, rsp, &rl);
		return ret ? fail(ret) : 0;
	}
	fprintf(stderr, "Usage: oriole-weaver config | read SLOT KEYHEX | write SLOT KEYHEX VALUEHEX | erase SLOT | timeout SLOT\n");
	return 1;
}
