// Connectivity only. Receive a NUL-terminated kmsg record, including its header.
// Preserve the ephemeral public host key used by host03/session.py. Radio events
// are mapped to constants. In particular "Firmware up" also prints a MAC.
#include <stdio.h>
#include <string.h>
static int record52(char *buf, size_t capacity, int *fault) {
    char *msg = strchr(buf, ';');
    if (!msg || ++msg - buf > 64) return 0;
    size_t head = (size_t)(msg - buf);
    size_t len = strcspn(msg, "\n");
    if (msg[len] != '\n') return 0;
    msg[len+1] = 0;
    const char prefix[] = "NURA_HOSTKEY ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI";
    if (!strncmp(msg, prefix, sizeof prefix-1)) {
        const char *tail = msg + sizeof prefix-1;
        if (len != sizeof prefix-1+43 ||
            strspn(tail,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/") != 43)
            return 0;
        return (int)(head+len+1);
    }
    const char *label = NULL;
    if (!strncmp(msg,"Oops",4) || !strncmp(msg,"Internal error:",15) ||
        strstr(msg,"NULL pointer dereference") || strstr(msg,"Kernel panic") ||
        !strncmp(msg,"WARNING:",8) || !strncmp(msg,"BUG:",4)) {
        label = "Oops: kernel fault (redacted)";
        *fault = 1;
    } else {
        static const char *const keep[] = {"NI03","NI04","NI052 DHD rc=","nura-gles[",
            "thermal thermal_zone","cpufreq: NI","gs101-acpm","panfrost 1c500000.gpu:"};
        for (unsigned i=0; i<sizeof keep/sizeof keep[0]; i++)
            if (!strncmp(msg,keep[i],strlen(keep[i]))) return (int)(head+len+1);
        static const char *const events[][2] = {
            {"NI052 BT firmware 0395 active","NI052 BT patch-active"},
            {"NI052 BT post-reset patch check failed","NI052 BT reset-failed"},
            {"NI052 BT incompatible UART ROM","NI052 BT rom-rejected"},
            {"NI052 BT HCD digest mismatch","NI052 BT hcd-invalid"},
            {"NI052 BT factory HCD unavailable","NI052 BT hcd-absent"},
            {"Firmware up: op_mode=","NI052 WLAN firmware-up"},
            {"IOCTL response timeout","NI052 WLAN ioctl-timeout"},
            {"PCIe Bus Error","NI052 PCIe bus-error"},
            {"Link Training failed","NI052 PCIe link-failed"}
        };
        for (unsigned i=0; i<sizeof events/sizeof events[0]; i++)
            if (strstr(msg, events[i][0])) { label = events[i][1]; break; }
    }
    if (!label || head+strlen(label)+2>capacity) return 0;
    return (int)head + snprintf(msg, capacity-head, "%s\n", label);
}
