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

int main(int argc, char **argv)
{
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
