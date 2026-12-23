// SPDX-License-Identifier: GPL-3.0-or-later
/*
 * oriole-fde: Wurzel-Verschlüsselung des Pixel 6 wie Android – Daten im UFS-Controller (FMP, dm-inlinecrypt),
 * PIN geschützt durch Weaver im Titan M2. Plan: docs/e/2026-12-19-verschluesselung-plan.md.
 *
 *   oriole-fde format DEV                 stdin: Notfall-Passwort        LUKS2-Kopf (Subsystem oriole-inline), Platz 0
 *   oriole-fde enroll DEV WSLOT           stdin: Zeile 1 vorhandenes Geheimnis (Notfall-Passwort oder PIN),
 *                                                Zeile 2 neue PIN        PIN an Weaver-Platz WSLOT binden
 *   oriole-fde add-keyfile DEV FILE       stdin: vorhandenes Geheimnis   Schlüsselplatz für eine Schlüsseldatei (Test)
 *   oriole-fde open DEV NAME [--keyfile FILE]  stdin: PIN oder Notfall-Passwort
 *   oriole-fde close NAME
 *   oriole-fde status DEV
 *
 * DEV ist die Partition mit dem LUKS2-Kopf; bei einer Teilpartition eines Loop-Geräts (postmarketOS: userdata →
 * loop0p2) legt `open` die Abbildung direkt auf das Gerät hinter dem Loop, sonst erreicht FMP die Daten nicht.
 *
 * Schlüsselkette (nach Androids SyntheticPasswordManager):
 *   t = scrypt(PIN, salt, N=2^11, r=2^3, p=2^1), k = HMAC-SHA256(t, "oriole weaver key")[0..16],
 *   w = Weaver.Read(WSLOT, k) (16 Bytes, der Titan bremst Fehlversuche), p = hex(HMAC-SHA256(t, "oriole luks" ‖ w))
 *   p öffnet einen LUKS2-Platz (pbkdf2, 1000 Runden – p trägt 128 Bit Zufall aus dem Titan).
 *
 * Datenformat: aes-xts-plain64, 4096-Byte-Sektoren, IV in 4096-Byte-Einheiten (iv_large_sectors) – nur so kann
 * dm-inlinecrypt es lesen. `cryptsetup open` würde ohne iv_large_sectors öffnen und Datenmüll liefern: nie benutzen.
 *
 * Exit von open: 0 offen, 2 falsche PIN/falsches Passwort, 3 Wartezeit, 1 Fehler.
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

#define LABEL		"pmOS_root"	/* so findet das postmarketOS-Initramfs die Wurzel */
#define SUBSYSTEM	"oriole-inline"	/* Kennzeichen unseres Formats (iv_large_sectors) */
#define TOKEN_TYPE	"oriole-weaver"
#define VK_SIZE		64	/* AES-256-XTS */
#define SALT_SIZE	16
#define W_SIZE		16
#define SECRET_MAX	512
#define NOTFALL_SLOT	0

static void sauber(void *p, size_t n) { OPENSSL_cleanse(p, n); }

