// SPDX-License-Identifier: GPL-3.0-or-later
/*
 * oriole-fde: root encryption of the Pixel 6 like Android - data path in the UFS controller (FMP, dm-inlinecrypt),
 * PIN protected by Weaver in the Titan M2.
 *
 *   oriole-fde format DEV                 stdin: recovery passphrase     LUKS2 header (subsystem oriole-inline), slot 0
 *   oriole-fde enroll DEV WSLOT           stdin: line 1 existing secret (recovery passphrase or PIN),
 *                                                line 2 new PIN           bind a PIN to Weaver slot WSLOT
 *   oriole-fde add-keyfile DEV FILE       stdin: existing secret          key slot for a key file (testing)
 *   oriole-fde open DEV NAME [--keyfile FILE]  stdin: PIN or recovery passphrase
 *
 * A PIN is 4 to 16 digits; other input is only tried as the recovery passphrase and never reaches the Titan.
 *   oriole-fde close NAME
 *   oriole-fde status DEV
 *
 * DEV is the partition with the LUKS2 header; for a partition of a loop device (postmarketOS: userdata ->
 * loop0p2) `open` maps directly onto the device behind the loop, otherwise FMP cannot reach the data.
 *
 * Key chain (after Android's SyntheticPasswordManager):
 *   t = scrypt(PIN, salt, N=2^11, r=2^3, p=2^1), k = HMAC-SHA256(t, "oriole weaver key")[0..16],
 *   w = Weaver.Read(WSLOT, k) (16 bytes, the Titan throttles wrong attempts), p = hex(HMAC-SHA256(t, "oriole luks" || w))
 *   p opens a LUKS2 key slot (pbkdf2, 1000 rounds - p carries 128 bits of randomness from the Titan).
 *
 * Data format: aes-xts-plain64, 4096-byte sectors, IV in 4096-byte units (iv_large_sectors) - only then can
 * dm-inlinecrypt read it. Plain `cryptsetup open` would open it without iv_large_sectors and return garbage: never use it.
 *
 * Exit codes of open: 0 open, 2 wrong PIN/passphrase, 3 throttled, 1 error.
 */
#define _GNU_SOURCE
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <libcryptsetup.h>
#include <libdevmapper.h>
#include <limits.h>
#include <stdarg.h>
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/kdf.h>
#include <openssl/core_names.h>
#include <openssl/crypto.h>
#include <openssl/rand.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <linux/fs.h>
#include <unistd.h>

#include "weaver.h"

#define LABEL		"pmOS_root"	/* this is how the postmarketOS initramfs finds the root */
#define SUBSYSTEM	"oriole-inline"	/* marks our format (iv_large_sectors) */
#define TOKEN_TYPE	"oriole-weaver"
#define VK_SIZE		64	/* AES-256-XTS */
#define SALT_SIZE	16
#define W_SIZE		16
#define SECRET_MAX	512
#define RECOVERY_SLOT	0
#define PIN_MIN		4
#define PIN_MAX		16

static void wipe(void *p, size_t n) { OPENSSL_cleanse(p, n); }

