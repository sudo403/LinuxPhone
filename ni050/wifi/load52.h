// SPDX-License-Identifier: GPL-2.0-only
// Dedicated TU, static Bionic init. The caller owns the global module lock.
// No module search path, unbind, reset, insmod retry or force options.
#ifndef NI052_LOAD_H
#define NI052_LOAD_H
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

#define NI52_EP "/sys/bus/pci/devices/0000:01:00.0"
#define NI52_DT "/sys/firmware/devicetree/base"
#define NI52_MOD "/lib/modules/bcmdhd4389.ko"

static int ni52_exact(const char *path, const char *val, size_t size) {
    char buf[32];
    if (size >= sizeof buf) return 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return 0;
    ssize_t n = read(fd, buf, sizeof buf);
    close(fd);
    return n == (ssize_t)size && !memcmp(buf, val, size);
}

#define NI52_TEXT(path, val) ni52_exact(path, val, sizeof(val)-1)
#define NI52_PROP(path, val) ni52_exact(NI52_DT path, val, sizeof(val))
static int ni52_gate(void) {
    if (!NI52_TEXT("/sys/module/module/parameters/sig_enforce", "Y\n") ||
        !NI52_TEXT("/proc/sys/kernel/modules_disabled", "0\n") ||
        !NI52_TEXT("/proc/modules", "")) return -EPERM;
    if (!NI52_PROP("/soc@0/pcie@11920000/status", "disabled") ||
        !NI52_PROP("/soc@0/ufs@14700000/status", "disabled") ||
        !NI52_PROP("/soc@0/phy@14704000/status", "disabled") ||
        !NI52_PROP("/soc@0/pcie@14520000/status", "okay")) return -EXDEV;
    // PCI domain from our exact DTB. Android's domain numbers are different.
    if (!NI52_TEXT(NI52_EP "/vendor", "0x14e4\n") ||
        !NI52_TEXT(NI52_EP "/device", "0x4441\n") ||
        !NI52_TEXT(NI52_EP "/class", "0x028000\n")) return -ENODEV;
    if (access(NI52_EP "/driver", F_OK) == 0 || errno != ENOENT) return -EBUSY;
    if (!NI52_TEXT(NI52_DT "/chosen/plat/stage", "\0\0\0\6") ||
        !NI52_TEXT(NI52_DT "/chosen/plat/major", "\0\0\0\1") ||
        !NI52_TEXT(NI52_DT "/chosen/plat/minor", "\0\0\0\0"))
        return -EINVAL;
    return 0;
}

static int nura_wlan_load(void) {
    int check = ni52_gate();
    if (check) return check;
    int fd = open(NI52_MOD, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return -errno;
    struct stat st;
    int rc = -EINVAL;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode) && !st.st_uid &&
        !(st.st_mode & 0022) && st.st_size > 0 && st.st_size <= 32 * 1024 * 1024) {
        rc = syscall(__NR_finit_module, fd, "dhd_msg_level=0", 0) == 0 ? 0 : -errno;
    }
    close(fd);
    if (rc == 0 && access(NI52_EP "/driver/module", F_OK)) return -ENXIO;
    return rc;
}
#endif
