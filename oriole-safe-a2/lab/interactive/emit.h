#pragma once
#include <stdarg.h>
#include <stdio.h>
static inline void emit02(struct events02 *q, const char *fmt, ...)
    __attribute__((format(printf, 2, 3)));
static inline void emit02(struct events02 *q, const char *fmt, ...) {
  unsigned i = q->in;
  if (i - q->out >= DIAG_LINES) {
    q->lost++;
    return;
  }
  char *dst = q->line[i % DIAG_LINES];
  va_list ap;
  va_start(ap, fmt);
  int n = vsnprintf(dst, 896, fmt, ap);
  va_end(ap);
  if (n <= 0 || n >= 896) {
    q->lost++;
    return;
  }
  for (int k = 0; k < n; k++)
    if (dst[k] < ' ' || dst[k] > '~')
      dst[k] = '?';
  q->in = i + 1;
}
