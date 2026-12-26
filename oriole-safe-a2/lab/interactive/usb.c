// First ACM sends telemetry. Second ACM receives the pinned live image.
#define _GNU_SOURCE 1
#include "diag.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <termios.h>
#include <unistd.h>

#define CFG "/sys/kernel/config"
#define GAD CFG "/usb_gadget/oriole"
#define FUNC GAD "/functions/acm.usb0"
#define UDC "/sys/class/udc"
#define DTROOT "/sys/firmware/devicetree/base"
#define DTUSB DTROOT "/soc@0/usb@11110000"
#define LOCK_FLAGS (MS_NOSUID | MS_NODEV | MS_NOEXEC)
#define MS 1000000ull

struct link_state {
  char id[48], udc[NAME_MAX + 1], tty[64], state[48];
  char info[16384];
  size_t used;
  int host_role;
};
static void detail(struct link_state *u, const char *fmt, ...)
    __attribute__((format(printf, 2, 3)));
static void detail(struct link_state *u, const char *fmt, ...) {
  size_t left = sizeof(u->info) - u->used;
  if (left < 2)
    return;
  va_list ap;
  va_start(ap, fmt);
  int n = vsnprintf(u->info + u->used, left, fmt, ap);
  va_end(ap);
  if (n > 0)
    u->used += (size_t)n >= left ? left - 1 : (size_t)n;
}
// Read a single kernel attribute or a bounded snapshot. Preserve the first
// string of NUL-separated DT compatible properties.
static int attr(const char *path, char *dst, size_t size) {
  dst[0] = 0;
  int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
  if (fd < 0)
    return -1;
  ssize_t n = read(fd, dst, size - 1);
  int err = errno;
  close(fd);
  if (n <= 0) {
    errno = n ? err : ENODATA;
    return -1;
  }
  while (n && (dst[n - 1] == '\n' || dst[n - 1] == '\r'))
    n--;
  dst[n] = 0;
  return 0;
}
static void property(struct link_state *u, const char *path) {
  char data[2048];
  if (attr(path, data, sizeof(data)) < 0)
    detail(u, "ATTR %s unavailable errno=%d\n", path, errno);
  else
    detail(u, "ATTR %s=%s\n", path, data);
}
static int put(const char *path, const char *text) {
  int fd = open(path, O_WRONLY | O_NOFOLLOW | O_CLOEXEC);
  if (fd < 0)
    return -1;
  size_t n = strlen(text);
  ssize_t w = write(fd, text, n);
  int e = errno;
  if (close(fd) < 0 && w == (ssize_t)n)
    return -1;
  if (w == (ssize_t)n)
    return 0;
  errno = w < 0 ? e : EIO;
  return -1;
}
static int fail(struct shared *s, int step) {
  s->l.tx_errors++;
  s->usb_error = errno ? errno : EIO;
  s->usb[step] = FAILED;
  return -1;
}
// PID 1 checks all guards and mounts devtmpfs first. Only this private
// configfs subtree is used. No mass storage or serial console.
static int gadget(struct shared *s, struct link_state *u) {
  if (mount("none", CFG, "configfs", LOCK_FLAGS, NULL) < 0 ||
      mkdir(GAD, 0700) < 0)
    return fail(s, 5);
  s->usb[5] = READY;
  if (put(GAD "/idVendor", "0x1d6b") < 0 ||
      put(GAD "/idProduct", "0x0104") < 0 ||
      mkdir(GAD "/strings/0x409", 0700) < 0 ||
      put(GAD "/strings/0x409/manufacturer", "Oriole Linux lab") < 0 ||
      put(GAD "/strings/0x409/product", "RAM status only") < 0 ||
      mkdir(GAD "/configs/c.1", 0700) < 0 || mkdir(FUNC, 0700) < 0 ||
      symlink(FUNC, GAD "/configs/c.1/acm.usb0") < 0)
    return fail(s, 6);
  char port[32];
  if (attr(FUNC "/port_num", port, sizeof(port)) < 0)
    return fail(s, 6);
  if (!*port || strspn(port, "0123456789") != strlen(port) ||
      strlen(port) > 3) {
    errno = EINVAL;
    return fail(s, 6);
  }
  snprintf(u->tty, sizeof(u->tty), "/dev/ttyGS%s", port);
  if (strcmp(port,"0")) return fail(s,6);
  if (mkdir(GAD "/functions/acm.live",0700)==0 &&
      symlink(GAD "/functions/acm.live", GAD "/configs/c.1/acm.live")==0) {
    s->delivery=1;
    if (mkdir(GAD "/functions/ncm.usb0",0700)==0 &&
        put(GAD "/functions/ncm.usb0/host_addr","02:77:03:00:00:01")==0 &&
        put(GAD "/functions/ncm.usb0/dev_addr","02:77:03:00:00:02")==0)
      (void)symlink(GAD "/functions/ncm.usb0",GAD "/configs/c.1/ncm.usb0");
  }
  s->usb[6] = READY;
  return 0;
}
static int find_udc(struct shared *s, struct link_state *u) {
  DIR *d = opendir(UDC);
  if (!d) {
    s->usb[4] = errno == ENOENT ? WAITING : UNKNOWN;
    return -1;
  }
  unsigned n = 0;
  struct dirent *e;
  errno = 0;
  while ((e = readdir(d))) {
    if (e->d_name[0] == '.')
      continue;
    if (++n > 1)
      break;
    if (strlen(e->d_name) >= sizeof(u->udc)) {
      errno = ENAMETOOLONG;
      break;
    }
    strcpy(u->udc, e->d_name);
  }
  int err = errno;
  closedir(d);
  if (err || n > 1) {
    errno = err ? err : ENOTUNIQ;
    return fail(s, 4);
  }
  s->usb[4] = n ? READY : WAITING;
  return n ? 0 : -1;
}
static int bind_acm(struct shared *s, const struct link_state *u) {
  char name[NAME_MAX + 2];
  if (put(GAD "/UDC", u->udc)<0) {
    unlink(GAD "/configs/c.1/ncm.usb0");
    if(put(GAD "/UDC",u->udc)<0) {
      unlink(GAD "/configs/c.1/acm.live");
      s->delivery=0;
      if(put(GAD "/UDC",u->udc)<0)return fail(s,7);
    }
  }
  if (attr(GAD "/UDC", name, sizeof(name)) < 0)
    return fail(s, 7);
  if (strcmp(name, u->udc)) {
    errno = ENODEV;
    return fail(s, 7);
  }
  s->usb[7] = READY;
  return 0;
}
static void inspect_platform(struct shared *s, struct link_state *u) {
  const char *compat[] = {"google,gs101-dwusb3",
                          "google,gs101-usb31drd-phy",
                          "snps,dwc3",
                          "google,gs101-cmu-hsi0",
                          "google,gs101-pd-hsi0-supplies",
                          "google,gs101-acpm-ipc",
                          "google,gs101-mbox",
                          "samsung,s2mpg10-pmic",
                          "samsung,s2mpg11-pmic",
                          "simple-framebuffer"};
  const char *buses[] = {"/sys/bus/platform/devices", "/sys/bus/i2c/devices"};
  for (unsigned i = 0; i < 2; i++) {
    DIR *d = opendir(buses[i]);
    if (!d) {
      detail(u, "BUS %s errno=%d\n", buses[i], errno);
      continue;
    }
    if (!i)
      for (int k = 1; k <= 3; k++)
        s->usb[k] = WAITING;
    struct dirent *e;
    while ((e = readdir(d))) {
      if (e->d_name[0] == '.')
        continue;
      const char *name = e->d_name;
      // Avoid walking unrelated DT properties several times a second.
      if (i && !strstr(name, "-0025") && !strstr(name, "-0035"))
        continue;
      char path[512], val[128], dest[512], pm[64];
      snprintf(path, sizeof(path), "%s/%s/of_node/compatible", buses[i], name);
      if (attr(path, val, sizeof(val)) < 0)
        continue;
      unsigned k = 0;
      while (k < sizeof(compat) / sizeof(*compat) && strcmp(val, compat[k]))
        k++;
      if (!i && k == sizeof(compat) / sizeof(*compat))
        continue;
      snprintf(path, sizeof(path), "%s/%s/driver", buses[i], name);
      ssize_t n = readlink(path, dest, sizeof(dest) - 1);
      int bound = n > 0 ? READY : (errno == ENOENT ? WAITING : UNKNOWN);
      if (n > 0)
        dest[n] = 0;
      else
        strcpy(dest, "?");
      if (!i && !k)
        s->usb[1] = READY;
      if (!i && (k == 1 || k == 2))
        s->usb[k + 1] = bound;
      snprintf(path, sizeof(path), "%s/%s/power/runtime_status", buses[i],
               name);
      if (attr(path, pm, sizeof(pm)) < 0)
        strcpy(pm, "?");
      detail(u, "BUS %s %s driver=%s pm=%s\n", name, val, dest, pm);
    }
    closedir(d);
  }
}
static void inspect_class(struct link_state *u, const char *cls,
                          const char *key) {
  DIR *d = opendir(cls);
  if (!d) {
    detail(u, "CLASS %s errno=%d\n", cls, errno);
    return;
  }
  struct dirent *e;
  while ((e = readdir(d))) {
    if (e->d_name[0] == '.')
      continue;
    char path[512], data[128];
    snprintf(path, sizeof(path), "%s/%s/%s", cls, e->d_name, key);
    if (attr(path, data, sizeof(data)) < 0)
      strcpy(data, "?");
    if (!strcmp(data, "host") || strstr(data, "[host]") ||
        strstr(data, "[source]") || !strcmp(data, "source"))
      u->host_role = 1;
    detail(u, "CLASS %s=%s\n", path, data);
  }
  closedir(d);
}
static void snapshot(struct shared *s, struct link_state *u) {
  u->used = 0;
  u->host_role = 0;
  inspect_platform(s, u);
  inspect_class(u, "/sys/class/usb_role", "role");
  inspect_class(u, "/sys/class/typec", "data_role");
  inspect_class(u, "/sys/class/typec", "power_role");
  inspect_class(u, "/sys/class/graphics", "name");
  inspect_class(u, "/sys/class/drm", "status");
  const char *paths[] = {"/sys/kernel/debug/devices_deferred",
                         "/proc/cmdline",
                         "/proc/bootconfig",
                         DTROOT "/model",
                         DTROOT "/compatible",
                         DTROOT "/chosen/oriole,first-boot",
                         DTROOT "/chosen/framebuffer-0/status",
                         DTROOT "/chosen/framebuffer-0/format",
                         DTROOT "/soc@0/phy@11100000/status",
                         DTUSB "/status",
                         DTUSB "/usb@0/status",
                         DTUSB "/usb@0/dr_mode",
                         DTUSB "/usb@0/role-switch-default-mode",
                         DTUSB "/usb@0/maximum-speed",
                         GAD "/UDC",
                         FUNC "/port_num"};
  for (unsigned i = 0; i < sizeof(paths) / sizeof(*paths); i++)
    property(u, paths[i]);
}
static int connected(struct shared *s, struct link_state *u) {
  char path[512];
  snprintf(path, sizeof(path), UDC "/%s/state", u->udc);
  if (attr(path, u->state, sizeof(u->state)) < 0) {
    strcpy(u->state, "?");
    s->usb[8] = s->usb[9] = UNKNOWN;
    return 0;
  }
  int configured = !strcmp(u->state, "configured");
  int cable = configured || !strcmp(u->state, "addressed") ||
              !strcmp(u->state, "default") || !strcmp(u->state, "powered") ||
              !strcmp(u->state, "attached");
  s->usb[8] =
      cable ? READY : (!strcmp(u->state, "not-attached") ? WAITING : UNKNOWN);
  s->usb[9] = configured ? READY : (s->usb[8] == UNKNOWN ? UNKNOWN : WAITING);
  return configured;
}
static int raw_output(int fd) {
  struct termios t;
  if (tcgetattr(fd, &t) < 0)
    return -1;
  cfmakeraw(&t);
  t.c_cflag |= CLOCAL;
  return tcsetattr(fd, TCSANOW, &t);
}