static void meldung(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void meldung(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	fputs("oriole-fde: ", stderr);
	vfprintf(stderr, fmt, ap);
	fputc('\n', stderr);
	va_end(ap);
}

/* eine Zeile von stdin ohne Zeilenende */
static int zeile(char *buf, size_t max)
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

/* ---- Schlüsselkette ---------------------------------------------------- */
struct kette {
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

static void hmac_(const uint8_t t[32], const char *etikett, const uint8_t *extra, size_t el, uint8_t out[32])
{
	uint8_t m[64];
	unsigned int ol = 32;
	size_t l = strlen(etikett);

	memcpy(m, etikett, l);
	if (el)
		memcpy(m + l, extra, el);
	HMAC(EVP_sha256(), t, 32, m, l + el, out, &ol);
	sauber(m, sizeof(m));
}

/* PIN + Weaver → LUKS-Passwort (65 Zeichen mit 0) */
static int pin_zu_passwort(const struct kette *k, const char *pin, char p[65], uint32_t *ms)
{
	uint8_t t[32], wk[32], w[W_SIZE], h[32];
	size_t wl = sizeof(w);
	int ret;

	if (scrypt_(pin, k->salt, t))
		return -EIO;
	hmac_(t, "oriole weaver key", NULL, 0, wk);
	ret = weaver_read(k->wslot, wk, 16, w, &wl, ms);
	if (ret == 0) {
		if (wl != W_SIZE) {
			ret = -EPROTO;
		} else {
			hmac_(t, "oriole luks", w, W_SIZE, h);
			hex(h, 32, p);
		}
	}
	sauber(t, sizeof(t)); sauber(wk, sizeof(wk)); sauber(w, sizeof(w)); sauber(h, sizeof(h));
	return ret;
}

/* Token {"type":"oriole-weaver","keyslots":["N"],"weaver_slot":"S","salt":"HEX","scrypt":"11,3,1"} */
static int kette_lesen(struct crypt_device *cd, struct kette *k)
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

/* ---- Gerät ------------------------------------------------------------- */
static struct crypt_device *laden(const char *dev)
{
	struct crypt_device *cd;
	const char *l;

	if (crypt_init(&cd, dev) < 0) {
		meldung("%s lässt sich nicht öffnen", dev);
		return NULL;
	}
	if (crypt_load(cd, CRYPT_LUKS2, NULL) < 0) {
		meldung("%s hat keinen LUKS2-Kopf", dev);
		crypt_free(cd);
		return NULL;
	}
	l = crypt_get_subsystem(cd);
	if (!l || strcmp(l, SUBSYSTEM)) {
		meldung("%s ist kein oriole-fde-Container (Subsystem „%s“)", dev, l ? l : "");
		crypt_free(cd);
		return NULL;
	}
	return cd;
}

/* Geheimnis (PIN oder Passwort) → Datenträgerschlüssel; 0 ok, 2 falsch, 3 Wartezeit, <0 Fehler */
static int entsperren(struct crypt_device *cd, const char *geheimnis, char *vk, size_t *vkl, int still, uint32_t *warte)
{
	struct kette k;
	char p[65];
	uint32_t ms = 0;
	int ret;

	if (warte)
		*warte = 0;
	if (kette_lesen(cd, &k) == 0) {
		ret = pin_zu_passwort(&k, geheimnis, p, &ms);
		if (ret == 0) {
			ret = crypt_volume_key_get(cd, k.keyslot, vk, vkl, p, 64);
			sauber(p, sizeof(p));
			if (ret >= 0)
				return 0;
			meldung("Weaver passt, aber LUKS-Platz %d nicht (%d)", k.keyslot, ret);
			return -EIO;
		}
		if (ret == 2) {
			if (!still)
				meldung("Wartezeit: noch %u s", (ms + 999) / 1000);
			if (warte)
				*warte = (ms + 999) / 1000;
			return 3;
		}
		if (ret < 0)
			meldung("Titan M2 nicht erreichbar (%s), versuche das Notfall-Passwort", strerror(-ret));
		/* falsche PIN – oder es war das Notfall-Passwort */
		if (ret == 1 && ms && !still)
			meldung("falsch, nächster Versuch in %u s", (ms + 999) / 1000);
	}
	ret = crypt_volume_key_get(cd, NOTFALL_SLOT, vk, vkl, geheimnis, strlen(geheimnis));
	if (ret >= 0)
		return 0;
	if (warte)
		*warte = (ms + 999) / 1000;
	return 2;
}

/* DEV → Gerät hinter einem Loop + Startsektor (512 B); sonst DEV selbst, Start 0 */
static int physisch(const char *dev, char *basis, size_t bl, uint64_t *start)
{
	char pfad[PATH_MAX], name[NAME_MAX];
	const char *n;
	FILE *f;
	unsigned long long s;
	int lp, pp;

	*start = 0;
	snprintf(basis, bl, "%s", dev);
	n = strrchr(dev, '/');
	n = n ? n + 1 : dev;
	if (sscanf(n, "loop%dp%d", &lp, &pp) != 2)
		return 0;
	snprintf(pfad, sizeof(pfad), "/sys/block/loop%d/loop/backing_file", lp);
	f = fopen(pfad, "r");
	if (!f || !fgets(basis, bl, f)) {
		if (f)
			fclose(f);
		return -ENOENT;
	}
	fclose(f);
	basis[strcspn(basis, "\n")] = 0;
	snprintf(pfad, sizeof(pfad), "/sys/block/loop%d/loop/offset", lp);
	f = fopen(pfad, "r");
	if (!f || fscanf(f, "%llu", &s) != 1 || s) {	/* Loop mit Versatz: nicht vorgesehen */
		if (f)
			fclose(f);
		return -EINVAL;
	}
	fclose(f);
	snprintf(name, sizeof(name), "%s", n);
	snprintf(pfad, sizeof(pfad), "/sys/block/loop%d/%s/start", lp, name);
	f = fopen(pfad, "r");
	if (!f || fscanf(f, "%llu", &s) != 1) {
		if (f)
			fclose(f);
		return -ENOENT;
	}
	fclose(f);
	*start = s;
	return 0;
}

/* kann die Platte unter basis AES-256-XTS inline? */
static int inline_moeglich(const char *basis)
{
	char pfad[PATH_MAX], cmd[4096] = "";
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
	if (stat(basis, &st) || !S_ISBLK(st.st_mode))
		return 0;
	/* Partition → ganze Platte: /sys/dev/block/M:m/../queue */
	snprintf(pfad, sizeof(pfad), "/sys/dev/block/%u:%u/../queue/crypto/modes/AES-256-XTS",
		 major(st.st_rdev), minor(st.st_rdev));
	if (access(pfad, R_OK) == 0)
		return 1;
	snprintf(pfad, sizeof(pfad), "/sys/dev/block/%u:%u/queue/crypto/modes/AES-256-XTS",
		 major(st.st_rdev), minor(st.st_rdev));
	return access(pfad, R_OK) == 0;
}

static int dm_anlegen(const char *name, uint64_t len, const char *ziel, const char *params)
{
	struct dm_task *t = dm_task_create(DM_DEVICE_CREATE);
	uint32_t cookie = 0;
	int ok;

	if (!t)
		return -ENOMEM;
	ok = dm_task_set_name(t, name) && dm_task_add_target(t, 0, len, ziel, params) &&
	     dm_task_set_cookie(t, &cookie, 0) && dm_task_run(t);
	dm_task_destroy(t);
	if (cookie)
		dm_udev_wait(cookie);
	return ok ? 0 : -EIO;
}

static int dm_entfernen(const char *name)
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

static int abbilden(struct crypt_device *cd, const char *dev, const char *name, const char *vk)
{
	char basis[PATH_MAX], khex[2 * VK_SIZE + 1], params[PATH_MAX + 512];
	uint64_t start, off = crypt_get_data_offset(cd), groesse;
	int fd, ret, inl;

	if (crypt_get_sector_size(cd) != 4096) {
		meldung("Sektorgröße %d statt 4096", crypt_get_sector_size(cd));
		return -EINVAL;
	}
	ret = physisch(dev, basis, sizeof(basis), &start);
	if (ret)
		return ret;
	fd = open(dev, O_RDONLY | O_CLOEXEC);
	if (fd < 0 || ioctl(fd, BLKGETSIZE64, &groesse)) {
		if (fd >= 0)
			close(fd);
		return -errno;
	}
	close(fd);
	groesse = groesse / 512 - off;
	groesse &= ~7ULL;
	hex((const uint8_t *)vk, VK_SIZE, khex);
	inl = inline_moeglich(basis);
	for (;;) {
		snprintf(params, sizeof(params),
			 "aes-xts-plain64 %s 0 %s %llu 3 allow_discards sector_size:4096 iv_large_sectors",
			 khex, basis, (unsigned long long)(start + off));
		ret = dm_anlegen(name, groesse, inl ? "inlinecrypt" : "crypt", params);
		if (ret == 0 || !inl)
			break;
		meldung("inlinecrypt ging nicht, nehme crypt (Software)");
		inl = 0;
	}
	sauber(khex, sizeof(khex));
	sauber(params, sizeof(params));
	if (!ret)
		meldung("%s offen (%s auf %s ab Sektor %llu)", name, inl ? "FMP" : "Software", basis,
			(unsigned long long)(start + off));
	return ret;
}

/* ---- Befehle ------------------------------------------------------------ */
static int b_format(const char *dev)
{
	struct crypt_device *cd;
	struct crypt_params_luks2 lp = { .sector_size = 4096, .label = LABEL, .subsystem = SUBSYSTEM };
	char pw[SECRET_MAX];
	int ret;

	if (zeile(pw, sizeof(pw)) < 12) {
		meldung("Notfall-Passwort fehlt oder kürzer als 12 Zeichen");
		return 1;
	}
	if (crypt_init(&cd, dev) < 0)
		return 1;
	ret = crypt_format(cd, CRYPT_LUKS2, "aes", "xts-plain64", NULL, NULL, VK_SIZE, &lp);
	if (ret >= 0)
		ret = crypt_keyslot_add_by_volume_key(cd, NOTFALL_SLOT, NULL, 0, pw, strlen(pw));
	sauber(pw, sizeof(pw));
	crypt_free(cd);
	if (ret < 0) {
		meldung("format: %s", strerror(-ret));
		return 1;
	}
	meldung("%s formatiert, Notfall-Passwort in Platz %d", dev, NOTFALL_SLOT);
	return 0;
}

static int b_enroll(const char *dev, uint32_t wslot)
{
	struct crypt_device *cd = laden(dev);
	struct crypt_pbkdf_type pb = { .type = CRYPT_KDF_PBKDF2, .hash = "sha256", .iterations = 1000,
				       .flags = CRYPT_PBKDF_NO_BENCHMARK };
	struct kette alt, neu = { .wslot = wslot };
	char geheim[SECRET_MAX], pin[SECRET_MAX], vk[VK_SIZE], p[65], json[512], sh[2 * SALT_SIZE + 1];
	uint8_t t[32], wk[32], w[W_SIZE], h[32];
	size_t vkl = sizeof(vk);
	int ret, hatte = 0, slot;

	if (!cd)
		return 1;
	if (zeile(geheim, sizeof(geheim)) <= 0 || zeile(pin, sizeof(pin)) < 4) {
		meldung("Eingabe: Zeile 1 vorhandenes Geheimnis, Zeile 2 neue PIN (mindestens 4 Zeichen)");
		return 1;
	}
	ret = entsperren(cd, geheim, vk, &vkl, 0, NULL);
	sauber(geheim, sizeof(geheim));
	if (ret) {
		meldung("vorhandenes Geheimnis passt nicht");
		crypt_free(cd);
		return ret > 0 ? ret : 1;
	}
	hatte = kette_lesen(cd, &alt) == 0;
	if (RAND_bytes(neu.salt, SALT_SIZE) != 1 || RAND_bytes(w, W_SIZE) != 1 || scrypt_(pin, neu.salt, t)) {
		ret = -EIO;
		goto aus;
	}
	hmac_(t, "oriole weaver key", NULL, 0, wk);
	hmac_(t, "oriole luks", w, W_SIZE, h);
	hex(h, 32, p);
	ret = weaver_write(wslot, wk, 16, w, W_SIZE);
	if (ret)
		goto aus;
	crypt_set_pbkdf_type(cd, &pb);
	slot = crypt_keyslot_add_by_volume_key(cd, CRYPT_ANY_SLOT, vk, vkl, p, 64);
	if (slot < 0) {
		ret = slot;
		goto aus;
	}
	/* alter PIN-Platz und Token erst nach dem neuen weg */
	if (hatte) {
		crypt_token_json_set(cd, alt.token, NULL);
		if (alt.keyslot != NOTFALL_SLOT)
			crypt_keyslot_destroy(cd, alt.keyslot);
	}
	hex(neu.salt, SALT_SIZE, sh);
	snprintf(json, sizeof(json),
		 "{\"type\":\"" TOKEN_TYPE "\",\"keyslots\":[\"%d\"],\"weaver_slot\":\"%u\",\"salt\":\"%s\",\"scrypt\":\"11,3,1\"}",
		 slot, wslot, sh);
	ret = crypt_token_json_set(cd, CRYPT_ANY_TOKEN, json);
	if (ret >= 0) {
		meldung("PIN an Weaver-Platz %u gebunden (LUKS-Platz %d)", wslot, slot);
		ret = 0;
	}
aus:
	sauber(pin, sizeof(pin)); sauber(vk, sizeof(vk)); sauber(p, sizeof(p));
	sauber(t, sizeof(t)); sauber(wk, sizeof(wk)); sauber(w, sizeof(w)); sauber(h, sizeof(h));
	crypt_free(cd);
	if (ret < 0)
		meldung("enroll: %s", strerror(-ret));
	return ret ? 1 : 0;
}

static int keyfile_lesen(const char *datei, char *buf, size_t max)
{
	int fd = open(datei, O_RDONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return -errno;
	n = read(fd, buf, max);
	close(fd);
	return n < 32 ? -EINVAL : (int)n;
}

static int b_add_keyfile(const char *dev, const char *datei)
{
	struct crypt_device *cd = laden(dev);
	struct crypt_pbkdf_type pb = { .type = CRYPT_KDF_PBKDF2, .hash = "sha256", .iterations = 1000,
				       .flags = CRYPT_PBKDF_NO_BENCHMARK };
	char geheim[SECRET_MAX], vk[VK_SIZE], kf[256];
	size_t vkl = sizeof(vk);
	int ret, kl;

	if (!cd)
		return 1;
	kl = keyfile_lesen(datei, kf, sizeof(kf));
	if (kl < 0 || zeile(geheim, sizeof(geheim)) <= 0) {
		meldung("Schlüsseldatei (mind. 32 Bytes) oder Geheimnis fehlt");
		crypt_free(cd);
		return 1;
	}
	ret = entsperren(cd, geheim, vk, &vkl, 0, NULL);
	sauber(geheim, sizeof(geheim));
	if (!ret) {
		crypt_set_pbkdf_type(cd, &pb);
		ret = crypt_keyslot_add_by_volume_key(cd, CRYPT_ANY_SLOT, vk, vkl, kf, kl);
		if (ret >= 0)
			meldung("Schlüsseldatei in LUKS-Platz %d", ret);
		ret = ret < 0;
	}
	sauber(vk, sizeof(vk)); sauber(kf, sizeof(kf));
	crypt_free(cd);
	return ret ? 1 : 0;
}

/* Wartezeit des Titan M2 für den Initramfs-Hook (Meldung in unl0kr): Sekunden, 0 = keine */
static void warte_merken(uint32_t s)
{
	FILE *f = fopen("/run/oriole-fde.wait", "w");

	if (f) {
		fprintf(f, "%u\n", s);
		fclose(f);
	}
}

static int b_open(const char *dev, const char *name, const char *keyfile)
{
	struct crypt_device *cd = laden(dev);
	char geheim[SECRET_MAX], vk[VK_SIZE];
	size_t vkl = sizeof(vk);
	uint32_t warte = 0;
	int ret, kl;

	if (!cd)
		return 1;
	if (keyfile) {
		kl = keyfile_lesen(keyfile, geheim, sizeof(geheim));
		ret = kl < 0 ? 2 : (crypt_volume_key_get(cd, CRYPT_ANY_SLOT, vk, &vkl, geheim, kl) < 0 ? 2 : 0);
	} else {
		ret = zeile(geheim, sizeof(geheim)) <= 0 ? 2 : entsperren(cd, geheim, vk, &vkl, 0, &warte);
		if (ret == 2 || ret == 3)
			warte_merken(warte);
	}
	sauber(geheim, sizeof(geheim));
	if (ret == 0 && vkl == VK_SIZE)
		ret = abbilden(cd, dev, name, vk) ? 1 : 0;
	else if (ret == 0)
		ret = 1;
	sauber(vk, sizeof(vk));
	crypt_free(cd);
	return ret;
}

static int b_status(const char *dev)
{
	struct crypt_device *cd = laden(dev);
	char basis[PATH_MAX];
	struct kette k;
	uint64_t start;

	if (!cd)
		return 1;
	printf("Label %s, Subsystem %s, UUID %s, Sektor %d, Daten ab %llu\n", crypt_get_label(cd),
	       crypt_get_subsystem(cd), crypt_get_uuid(cd), crypt_get_sector_size(cd),
	       (unsigned long long)crypt_get_data_offset(cd));
	if (kette_lesen(cd, &k) == 0)
		printf("PIN: Weaver-Platz %u, LUKS-Platz %d\n", k.wslot, k.keyslot);
	else
		printf("PIN: keine\n");
	if (physisch(dev, basis, sizeof(basis), &start) == 0)
		printf("Gerät %s ab Sektor %llu, FMP %s\n", basis, (unsigned long long)start,
		       inline_moeglich(basis) ? "ja" : "nein");
	crypt_free(cd);
	return 0;
}

int main(int argc, char **argv)
{
	crypt_set_log_callback(NULL, NULL, NULL);
	if (argc == 3 && !strcmp(argv[1], "format"))
		return b_format(argv[2]);
	if (argc == 4 && !strcmp(argv[1], "enroll"))
		return b_enroll(argv[2], strtoul(argv[3], NULL, 10));
	if (argc == 4 && !strcmp(argv[1], "add-keyfile"))
		return b_add_keyfile(argv[2], argv[3]);
	if (argc == 4 && !strcmp(argv[1], "open"))
		return b_open(argv[2], argv[3], NULL);
	if (argc == 6 && !strcmp(argv[1], "open") && !strcmp(argv[4], "--keyfile"))
		return b_open(argv[2], argv[3], argv[5]);
	if (argc == 3 && !strcmp(argv[1], "close"))
		return dm_entfernen(argv[2]) ? 1 : 0;
	if (argc == 3 && !strcmp(argv[1], "status"))
		return b_status(argv[2]);
	fprintf(stderr, "Aufruf: oriole-fde format DEV | enroll DEV WSLOT | add-keyfile DEV FILE |"
		" open DEV NAME [--keyfile FILE] | close NAME | status DEV\n");
	return 1;
}
