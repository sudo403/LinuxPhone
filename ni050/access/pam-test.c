/* Synthetic PAM application. One secret on stdin. No prompt or credential logs. */
#include <security/pam_appl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int answer(int n, const struct pam_message **msg,
                  struct pam_response **out, void *secret)
{
    if (n != 1 || msg[0]->msg_style != PAM_PROMPT_ECHO_OFF) return PAM_CONV_ERR;
    *out = calloc(1, sizeof(**out));
    if (!*out) return PAM_BUF_ERR;
    (*out)->resp = strdup(secret);
    if ((*out)->resp) return PAM_SUCCESS;
    free(*out);
    *out = NULL;
    return PAM_BUF_ERR;
}

int main(int argc, char **argv)
{
    char secret[256];
    if (argc != 2 || !fgets(secret, sizeof secret, stdin)) return 2;
    secret[strcspn(secret, "\n")] = 0;
    struct pam_conv conv = { answer, secret };
    pam_handle_t *p = NULL;
    int rc = pam_start("nura-screen", argv[1], &conv, &p);
    if (rc != PAM_SUCCESS) return 2;
    rc = pam_authenticate(p, PAM_SILENT);
    if (rc == PAM_SUCCESS) rc = pam_acct_mgmt(p, PAM_SILENT);
    explicit_bzero(secret, sizeof secret);
    pam_end(p, rc);
    if (rc == PAM_SUCCESS) return 0;
    return rc == PAM_AUTH_ERR || rc == PAM_PERM_DENIED ? 1 : 2;
}