static void msg(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void msg(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	fputs("oriole-fde: ", stderr);
	vfprintf(stderr, fmt, ap);
	fputc('\n', stderr);
	va_end(ap);
}

/* one line from stdin without the line ending */
static int read_line(char *buf, size_t max)
{
	size_t n;

	if (!fgets(buf, max, stdin))
		return -1;
	n = strcspn(buf, "\r\n");
	buf[n] = 0;
	return n;
}

static void hex(const uint8_t *b, size_t n, char *out)
{
	static const char z[] = "0123456789abcdef";
	size_t i;

	for (i = 0; i < n; i++) {
		out[2 * i] = z[b[i] >> 4];
		out[2 * i + 1] = z[b[i] & 15];
	}
	out[2 * n] = 0;
}

static int unhex(const char *s, uint8_t *out, size_t n)
{
	size_t i;

	if (strlen(s) != 2 * n)
		return -1;
	for (i = 0; i < n; i++) {
		unsigned int b;

		if (!isxdigit((unsigned char)s[2 * i]) || !isxdigit((unsigned char)s[2 * i + 1]) ||
		    sscanf(s + 2 * i, "%2x", &b) != 1)
			return -1;
		out[i] = b;
	}
	return 0;
}

/* ---- Key chain ---------------------------------------------------- */
struct key_chain {
	uint32_t wslot;
	uint8_t salt[SALT_SIZE];
	int keyslot;
	int token;
};

static int scrypt_(const char *pin, const uint8_t *salt, uint8_t t[32])
{
	EVP_KDF *kdf = EVP_KDF_fetch(NULL, "SCRYPT", NULL);
	EVP_KDF_CTX *c = kdf ? EVP_KDF_CTX_new(kdf) : NULL;
	uint64_t N = 1 << 11, r = 1 << 3, p = 1 << 1;
	OSSL_PARAM par[] = {
		OSSL_PARAM_construct_octet_string(OSSL_KDF_PARAM_PASSWORD, (void *)pin, strlen(pin)),
		OSSL_PARAM_construct_octet_string(OSSL_KDF_PARAM_SALT, (void *)salt, SALT_SIZE),
		OSSL_PARAM_construct_uint64(OSSL_KDF_PARAM_SCRYPT_N, &N),
		OSSL_PARAM_construct_uint64(OSSL_KDF_PARAM_SCRYPT_R, &r),
		OSSL_PARAM_construct_uint64(OSSL_KDF_PARAM_SCRYPT_P, &p),
		OSSL_PARAM_construct_end(),
	};
	int ok = c && EVP_KDF_derive(c, t, 32, par) > 0;

	EVP_KDF_CTX_free(c);
	EVP_KDF_free(kdf);
	return ok ? 0 : -1;
}

static void hmac_label(const uint8_t t[32], const char *label, const uint8_t *extra, size_t el, uint8_t out[32])
{
	uint8_t m[64];
	unsigned int ol = 32;
	size_t l = strlen(label);

	memcpy(m, label, l);
	if (el)
		memcpy(m + l, extra, el);
	HMAC(EVP_sha256(), t, 32, m, l + el, out, &ol);
	wipe(m, sizeof(m));
}

/* PIN + Weaver -> LUKS passphrase (65 characters incl. NUL) */
static int pin_to_passphrase(const struct key_chain *k, const char *pin, char p[65], uint64_t *ms)
{
	uint8_t t[32], wk[32], w[W_SIZE], h[32];
	size_t wl = sizeof(w);
	int ret;

	if (scrypt_(pin, k->salt, t))
		return -EIO;
	hmac_label(t, "oriole weaver key", NULL, 0, wk);
	ret = weaver_read(k->wslot, wk, 16, w, &wl, ms);
	if (ret == 0) {
		if (wl != W_SIZE) {
			ret = -EPROTO;
		} else {
			hmac_label(t, "oriole luks", w, W_SIZE, h);
			hex(h, 32, p);
		}
	}
	wipe(t, sizeof(t)); wipe(wk, sizeof(wk)); wipe(w, sizeof(w)); wipe(h, sizeof(h));
	return ret;
}

/* Token {"type":"oriole-weaver","keyslots":["N"],"weaver_slot":"S","salt":"HEX","scrypt":"11,3,1"} */
static int read_chain(struct crypt_device *cd, struct key_chain *k)
{
	int i, max = crypt_token_max(CRYPT_LUKS2);
	const char *j;

	for (i = 0; i < max; i++) {
		char salt[2 * SALT_SIZE + 1];
		const char *a;

		if (crypt_token_json_get(cd, i, &j) < 0 || !strstr(j, "\"" TOKEN_TYPE "\""))
			continue;
		a = strstr(j, "\"keyslots\"");
		if (!a || sscanf(strchr(a, '[') ? strchr(a, '[') : "", "[ \"%d\"", &k->keyslot) != 1)
			return -EINVAL;
		a = strstr(j, "\"weaver_slot\"");
		if (!a || sscanf(a, "\"weaver_slot\" : \"%u\"", &k->wslot) != 1)
			if (!a || sscanf(a, "\"weaver_slot\":\"%u\"", &k->wslot) != 1)
				return -EINVAL;
		a = strstr(j, "\"salt\"");
		if (!a || (sscanf(a, "\"salt\" : \"%32[0-9a-f]\"", salt) != 1 &&
			   sscanf(a, "\"salt\":\"%32[0-9a-f]\"", salt) != 1) || unhex(salt, k->salt, SALT_SIZE))
			return -EINVAL;
		k->token = i;
		return 0;
	}
	return -ENOENT;
}

/* ---- Device ------------------------------------------------------------- */
static struct crypt_device *load_header(const char *dev)
{
	struct crypt_device *cd;
	const char *l;

	if (crypt_init(&cd, dev) < 0) {
		msg("cannot open %s", dev);
		return NULL;
	}
	if (crypt_load(cd, CRYPT_LUKS2, NULL) < 0) {
		msg("%s has no LUKS2 header", dev);
		crypt_free(cd);
		return NULL;
	}
	l = crypt_get_subsystem(cd);
	if (!l || strcmp(l, SUBSYSTEM)) {
		msg("%s is not an oriole-fde container (subsystem \"%s\")", dev, l ? l : "");
		crypt_free(cd);
		return NULL;
	}
	return cd;
}

/* A PIN is 4 to 16 digits (like Android's PIN). Anything else can only be the recovery passphrase and is never sent
 * to the Titan: every Weaver read with a wrong key counts as a failed attempt on the PIN slot and lengthens its wait. */
static int looks_like_pin(const char *s)
{
	size_t n = strlen(s);

	if (n < PIN_MIN || n > PIN_MAX)
		return 0;
	for (; *s; s++)
		if (!isdigit((unsigned char)*s))
			return 0;
	return 1;
}

/* throttle time in ms -> whole seconds, rounded up (the longest wait of the Titan M2 is about 9 years) */
static uint32_t wait_seconds(uint64_t ms)
{
	uint64_t s = ms / 1000 + (ms % 1000 != 0);

	return s > UINT32_MAX ? UINT32_MAX : (uint32_t)s;
}

/* secret (PIN or passphrase) -> volume key; 0 ok, 2 wrong, 3 throttled, <0 error */
static int unlock(struct crypt_device *cd, const char *secret, char *vk, size_t *vkl, int quiet, uint32_t *wait_s)
{
	struct key_chain k;
	char p[65];
	uint64_t ms = 0;
	int ret;

	if (wait_s)
		*wait_s = 0;
	if (looks_like_pin(secret) && read_chain(cd, &k) == 0) {
		ret = pin_to_passphrase(&k, secret, p, &ms);
		if (ret == 0) {
			ret = crypt_volume_key_get(cd, k.keyslot, vk, vkl, p, 64);
			wipe(p, sizeof(p));
			if (ret >= 0)
				return 0;
			msg("Weaver matches, but LUKS slot %d does not (%d)", k.keyslot, ret);
			return -EIO;
		}
		if (ret == 2) {
			if (!quiet)
				msg("throttled: %u s left", wait_seconds(ms));
			if (wait_s)
				*wait_s = wait_seconds(ms);
			return 3;
		}
		if (ret < 0)
			msg("Titan M2 not reachable (%s), trying the recovery passphrase", strerror(-ret));
		/* wrong PIN - or it was the recovery passphrase */
		if (ret == 1 && ms && !quiet)
			msg("wrong, next attempt in %u s", wait_seconds(ms));
	}
	ret = crypt_volume_key_get(cd, RECOVERY_SLOT, vk, vkl, secret, strlen(secret));
	if (ret >= 0)
		return 0;
	if (wait_s)
		*wait_s = wait_seconds(ms);
	return 2;
}

/* DEV -> device behind a loop + start sector (512 B); otherwise DEV itself, start 0 */
static int backing_device(const char *dev, char *base, size_t bl, uint64_t *start)
{
	char path[PATH_MAX], name[NAME_MAX];
	const char *n;
	FILE *f;
	unsigned long long s;
	int lp, pp;

	*start = 0;
	snprintf(base, bl, "%s", dev);
	n = strrchr(dev, '/');
	n = n ? n + 1 : dev;
	if (sscanf(n, "loop%dp%d", &lp, &pp) != 2)
		return 0;
	snprintf(path, sizeof(path), "/sys/block/loop%d/loop/backing_file", lp);
	f = fopen(path, "r");
	if (!f || !fgets(base, bl, f)) {
		if (f)
			fclose(f);
		return -ENOENT;
	}
	fclose(f);
	base[strcspn(base, "\n")] = 0;
	snprintf(path, sizeof(path), "/sys/block/loop%d/loop/offset", lp);
	f = fopen(path, "r");
	if (!f || fscanf(f, "%llu", &s) != 1 || s) {	/* loop with offset: not supported */
		if (f)
			fclose(f);
		return -EINVAL;
	}
	fclose(f);
	snprintf(name, sizeof(name), "%s", n);
	snprintf(path, sizeof(path), "/sys/block/loop%d/%s/start", lp, name);
	f = fopen(path, "r");
	if (!f || fscanf(f, "%llu", &s) != 1) {
		if (f)
			fclose(f);
		return -ENOENT;
	}
	fclose(f);
	*start = s;
	return 0;
}

/* can the disk under base do AES-256-XTS inline? */
static int inline_supported(const char *base)
{
	char path[PATH_MAX], cmd[4096] = "";
	struct stat st;
	FILE *f;

	f = fopen("/proc/cmdline", "r");
	if (f) {
		if (fgets(cmd, sizeof(cmd), f) && strstr(cmd, "oriole_fde.inline=0")) {
			fclose(f);
			return 0;
		}
		fclose(f);
	}
	if (stat(base, &st) || !S_ISBLK(st.st_mode))
		return 0;
	/* partition -> whole disk: /sys/dev/block/M:m/../queue */
	snprintf(path, sizeof(path), "/sys/dev/block/%u:%u/../queue/crypto/modes/AES-256-XTS",
		 major(st.st_rdev), minor(st.st_rdev));
	if (access(path, R_OK) == 0)
		return 1;
	snprintf(path, sizeof(path), "/sys/dev/block/%u:%u/queue/crypto/modes/AES-256-XTS",
		 major(st.st_rdev), minor(st.st_rdev));
	return access(path, R_OK) == 0;
}

static int dm_create(const char *name, uint64_t len, const char *target, const char *params)
{
	struct dm_task *t = dm_task_create(DM_DEVICE_CREATE);
	uint32_t cookie = 0;
	int ok;

	if (!t)
		return -ENOMEM;
	ok = dm_task_set_name(t, name) && dm_task_add_target(t, 0, len, target, params) &&
	     dm_task_set_cookie(t, &cookie, 0) && dm_task_run(t);
	dm_task_destroy(t);
	if (cookie)
		dm_udev_wait(cookie);
	return ok ? 0 : -EIO;
}

static int dm_remove(const char *name)
{
	struct dm_task *t = dm_task_create(DM_DEVICE_REMOVE);
	uint32_t cookie = 0;
	int ok;

	if (!t)
		return -ENOMEM;
	ok = dm_task_set_name(t, name) && dm_task_set_cookie(t, &cookie, 0) && dm_task_run(t);
	dm_task_destroy(t);
	if (cookie)
		dm_udev_wait(cookie);
	return ok ? 0 : -EIO;
}

static int map_device(struct crypt_device *cd, const char *dev, const char *name, const char *vk)
{
	char base[PATH_MAX], khex[2 * VK_SIZE + 1], params[PATH_MAX + 512];
	uint64_t start, off = crypt_get_data_offset(cd), size_sectors;
	int fd, ret, inl;

	if (crypt_get_sector_size(cd) != 4096) {
		msg("sector size %d instead of 4096", crypt_get_sector_size(cd));
		return -EINVAL;
	}
	ret = backing_device(dev, base, sizeof(base), &start);
	if (ret)
		return ret;
	fd = open(dev, O_RDONLY | O_CLOEXEC);
	if (fd < 0 || ioctl(fd, BLKGETSIZE64, &size_sectors)) {
		if (fd >= 0)
			close(fd);
		return -errno;
	}
	close(fd);
	size_sectors = size_sectors / 512 - off;
	size_sectors &= ~7ULL;
	hex((const uint8_t *)vk, VK_SIZE, khex);
	inl = inline_supported(base);
	for (;;) {
		snprintf(params, sizeof(params),
			 "aes-xts-plain64 %s 0 %s %llu 3 allow_discards sector_size:4096 iv_large_sectors",
			 khex, base, (unsigned long long)(start + off));
		ret = dm_create(name, size_sectors, inl ? "inlinecrypt" : "crypt", params);
		if (ret == 0 || !inl)
			break;
		msg("inlinecrypt failed, using crypt (software)");
		inl = 0;
	}
	wipe(khex, sizeof(khex));
	wipe(params, sizeof(params));
	if (!ret)
		msg("%s open (%s on %s from sector %llu)", name, inl ? "FMP" : "software", base,
			(unsigned long long)(start + off));
	return ret;
}

/* ---- Commands ------------------------------------------------------------ */
static int cmd_format(const char *dev)
{
	struct crypt_device *cd;
	struct crypt_params_luks2 lp = { .sector_size = 4096, .label = LABEL, .subsystem = SUBSYSTEM };
	char pw[SECRET_MAX];
	int ret;

	if (read_line(pw, sizeof(pw)) < 12) {
		msg("recovery passphrase missing or shorter than 12 characters");
		return 1;
	}
	if (crypt_init(&cd, dev) < 0)
		return 1;
	ret = crypt_format(cd, CRYPT_LUKS2, "aes", "xts-plain64", NULL, NULL, VK_SIZE, &lp);
	if (ret >= 0)
		ret = crypt_keyslot_add_by_volume_key(cd, RECOVERY_SLOT, NULL, 0, pw, strlen(pw));
	wipe(pw, sizeof(pw));
	crypt_free(cd);
	if (ret < 0) {
		msg("format: %s", strerror(-ret));
		return 1;
	}
	msg("%s formatted, recovery passphrase in slot %d", dev, RECOVERY_SLOT);
	return 0;
}

static int cmd_enroll(const char *dev, uint32_t wslot)
{
	struct crypt_device *cd = load_header(dev);
	struct crypt_pbkdf_type pb = { .type = CRYPT_KDF_PBKDF2, .hash = "sha256", .iterations = 1000,
				       .flags = CRYPT_PBKDF_NO_BENCHMARK };
	struct key_chain old, fresh = { .wslot = wslot };
	char secret[SECRET_MAX], pin[SECRET_MAX], vk[VK_SIZE], p[65], json[512], sh[2 * SALT_SIZE + 1];
	uint8_t t[32], wk[32], w[W_SIZE], h[32];
	size_t vkl = sizeof(vk);
	int ret, had_old = 0, slot;

	if (!cd)
		return 1;
	if (read_line(secret, sizeof(secret)) <= 0 || read_line(pin, sizeof(pin)) <= 0 || !looks_like_pin(pin)) {
		msg("input: line 1 existing secret, line 2 new PIN (%d to %d digits)", PIN_MIN, PIN_MAX);
		return 1;
	}
	ret = unlock(cd, secret, vk, &vkl, 0, NULL);
	wipe(secret, sizeof(secret));
	if (ret) {
		msg("existing secret does not match");
		crypt_free(cd);
		return ret > 0 ? ret : 1;
	}
	had_old = read_chain(cd, &old) == 0;
	if (RAND_bytes(fresh.salt, SALT_SIZE) != 1 || RAND_bytes(w, W_SIZE) != 1 || scrypt_(pin, fresh.salt, t)) {
		ret = -EIO;
		goto out;
	}
	hmac_label(t, "oriole weaver key", NULL, 0, wk);
	hmac_label(t, "oriole luks", w, W_SIZE, h);
	hex(h, 32, p);
	ret = weaver_write(wslot, wk, 16, w, W_SIZE);
	if (ret)
		goto out;
	crypt_set_pbkdf_type(cd, &pb);
	slot = crypt_keyslot_add_by_volume_key(cd, CRYPT_ANY_SLOT, vk, vkl, p, 64);
	if (slot < 0) {
		ret = slot;
		goto out;
	}
	/* old PIN slot and token are removed only after the new one is in place */
	if (had_old) {
		crypt_token_json_set(cd, old.token, NULL);
		if (old.keyslot != RECOVERY_SLOT)
			crypt_keyslot_destroy(cd, old.keyslot);
	}
	hex(fresh.salt, SALT_SIZE, sh);
	snprintf(json, sizeof(json),
		 "{\"type\":\"" TOKEN_TYPE "\",\"keyslots\":[\"%d\"],\"weaver_slot\":\"%u\",\"salt\":\"%s\",\"scrypt\":\"11,3,1\"}",
		 slot, wslot, sh);
	ret = crypt_token_json_set(cd, CRYPT_ANY_TOKEN, json);
	if (ret >= 0) {
		msg("PIN bound to Weaver slot %u (LUKS slot %d)", wslot, slot);
		ret = 0;
	}
out:
	wipe(pin, sizeof(pin)); wipe(vk, sizeof(vk)); wipe(p, sizeof(p));
	wipe(t, sizeof(t)); wipe(wk, sizeof(wk)); wipe(w, sizeof(w)); wipe(h, sizeof(h));
	crypt_free(cd);
	if (ret < 0)
		msg("enroll: %s", strerror(-ret));
	return ret ? 1 : 0;
}

static int read_keyfile(const char *file, char *buf, size_t max)
{
	int fd = open(file, O_RDONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return -errno;
	n = read(fd, buf, max);
	close(fd);
	return n < 32 ? -EINVAL : (int)n;
}

static int cmd_add_keyfile(const char *dev, const char *file)
{
	struct crypt_device *cd = load_header(dev);
	struct crypt_pbkdf_type pb = { .type = CRYPT_KDF_PBKDF2, .hash = "sha256", .iterations = 1000,
				       .flags = CRYPT_PBKDF_NO_BENCHMARK };
	char secret[SECRET_MAX], vk[VK_SIZE], kf[256];
	size_t vkl = sizeof(vk);
	int ret, kl;

	if (!cd)
		return 1;
	kl = read_keyfile(file, kf, sizeof(kf));
	if (kl < 0 || read_line(secret, sizeof(secret)) <= 0) {
		msg("key file (at least 32 bytes) or secret missing");
		crypt_free(cd);
		return 1;
	}
	ret = unlock(cd, secret, vk, &vkl, 0, NULL);
	wipe(secret, sizeof(secret));
	if (!ret) {
		crypt_set_pbkdf_type(cd, &pb);
		ret = crypt_keyslot_add_by_volume_key(cd, CRYPT_ANY_SLOT, vk, vkl, kf, kl);
		if (ret >= 0)
			msg("key file in LUKS slot %d", ret);
		ret = ret < 0;
	}
	wipe(vk, sizeof(vk)); wipe(kf, sizeof(kf));
	crypt_free(cd);
	return ret ? 1 : 0;
}

/* Titan M2 throttle time for the initramfs hook (message in unl0kr): seconds, 0 = none */
static void store_wait(uint32_t s)
{
	FILE *f = fopen("/run/oriole-fde.wait", "w");

	if (f) {
		fprintf(f, "%u\n", s);
		fclose(f);
	}
}

static int cmd_open(const char *dev, const char *name, const char *keyfile)
{
	struct crypt_device *cd = load_header(dev);
	char secret[SECRET_MAX], vk[VK_SIZE];
	size_t vkl = sizeof(vk);
	uint32_t wait_s = 0;
	int ret, kl;

	if (!cd)
		return 1;
	if (keyfile) {
		kl = read_keyfile(keyfile, secret, sizeof(secret));
		ret = kl < 0 ? 2 : (crypt_volume_key_get(cd, CRYPT_ANY_SLOT, vk, &vkl, secret, kl) < 0 ? 2 : 0);
	} else {
		ret = read_line(secret, sizeof(secret)) <= 0 ? 2 : unlock(cd, secret, vk, &vkl, 0, &wait_s);
		if (ret == 2 || ret == 3)
			store_wait(wait_s);
	}
	wipe(secret, sizeof(secret));
	if (ret == 0 && vkl == VK_SIZE)
		ret = map_device(cd, dev, name, vk) ? 1 : 0;
	else if (ret == 0)
		ret = 1;
	wipe(vk, sizeof(vk));
	crypt_free(cd);
	return ret;
}

static int cmd_status(const char *dev)
{
	struct crypt_device *cd = load_header(dev);
	char base[PATH_MAX];
	struct key_chain k;
	uint64_t start;

	if (!cd)
		return 1;
	printf("Label %s, Subsystem %s, UUID %s, sector %d, data from %llu\n", crypt_get_label(cd),
	       crypt_get_subsystem(cd), crypt_get_uuid(cd), crypt_get_sector_size(cd),
	       (unsigned long long)crypt_get_data_offset(cd));
	if (read_chain(cd, &k) == 0)
		printf("PIN: Weaver slot %u, LUKS slot %d\n", k.wslot, k.keyslot);
	else
		printf("PIN: none\n");
	if (backing_device(dev, base, sizeof(base), &start) == 0)
		printf("Device %s from sector %llu, FMP %s\n", base, (unsigned long long)start,
		       inline_supported(base) ? "yes" : "no");
	crypt_free(cd);
	return 0;
}

int main(int argc, char **argv)
{
	crypt_set_log_callback(NULL, NULL, NULL);
	if (argc == 3 && !strcmp(argv[1], "format"))
		return cmd_format(argv[2]);
	if (argc == 4 && !strcmp(argv[1], "enroll"))
		return cmd_enroll(argv[2], strtoul(argv[3], NULL, 10));
	if (argc == 4 && !strcmp(argv[1], "add-keyfile"))
		return cmd_add_keyfile(argv[2], argv[3]);
	if (argc == 4 && !strcmp(argv[1], "open"))
		return cmd_open(argv[2], argv[3], NULL);
	if (argc == 6 && !strcmp(argv[1], "open") && !strcmp(argv[4], "--keyfile"))
		return cmd_open(argv[2], argv[3], argv[5]);
	if (argc == 3 && !strcmp(argv[1], "close"))
		return dm_remove(argv[2]) ? 1 : 0;
	if (argc == 3 && !strcmp(argv[1], "status"))
		return cmd_status(argv[2]);
	fprintf(stderr, "Usage: oriole-fde format DEV | enroll DEV WSLOT | add-keyfile DEV FILE |"
		" open DEV NAME [--keyfile FILE] | close NAME | status DEV\n");
	return 1;
}