// Retry partial writes without blocking the other channels. Status, heartbeat
// and snapshots preempt the next kmsg packet. Repeat the retained log so that
// a late reader can recover offset zero. A write is never a host receipt.
struct stream {
  unsigned windows,offered,fault_sent;
  unsigned sent_heartbeat, offset, part, live_seq;
  uint64_t shot_at,window_at;
  uint64_t replay_at, info_at, total;
  size_t pos, len;
  char data[18432];
};
#include "stats.h"
#include "perf32.h"
#include "wire33.h"
#include "ni039/wire392.h"
// Observation only: kill(pid,0) sends no signal. Unknown errno stays unknown.
static int alive351(int pid){if(pid<=0)return 0;if(!kill(pid,0))return 1;return errno==ESRCH?0:-errno;}
static int snapshot351(char *out,size_t cap,struct shared*s,struct tx33*t,uint64_t now){
  long long status=-1;sample32(UX32 "status",&status,1);
  return snprintf(out,cap,"S351 %llu %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %lld %lld %lld %lld %lld %d %u %u %u %u %lld\n",
    (unsigned long long)(now/1000),alive351(1),s->workers35[0],alive351(s->workers35[0]),
    s->thermal351_pid,alive351(s->thermal351_pid),s->observer351_pid,alive351(s->observer351_pid),
    s->workers35[1],alive351(s->workers35[1]),s->workers35[2],alive351(s->workers35[2]),
    s->workers35[4],alive351(s->workers35[4]),s->workers35[3],alive351(s->workers35[3]),
    (long long)s->heat35[0],(long long)s->policy351[0][23],(long long)s->policy351[1][23],(long long)s->policy351[2][23],
    (long long)s->l.p.jobs,t->next?(int)t->next-1:-1,t->part[0],t->part[1],t->part[2],t->part[3],status);
}
static int pump(struct stream *w, struct shared *s, const struct link_state *u,
                int fd, uint64_t now) {
  if (w->pos == w->len) {
    unsigned count = s->heartbeat, limit = s->kmsg_len;
    if (limit > KMSG_SIZE) {
      errno = EOVERFLOW;
      return -1;
    }
    w->pos = w->len = 0;
    static struct tx33 validation;
    static unsigned trace341;
    int n;
    static uint64_t lastlife351,policyat351[3];
    uint64_t life=s->life351_at;
    int chosen=-1;
    for(int j=0;j<3;j++)if((uint64_t)s->policy351[j][0]>policyat351[j]){chosen=j;break;}
    if((life&&life!=lastlife351)||s->l.reason){
      static int finalreason351;
      if(life!=lastlife351||s->l.reason!=finalreason351){
        lastlife351=life;finalreason351=s->l.reason;
        n=snprintf(w->data,sizeof w->data,"L351 %llu %d %d %d %d %d %d %d %d\n",
          (unsigned long long)(mono_ns()/1000),s->life351_pid,s->life351_status,s->life351_signal,
          s->life351_source,s->l.reason,s->cap351,s->handoff,s->return351_source);
      }else n=0;
    }else n=0;
    if(!n&&chosen>=0){
      int j=chosen;unsigned a=s->seq351[j];int64_t d[32],x[32];
      for(int z=0;z<32;z++)d[z]=s->policy351[j][z];
      for(int z=0;z<32;z++)x[z]=s->policy352[j][z];
      if(!(a&1)&&a==s->seq351[j]){
        n=snprintf(w->data,sizeof w->data,"C351");
        for(int z=0;z<32;z++)n+=snprintf(w->data+n,sizeof w->data-n," %lld",(long long)d[z]);
        w->data[n++]='\n';
        n+=snprintf(w->data+n,sizeof w->data-n,"X036");
        for(int z=0;z<32;z++)n+=snprintf(w->data+n,sizeof w->data-n," %lld",(long long)x[z]);
        w->data[n++]='\n';policyat351[j]=d[0];
      }
    }
    // Best effort only. The emergency path never waits for pump().
    if(!n&&!w->fault_sent&&s->finish.failure){
      w->fault_sent=1;
      n=snprintf(w->data,sizeof w->data,"E392 %d %d %llu\n",
                 s->finish.failure,s->l.reason,(unsigned long long)(now/1000));
    }
    if(!n&&w->offered){
      int pending;
      if(!ioctl(fd,TIOCOUTQ,&pending)&&!pending)s->finish.tx=now/1000;
      return 0;
    }
    if(n>0){ // bounded critical diagnostic record already prepared
    } else if (count > w->sent_heartbeat) {
      w->sent_heartbeat = count;
      uint64_t token = s->frame_token;
      n = snprintf(
          w->data, sizeof(w->data),
          "\nORIOLE HEARTBEAT %s %u\n"
          "ORIOLE RAM ONLY " BUILD_ID " kernel=" KRELEASE
          " compatible=google,gs101-oriole "
          "vendor=match dtbo=" BOARD_ID " ufs=disabled modules=locked\n"
          "ORIOLE STATUS fb_state=%d fb_index=%d fb_driver=%d drm_cards=%d "
          "connectors=%d "
          "fb_errno=%d fb_exit=%d udc=%s state=%s tty=%s usb_errno=%d "
          "queued_bytes=%llu logger_exit=%d kmsg_len=%u kmsg_errno=%d\n"
          "ORIOLE RENDER seq=%u driver=%u minor=%u crc32=%08x\n",
          u->id, count, s->screen, s->fb_index_plus1 - 1, s->fb_driver,
          s->drm_cards, s->kms_connectors, s->screen_error, s->screen_dead,
          u->udc, u->state, u->tty, s->usb_error, (unsigned long long)w->total,
          s->logger_dead, limit, s->kmsg_error, (unsigned)(token >> 40),
          (unsigned)(token >> 36) & 15, (unsigned)(token >> 32) & 15,
          (unsigned)token);
      if (n < 0 || (size_t)n >= sizeof w->data)
        return -1;
      n += snapshot351(w->data+n,sizeof w->data-n,s,&validation,now);
      n += stats(w->data + n, sizeof(w->data) - n, s, count);
      if(n>0&&(size_t)n<sizeof w->data)n+=data32(w->data+n,sizeof(w->data)-n,s);
      unsigned last=s->fault31?s->fault31:s->latest31;
      if(last&&n>0&&(size_t)n+330<sizeof w->data)
        n+=snprintf(w->data+n,sizeof w->data-n,"%s\n",s->events31[last-1].text);
    } else if(s->gpu32==2&&!s->power351&&s->handoff==2&&
              now>=w->window_at&&(w->window_at=now+10*MS,(n=windows392(w))>0)){
      w->window_at=0;
    } else if(s->finish.finalbeat&&w->sent_heartbeat>=s->finish.finalbeat&&
              s->finish.phase==RETURNING392&&s->l.reason==CONFIRM&&
              policyat351[0]==s->finish.batch&&policyat351[1]==s->finish.batch&&
              policyat351[2]==s->finish.batch){
      n=snprintf(w->data,sizeof w->data,"F04 %llu %llu %llu %u %u\n",
       (unsigned long long)s->finish.requested,(unsigned long long)s->finish.batch,
       (unsigned long long)s->finish.committed,w->sent_heartbeat,w->windows);
      w->offered=1;
    } else if(w->live_seq<EVENTS31&&s->events31[w->live_seq].ready){
      n=snprintf(w->data,sizeof w->data,"\n%s\n",s->events31[w->live_seq++].text);
    } else if (s->l.g.log.out!=s->l.g.log.in || s->l.p.log.out!=s->l.p.log.in) {
      struct events02 *q=s->l.g.log.out!=s->l.g.log.in?&s->l.g.log:&s->l.p.log;
      unsigned index=q->out;
      n=snprintf(w->data,sizeof w->data,"NURA DETAIL %s\n",q->line[index%DIAG_LINES]);
      q->out=index+1;
    } else if (trace341<100 && trace341<s->ready341) {
      n=packet33(w->data,30,trace341,s->samples341[trace341],sizeof s->samples341[0]);
      trace341++;
    } else if (s->out35!=s->in35) {
      n=0;
      for(int i=0;i<8&&s->out35!=s->in35;i++){
        unsigned index=s->out35;
        n+=snprintf(w->data+n,sizeof w->data-n,"N32 flight");
        for(int j=0;j<20;j++)
          n+=snprintf(w->data+n,sizeof w->data-n," %lld",(long long)s->ring35[index%192][j]);
        w->data[n++]='\n';
        s->out35=index+1;
      }
    } else if (s->handoff==2 && s->gpu32 &&
               (s->gpu32==2 || access("/newroot/run/nura/ready",F_OK)<0) &&
               (n=send33(&validation,w->data,sizeof w->data,now))>0) {
      // Same partial-write handling as other ACM00 records.
    } else if (s->l.shot != s->l.acked && now >= w->shot_at) {
      struct live *l = &s->l;
      n = snprintf(w->data, sizeof w->data, "\nORIOLE SHOT %u %u %08x ",
                   (unsigned)l->shot, w->part, l->crc);
      if (n < 0 || n > 100)
        return -1;
      const char *hex = "0123456789abcdef";
      for (int i = 0; i < 2000; i++) {
        unsigned c = l->img[w->part * 2000 + i];
        w->data[n++] = hex[c >> 4];
        w->data[n++] = hex[c & 15];
      }
      w->data[n++] = '\n';
      w->shot_at = now + 125 * MS;
      if (++w->part == 36) {
        w->part = 0;
        l->acked = l->shot;
      }
    } else if (now >= w->info_at) {
      n = snprintf(w->data, sizeof(w->data),
                   "ORIOLE SNAPSHOT " BUILD_ID "\n%s\nORIOLE END SNAPSHOT\n",
                   u->info);
      w->info_at = now + 4000 * MS;
    } else {
      if (w->offset == limit && limit && now >= w->replay_at)
        w->offset = 0;
      if (w->offset >= limit)
        return 0;
      unsigned size = limit - w->offset;
      if (size > 4096)
        size = 4096;
      n = snprintf(w->data, sizeof(w->data), "ORIOLE KMSG offset=%u bytes=%u\n",
                   w->offset, size);
      if (n < 0 || (size_t)n + size + 1 >= sizeof(w->data)) {
        errno = EOVERFLOW;
        return -1;
      }
      memcpy(w->data + n, s->kmsg + w->offset, size);
      n += (int)size;
      w->data[n++] = '\n';
      w->offset += size;
      if (w->offset == limit && now >= w->replay_at)
        w->replay_at = now + 30000 * MS;
    }
    if (n < 0 || (size_t)n >= sizeof(w->data)) {
      errno = EOVERFLOW;
      return -1;
    }
    w->len = (size_t)n;
  }
  ssize_t written = write(fd, w->data + w->pos, w->len - w->pos);
  if (written > 0) {
    w->pos += (size_t)written;
    w->total += (uint64_t)written;
    s->l.bytes += written;
    return 1;
  }
  if (written < 0 &&
      (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK))
    return 0;
  if (!written)
    errno = EIO;
  return -1;
}

