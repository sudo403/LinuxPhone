#include "ni04/limits.h"
// GUI worker owns the helper. PID 1 and input/sensor workers never await EGL.
#include "emit.h"
#include "gpu_ipc.h"
#include <grp.h>
#include <linux/futex.h>
#include <linux/memfd.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
static struct {
  struct ipc02 *p;
  pid_t pid;
  int cmd, app, stopping, got, shown, logged, ready;
  uint64_t deadline;
  uint32_t preview[PX];
} lab;
static int permitted(struct live *l, int cmd) {
  if (l->limited || l->reason || l->g.fault || l->battery <= 20 ||
      l->temp == NA || l->temp >= NI04_BAT_GRAPHICS || l->peak == NA || l->peak >= NI04_GRAPHICS ||
      l->avail < 524288 || mono_ns() > l->sensors + 3 * SEC)
    return 0;
  if (cmd == RUN_CPU)
    return 1;
  return l->gpu && l->node >= 128 && l->node <= 135 && l->p.jobs >= 0 &&
         (cmd == CHECK_G78 || (l->g.verified && l->g.mode));
}
static const char *blocked03(struct live*l) {
 if(l->reason||l->limited||mono_ns()>l->sensors+3*SEC)return "Датчики";
 if(l->g.fault)return "Сбой GPU";
 if(l->temp==NA||l->peak==NA||l->temp>=NI04_BAT_GRAPHICS||l->peak>=NI04_GRAPHICS)return "Нагрев";
 if(l->battery<=20)return "Заряд";
 if(l->avail<524288)return "Память";
 if(!l->gpu||l->node<128||l->node>135||l->p.jobs<0)return "Panfrost";
 if(!l->g.verified)return "Проверить GPU";
 if(!l->g.mode)return "Режим SOFTWARE";
 return "Экран";
}
static void launch(struct live *l, int cmd) {
  struct graphics02 *g = &l->g;
  if (lab.pid)
    return;
  if (!permitted(l, cmd) || (cmd == PLAY_GLES && u.dim)) {
    g->state = 3;
    emit02(&g->log,"GPU denied cmd=%d reason=%s",cmd,blocked03(l));
    if(cmd==CHECK_G78)g->verified=0;
    return;
  }
  int m = syscall(__NR_memfd_create, "nura-preview", MFD_CLOEXEC), fd = -1;
  if (m < 0 || ftruncate(m, sizeof(struct ipc02)))
    goto err;
  if (cmd != RUN_CPU) {
    char path[64];
    int node = l->node;
    if (node < 128 || node > 135)
      goto err;
    snprintf(path, sizeof path, "/dev/dri/renderD%d", node);
    fd = char_dev(path, 226, node, O_RDWR);
    if (fd < 0)
      goto err;
  }
  struct ipc02 *p =
      mmap(NULL, sizeof *p, PROT_READ | PROT_WRITE, MAP_SHARED, m, 0);
  if (p == MAP_FAILED)
    goto err;
  if (cmd == PLAY_GLES)
    memcpy(p->ui.atlas, atlas, ATLAS_BYTES);
  p->magic = LAB_MAGIC;
  p->command = cmd;
  p->node = l->node;
  p->target = g->target == 60 ? 60 : 30;
  pid_t owner = getpid(), pid = fork();
  if (pid == 0) {
    int a = fcntl(m, F_DUPFD_CLOEXEC, 10),
        b = fd < 0 ? -1 : fcntl(fd, F_DUPFD_CLOEXEC, 10);
    if (a < 0 || dup2(a, 3) < 0 || (fd >= 0 && (b < 0 || dup2(b, 4) < 0)))
      _exit(103);
    if (fd < 0)
      close(4);
    close(0);
    close(1);
    close(2);
    if (setgroups(0, NULL) || setgid(65534) || setuid(65534) ||
        prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != owner)
      _exit(104);
    char *const argv[] = {"/bin/nura-graphics", NULL};
    char *const env[] = {"MESA_SHADER_CACHE_DISABLE=true", "HOME=/nonexistent",
                         "XDG_CACHE_HOME=/nonexistent", "EGL_PLATFORM=gbm",
                         NULL};
    execve(argv[0], argv, env);
    _exit(105);
  }
  if (pid < 0) {
    munmap(p, sizeof *p);
    goto err;
  }
  lab.pid = pid;
  lab.p = p;
  lab.cmd = cmd;
  lab.app = u.app;
  lab.ready = lab.stopping = lab.shown = lab.got = lab.logged = 0;
  lab.deadline = mono_ns() + ((cmd == CHECK_G78) ? 10 : 18) * SEC;
  if (cmd == CHECK_G78)
    g->verified = 0; // preserve requested mode, block execution until verified
  g->state = 1;
  g->bench = cmd == RUN_CPU ? 1 : cmd == RUN_GLES ? 2 : 0;
  emit02(&g->log, "GPU begin cmd=%d target=%u", cmd, p->target);
  close(m);
  if (fd >= 0)
    close(fd);
  return;
err:
  if (cmd != RUN_CPU)
    g->verified = g->mode = 0;
  emit02(&g->log, "GPU spawn errno=%d", errno);
  g->state = 3;
  if (m >= 0)
    close(m);
  if (fd >= 0)
    close(fd);
}
static void cancel02(void) {
  if (lab.pid > 0 && !lab.stopping) {
    lab.stopping = 1;
    lab.p->stop = 1;
    lab.deadline = mono_ns() + 300000000;
  }
}
static void collect02(struct live *l, uint64_t now) {
  struct graphics02 *g = &l->g;
  if (g->fault) {
    g->verified = g->backend = g->mode = 0;
  }
  if (!lab.pid)
    return;
  if ((lab.cmd != PLAY_GLES && lab.app != u.app) || !permitted(l, lab.cmd))
    cancel02();
  if (now >= lab.deadline && !lab.ready) {
    kill(lab.pid, SIGKILL);
    if (!lab.stopping)
      lab.stopping = 2;
    g->backend = 0;
    g->state = 3;
    g->mode = g->verified = g->bench = 0;
  }
  struct ipc02 *p = lab.p;
  int status = 0;
  if (!lab.ready) {
    pid_t r = waitpid(lab.pid, &status, WNOHANG);
    if (r < 0 && errno != EINTR)
      lab.ready = 3;
    if (r == lab.pid)
      lab.ready = WIFEXITED(status) && WEXITSTATUS(status) == 2   ? 2
                  : WIFEXITED(status) && WEXITSTATUS(status) == 4 ? 4
                                                                  : 3;
  }
  while (lab.logged < 48 && (unsigned)lab.logged < p->messages) {
    emit02(&g->log, "GPU %.779s", p->log[lab.logged]);
    lab.logged++;
  }
  if (p->published != p->consumed) {
    memcpy(lab.preview, p->pixels, sizeof lab.preview);
    p->consumed = p->published;
    lab.got = 1;
  }
  if (p->cores > 0 && p->cores <= 64)
    g->cores = p->cores;
  if (!lab.ready)
    return;
  int result = lab.stopping == 1 ? 5 : lab.stopping || g->fault ? 3 : lab.ready;
  if (result == 2 && !lab.shown && now < lab.deadline)
    return;
  if (result == 2 && !lab.shown)
    result = 3;
  if (lab.cmd == CHECK_G78)
    g->verified = result == 2;
  if (result == 2 && lab.cmd != CHECK_G78 && lab.cmd != PLAY_GLES) {
    struct result02 r = p->r;
    int slot = lab.cmd != RUN_CPU;
    if (r.count == 240 && r.avg > 0) {
      for (int scene = 0; scene < 10; scene++) {
        char times[360];
        size_t pos = 0;
        for (int j = 0; j < 24; j++) {
          int us = p->frame_us[scene * 24 + j];
          int n = snprintf(times + pos, sizeof times - pos, "%s%d",
                           j ? "," : "", us);
          if (n < 0 || (size_t)n >= sizeof times - pos)
            break;
          pos += n;
        }
        emit02(&g->log, "GPU scene=%d backend=%s target=%u frame_us=%s", scene,
               slot ? "GLES" : "CPU", p->target, times);
      }
      g->count[slot] = r.count;
      g->fps10[slot] = 10000000 / r.avg;
      g->p95[slot] = r.p95;
      g->miss[slot] = r.missed;
      emit02(&g->log,
             "BENCH backend=%s frames=%d avg_us=%d min_us=%d p50_us=%d "
             "p95_us=%d p99_us=%d max_us=%d low1_fps10=%d missed=%d prep_us=%d "
             "draw_us=%d copy_us=%d cpu_pct=%d rss_kb=%d",
             slot ? "GLES" : "CPU", r.count, r.avg, r.min, r.p50, r.p95, r.p99,
             r.max, r.low, r.missed, r.prep, r.draw, r.copy, r.cpu, r.rss);
    } else
      result = 3;
  }
  if (result != 2 && lab.cmd != RUN_CPU) {
    g->verified = 0;
    g->mode = 0;
  }
  emit02(&g->log,
         "GPU end cmd=%d state=%d stage=%d displayed=%d stop=%d fault=%d "
         "backend=CPU",
         lab.cmd, result, p->stage, lab.shown, lab.stopping, g->fault);
  g->state = result;
  g->bench = g->backend = 0;
  munmap(p, sizeof *p);
  lab.p = NULL;
  lab.pid = 0;
}
