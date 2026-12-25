// SPSC diagnostic queue. The USB process is the only reader of each queue.
#define DIAG_LINES 64
struct events02 {
  _Atomic unsigned in, out, lost;
  char line[DIAG_LINES][896];
};
struct power02 {
  _Atomic int idle[8], fg[16], aafv, cooling, busy, mw, avg[3], rem, full,
      design, counter, input_limit, target_ma, target_mv, loss10;
  _Atomic long long jobs,busy_ns,delta_ns;
  struct events02 log;
};
struct graphics02 {
  _Atomic int eco, backend, state, bench, fault, mode, verified, cores, target,
      last_errno;
  _Atomic int fps10[2], p95[2], miss[2], count[2];
  struct events02 log;
};
