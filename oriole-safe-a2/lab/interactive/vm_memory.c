// Dedicated QEMU virt measurement, never linked into /init or the RAM kit.
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <unistd.h>
static int read_kib(const char *path, const char *key) {
  FILE *f = fopen(path, "r");
  if (!f)
    return -1;
  char row[256];
  int value = -1;
  while (fgets(row, sizeof row, f))
    if (!strncmp(row, key, strlen(key))) {
      value = atoi(row + strlen(key));
      break;
    }
  fclose(f);
  return value;
}
int main(void) {
  if (getpid() != 1 ||
      mount("sysfs", "/sys", "sysfs",
            MS_RDONLY | MS_NODEV | MS_NOSUID | MS_NOEXEC, NULL))
    return 1;
  char text[40] = {0};
  int fd = open("/sys/firmware/devicetree/base/model", O_RDONLY | O_CLOEXEC);
  if (fd < 0 || read(fd, text, sizeof(text) - 1) <= 0 ||
      strcmp(text, "linux,dummy-virt"))
    return 2;
  close(fd);
  if (umount("/sys"))
    return 3;
  pid_t pid = fork();
  if (pid < 0)
    return 4;
  if (pid) {
    execl("/init", "/init", (char *)NULL);
    return 5;
  }
  for (int sample = 0; sample < 4; sample++) {
    sleep(sample ? 5 : 10);
    DIR *d = opendir("/proc");
    if (!d)
      return 6;
    int count = 0, pss = 0;
    struct dirent *e;
    while ((e = readdir(d))) {
      int id = atoi(e->d_name);
      if (id <= 0 || id == getpid())
        continue;
      char path[128];
      snprintf(path, sizeof path, "/proc/%d/smaps_rollup", id);
      int v = read_kib(path, "Pss:");
      if (v <= 0)
        continue;
      count++;
      pss += v;
    }
    closedir(d);
    int total = read_kib("/proc/meminfo", "MemTotal:");
    int avail = read_kib("/proc/meminfo", "MemAvailable:");
    dprintf(2,
            "NI02-VM-RAM sample=%d users=%d pss_kib=%d total_kib=%d "
            "available_kib=%d used_kib=%d observer_pss_kib=%d\n",
            sample, count, pss, total, avail, total - avail,
            read_kib("/proc/self/smaps_rollup", "Pss:"));
  }
  return 0;
}
