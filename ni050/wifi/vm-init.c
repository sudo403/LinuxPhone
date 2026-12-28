// Только QEMU virt. Тест загрузчика модуля без PCI endpoint и радиоустройства.
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/syscall.h>
#include <unistd.h>

static int match(const char *path, const char *s, int literal)
{
    char b[1024] = {0};
    int f = open(path, O_RDONLY | O_NOFOLLOW);
    if (f < 0) return 0;
    int n = read(f, b, sizeof b - 1);
    close(f);
    return n > 0 && (literal ? !strcmp(b, s) : strstr(b, s) != NULL);
}

static int probe(const char *name)
{
    int f = open(name, O_RDONLY | O_NOFOLLOW);
    if (f < 0) return -errno;
    int rc = syscall(__NR_finit_module, f, "", 0);
    int err = rc ? -errno : 0;
    close(f);
    return err;
}

int main(void)
{
    if (getpid() != 1 || mount("proc", "/proc", "proc", 0, NULL) ||
        mount("sysfs", "/sys", "sysfs", 0, NULL) ||
        !match("/sys/firmware/devicetree/base/compatible", "linux,dummy-virt", 1) ||
        !match("/proc/cmdline", "ni050_module_vm", 0)) return 1;
    int err = probe("/unsigned.ko");
    if (err == -EKEYREJECTED) {
        puts("NI050 VM unsigned rejected");
        err = probe("/signed.ko");
        printf("NI050 VM signed result %d end\n", err);
    } else {
        printf("NI050 VM unexpected unsigned result %d\n", err);
    }
    fflush(stdout);
    reboot(RB_POWER_OFF);
    return 1;
}
