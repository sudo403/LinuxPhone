/* Detached signature for the initramfs-pinned VM update descriptor. */
#include <openssl/evp.h>
#include <stdio.h>
#include <string.h>

static int exact(const char *name, unsigned char *bytes, size_t size)
{
    FILE *fp = fopen(name, "rb");
    if (!fp) return 0;
    int ok = fread(bytes, 1, size, fp) == size && fgetc(fp) == EOF && !ferror(fp);
    return fclose(fp) == 0 && ok;
}

/* Use the initrd's existing libcrypto for full-size system images.
 * No file is executed. The expected digest comes from the host catalogue.
 */
static int digest_file(const char *path)
{
    static unsigned char buffer[128 * 1024];
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int len = 0;
    FILE *fp = fopen(path, "rb");
    if (!fp) return 1;
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    int ok = ctx && EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) == 1;
    size_t n;
    while (ok && (n = fread(buffer, 1, sizeof buffer, fp)) != 0)
        ok = EVP_DigestUpdate(ctx, buffer, n) == 1;
    ok = ok && feof(fp) && !ferror(fp) &&
         EVP_DigestFinal_ex(ctx, digest, &len) == 1 && len == 32;
    EVP_MD_CTX_free(ctx);
    if (fclose(fp) || !ok) return 1;
    for (unsigned int i = 0; i < len; ++i)
        printf("%02x", (unsigned int)digest[i]);
    return puts("") == EOF;
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "--sha256"))
        return digest_file(argv[2]);
    unsigned char pub[32], sig[64];
    if (argc != 2 || !exact("/trusted.pub", pub, sizeof pub) ||
        !exact("/disk/installed/nura_2.sig", sig, sizeof sig)) return 2;

    EVP_PKEY *key = EVP_PKEY_new_raw_public_key_ex(NULL, "ED25519", NULL, pub, sizeof pub);
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    int ok = key && ctx &&
        EVP_DigestVerifyInit(ctx, NULL, NULL, NULL, key) == 1 &&
        EVP_DigestVerify(ctx, sig, sizeof sig, (const unsigned char *)argv[1], strlen(argv[1])) == 1;
    EVP_MD_CTX_free(ctx);
    EVP_PKEY_free(key);
    return !ok;
}
