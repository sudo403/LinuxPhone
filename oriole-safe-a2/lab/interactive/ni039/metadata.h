// Only bounded, pre-encoded metadata from the one-shot service, never lab files.
#pragma once
static inline int append39(char *dst, size_t cap) {
  static int index;
  if (index >= 3 || cap < 4000) return 0;
  char path[64], data[3601];
  snprintf(path, sizeof path, "/newroot/run/ni039/%d", index);
  int fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
  if (fd < 0) return 0;
  struct stat st;
  ssize_t n = !fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_uid==65534 ?
                read(fd,data,sizeof data) : -1;
  close(fd);
  if (n <= 0 || n >= (ssize_t)sizeof data || n != st.st_size) return 0;
  data[n] = 0;
  if (strspn(data,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=")!=(size_t)n)
    return 0;
  return snprintf(dst,cap,"N39 meta %d %s\n", index++,data);
}
