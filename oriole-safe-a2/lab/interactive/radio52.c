// Bounded one-shot loader before modules_disabled. Never enable forced loads.
#include "load52.h"
#include <sys/wait.h>
#include <signal.h>
#include <stdio.h>
static int result52 = -EIO;

void radio52(void) {
    pid_t child = fork();
    if (!child) {
        int rc = nura_wlan_load();
        _exit(rc < -255 ? EIO : -rc);
    }
    if (child < 0) { result52 = -errno; return; }
    for (unsigned i = 0; i < 240; ++i) {
        int status;
        if (waitpid(child, &status, WNOHANG) == child) {
            if (WIFEXITED(status)) result52 = -WEXITSTATUS(status);
            return;
        }
        usleep(50000);
    }
    kill(child, SIGKILL);
    result52 = -ETIMEDOUT;
}

void radio52_report(void) {
    int fd = open("/dev/kmsg", O_WRONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (fd >= 0) {
        dprintf(fd, "<6>NI052 DHD rc=%d\n", result52);
        close(fd);
    }
}