void usb_worker(struct shared *s) {
  struct link_state u = {0};
  struct stream w = {0};
  int fd = -1, online = 0;
  signal(SIGPIPE, SIG_IGN);
  for (int i = 4; i <= 7; i++)
    s->usb[i] = WAITING;
  s->usb[10] = UNKNOWN; // One-way logging, no host receipt.
  if (attr("/proc/sys/kernel/random/boot_id", u.id, sizeof(u.id)) < 0)
    strcpy(u.id, "unknown");
  snapshot(s, &u);
  int created = gadget(s, &u) == 0;
  if (!created && s->usb[5] == READY)
    (void)mount(NULL, CFG, NULL, LOCK_FLAGS | MS_REMOUNT | MS_RDONLY, NULL);
  uint64_t scan = 0, inspect = 0, open_after = 0;
  for (;;) {
    uint64_t now = mono_ns();
    if (!now || now >= s->deadline_ns)
      break;
    if (now >= inspect) {
      snapshot(s, &u);
      inspect = now + 2000 * MS;
    }
    if (now >= scan) {
      scan = now + 250 * MS;
      if (s->usb[7] != READY && !find_udc(s, &u) && created) {
        if (u.host_role) {
          errno = EPERM;
          fail(s, 7);
        } else if (bind_acm(s, &u) == 0) {
          if (mount(NULL, CFG, NULL, LOCK_FLAGS | MS_REMOUNT | MS_RDONLY,
                    NULL) < 0) {
            s->l.tx_errors++;
            s->usb_error = errno;
          }
          inspect = 0;
        }
      }
      online = !u.host_role && s->usb[7] == READY && connected(s, &u);
      if (!online && fd >= 0) {
        close(fd);
        fd = -1;
      }
    }
    if (online && fd < 0 && now >= open_after) {
      fd = open(u.tty,
                O_RDWR | O_NOCTTY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
      if (fd < 0 || raw_output(fd) < 0) {
        s->l.tx_errors++;
        s->usb_error = errno;
        if (fd >= 0)
          close(fd);
        fd = -1;
        open_after = now + 500 * MS;
      } else
        memset(&w, 0, sizeof(w));
    }
    int sent = 0;
    if (fd >= 0) {
      sent = pump(&w, s, &u, fd, now);
      if (sent < 0) {
        s->l.tx_errors++;
        s->usb_error = errno;
        close(fd);
        fd = -1;
        open_after = now + 500 * MS;
      }
    }
    if (sent <= 0) {
      const struct timespec nap = {0, fd < 0 ? 50000000 : 10000000};
      nanosleep(&nap, NULL);
    }
  }
  if (fd >= 0)
    close(fd);
}
