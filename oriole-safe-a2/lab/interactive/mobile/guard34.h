// Supervisor and child share only append-only, fixed size diagnostics in tmpfs.
#include <link.h>
#include <signal.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <ucontext.h>
struct hmark {
  int64_t step, event, stamp, error, egl, gl, format, modifier, w, h, stride,
      fd, jobs, busy, temp, rc, sig, code, module, offset, detail;
};
_Static_assert(sizeof(struct hmark) == 168, "H34 ABI");
static struct hmark hm;
static int logfd = -1;
static struct segment34 {
  uintptr_t start, end, base;
  int id;
} segments[64];
static int ns;
static int inventory(struct dl_phdr_info *i, size_t size, void *arg) {
  (void)size;
  (void)arg;
  const char *names[] = {"nura-probe", "libgbm.so", "libgallium-",
                         "dri_gbm.so", "libEGL.so", "libGLESv2.so",
                         "libdrm.so",  "ld-musl"};
  int id = !*i->dlpi_name;
  for (unsigned j = 0; j < sizeof names / sizeof *names; j++)
    if (strstr(i->dlpi_name, names[j]))
      id = j + 1;
  for (int j = 0; id && j < i->dlpi_phnum && ns < 64; j++) {
    const ElfW(Phdr) *p = i->dlpi_phdr + j;
    if (p->p_type != PT_LOAD || !(p->p_flags & PF_X))
      continue;
    uintptr_t start = i->dlpi_addr + p->p_vaddr;
    segments[ns++] =
        (struct segment34){start, start + p->p_memsz, i->dlpi_addr, id};
  }
  return 0;
}
static void fatal34(int s, siginfo_t *info, void *raw) {
  // No stdio, heap allocation, backtrace or dynamic linker in signal context.
  uintptr_t pc = 0;
#ifdef __aarch64__
  pc = ((ucontext_t *)raw)->uc_mcontext.pc;
#elif defined(__x86_64__)
  pc = ((ucontext_t *)raw)->uc_mcontext.gregs[REG_RIP];
#else
  (void)raw;
#endif
  struct timespec t = {0};
  clock_gettime(CLOCK_MONOTONIC, &t);
  struct hmark crash = {.event = 3,
                        .sig = s,
                        .code = info->si_code,
                        .stamp = t.tv_sec * 1000000LL + t.tv_nsec / 1000};
  for (int i = 0; i < ns; i++)
    if (pc >= segments[i].start && pc < segments[i].end) {
      crash.module = segments[i].id;
      crash.offset = pc - segments[i].base;
      break;
    }
  ssize_t ignored = write(logfd, &crash, sizeof crash);
  (void)ignored;
  _exit(128 + s);
}
static int guard34(int (*run)(void)) {
  struct rlimit zero = {0, 0};
  if (setrlimit(RLIMIT_CORE, &zero) || prctl(PR_SET_DUMPABLE, 0))
    return 78;
  logfd = open(BASE33 "/trace",
               O_WRONLY | O_CREAT | O_EXCL | O_APPEND | O_CLOEXEC | O_NOFOLLOW,
               0600);
  if (logfd < 0)
    return 28;
  if (logfd == 4) {
    logfd = fcntl(4, F_DUPFD_CLOEXEC, 5);
    close(4);
    if (logfd < 0)
      return 28;
  }
  pid_t pid = fork();
  if (pid < 0)
    return 78;
  if (!pid) {
    if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() == 1)
      _exit(78);
    static unsigned char alt[65536];
    stack_t stack = {.ss_sp = alt, .ss_size = sizeof alt};
    if (sigaltstack(&stack, NULL))
      _exit(78);
    struct sigaction sa = {.sa_sigaction = fatal34,
                           .sa_flags = SA_SIGINFO | SA_ONSTACK | SA_RESETHAND};
    sigfillset(&sa.sa_mask);
    int signals[] = {SIGSEGV, SIGABRT, SIGILL, SIGBUS, SIGFPE, SIGSYS, SIGTRAP};
    for (unsigned i = 0; i < sizeof signals / sizeof *signals; i++)
      if (sigaction(signals[i], &sa, NULL))
        _exit(78);
    dl_iterate_phdr(inventory, NULL);
    int rc = run();
    fflush(stdout);
    _exit(rc);
  }
  int status = 0;
  pid_t result;
  do {
    result = waitpid(pid, &status, 0);
  } while (result < 0 && errno == EINTR);
  if (result != pid)
    return 78;
  int rc = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  struct hmark exitmark = {.event = 4,
                           .rc = rc,
                           .sig = rc >= 128 ? rc - 128 : 0,
                           .stamp = t.tv_sec * 1000000LL + t.tv_nsec / 1000};
  if (write(logfd, &exitmark, sizeof exitmark) != sizeof exitmark && !rc)
    rc = 28;
  close(logfd);
  return rc;
}
