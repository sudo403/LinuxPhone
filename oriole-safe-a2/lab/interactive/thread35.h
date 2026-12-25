#pragma once
// Only numeric IDs, CPU tick deltas and the existing process allowlist can
// cross USB. Bounded thread enumeration is restricted to the three leaders.
static void threads35(int64_t *v) {
  static struct ticks341 old[192];
  static int count;
  struct ticks341 cur[192];
  int n = 0;
  for (int a = 32; a < 44; a += 4) {
    long pid = v[a];
    if (!pid)
      continue;
    char path[128], b[640];
    snprintf(path, sizeof path, "/proc/%ld/task", pid);
    DIR *d = opendir(path);
    if (!d)
      continue;
    struct dirent *e;
    while ((e = readdir(d))) {
      long tid = atol(e->d_name);
      if (tid <= 0)
        continue;
      if (n >= 192) {
        v[3] = 1;
        break;
      }
      snprintf(path, sizeof path, "/proc/%ld/task/%ld/stat", pid, tid);
      if (!line341(path, b, sizeof b))
        continue;
      char *p = strrchr(b, ')'), *word = NULL;
      if (!p || p[1] != ' ')
        continue;
      p += 2;
      long long ticks = 0, start = 0;
      for (int j = 3; j <= 22; j++) {
        word = strsep(&p, " ");
        if (!word)
          break;
        if (j == 14 || j == 15)
          ticks += atoll(word);
        if (j == 22)
          start = atoll(word);
      }
      if (!word)
        continue;
      cur[n++] = (struct ticks341){tid, start, ticks};
      for (int j = 0; j < count; j++)
        if (old[j].pid == tid && old[j].start == start) {
          long long diff = ticks - old[j].ticks;
          if (diff > v[52]) {
            memcpy(v + 53, v + 50, 3 * sizeof(*v));
            v[50] = pid;
            v[51] = tid;
            v[52] = diff;
          } else if (diff > v[55]) {
            v[53] = pid;
            v[54] = tid;
            v[55] = diff;
          }
          break;
        }
    }
    closedir(d);
  }
  memcpy(old, cur, n * sizeof *old);
  count = n;
}
