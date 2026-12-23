/* Kernel-Ersatz im Userspace für die Sendefunktionen aus exynos-acpm.c (siehe acpm-sim.sh) */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
typedef uint32_t u32; typedef uint8_t u8; typedef int64_t ktime_t;
#define __iomem
#define __counted_by_ptr(x)
#define BITS_PER_LONG 64
#define USEC_PER_MSEC 1000
#define DECLARE_BITMAP(n, b) unsigned long n[((b) + 63) / 64]
#define GENMASK(h, l) (((~0u) << (l)) & (~0u >> (31 - (h))))
#define FIELD_GET(m, v) (((v) & (m)) >> __builtin_ctz(m))
#define FIELD_PREP(m, v) (((u32)(v) << __builtin_ctz(m)) & (m))
#define readl(p) __atomic_load_n((const u32 *)(p), __ATOMIC_ACQUIRE)
#define writel(v, p) __atomic_store_n((u32 *)(p), (v), __ATOMIC_RELEASE)
#define smp_load_acquire(p) __atomic_load_n(p, __ATOMIC_ACQUIRE)
#define smp_store_release(p, v) __atomic_store_n(p, v, __ATOMIC_RELEASE)
#define test_bit(n, p) ((__atomic_load_n((p) + (n) / 64, __ATOMIC_ACQUIRE) >> ((n) % 64)) & 1)
#define set_bit(n, p) __atomic_fetch_or((p) + (n) / 64, 1ul << ((n) % 64), __ATOMIC_SEQ_CST)
#define clear_bit(n, p) __atomic_fetch_and((p) + (n) / 64, ~(1ul << ((n) % 64)), __ATOMIC_SEQ_CST)
#define clear_bit_unlock clear_bit
#define test_and_set_bit_lock(n, p) ((set_bit(n, p) >> ((n) % 64)) & 1)
#define WARN_ON_ONCE(c) ({ bool _c = (c); if (_c) { fprintf(stderr, "WARN %s:%d\n", __func__, __LINE__); fehler++; } _c; })
extern int fehler;
struct device { int x; };
#define dev_err(d, ...) do { (void)(d); fprintf(stderr, "  dev_err: " __VA_ARGS__); __atomic_fetch_add(&fehler, 1, __ATOMIC_SEQ_CST); } while (0)
#define dev_err_ratelimited dev_err
struct mutex { pthread_mutex_t m; };
static inline void entsperre(struct mutex **m) { if (*m) pthread_mutex_unlock(&(*m)->m); }
static inline struct mutex *sperre(struct mutex *m) { pthread_mutex_lock(&m->m); return m; }
#define guard(t) guard_
#define guard_(m) struct mutex *g_ __attribute__((cleanup(entsperre), unused)) = sperre(m)
#define scoped_guard(t, m) for (struct mutex *g_ __attribute__((cleanup(entsperre))) = sperre(m), *einmal = g_; einmal; einmal = NULL)
static inline ktime_t ktime_get(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ll + t.tv_nsec; }
#define ktime_add_us(t, us) ((t) + (us) * 1000ll)
#define ktime_before(a, b) ((a) < (b))
#define ktime_after(a, b) ((a) > (b))
static inline void udelay(int us) { ktime_t e = ktime_add_us(ktime_get(), us); while (ktime_get() < e) ; }
#define usleep_range(a, b) usleep(a)
#define readl_poll_timeout(p, val, cond, s, us) ({ ktime_t e_ = ktime_add_us(ktime_get(), us); int r_ = 0; \
	for (;;) { (val) = readl(p); if (cond) break; if (ktime_get() > e_) { r_ = -ETIMEDOUT; break; } sched_yield(); } r_; })
static inline void __ioread32_copy(void *d, const void *s, size_t n) { for (size_t i = 0; i < n; i++) ((u32 *)d)[i] = __atomic_load_n((u32 *)s + i, __ATOMIC_RELAXED); }
static inline void __iowrite32_copy(void *d, const void *s, size_t n) { for (size_t i = 0; i < n; i++) __atomic_store_n((u32 *)d + i, ((const u32 *)s)[i], __ATOMIC_RELAXED); }
static inline unsigned long find_next_zero_bit(const unsigned long *p, unsigned long size, unsigned long n) { for (; n < size; n++) if (!test_bit(n, p)) return n; return size; }
#define find_first_zero_bit(p, s) find_next_zero_bit(p, s, 0)
#define container_of(p, t, m) ((t *)((char *)(p) - __builtin_offsetof(t, m)))
struct mbox_client { int x; }; struct mbox_chan { int x; };
struct acpm_handle { int x; };
struct exynos_mbox_msg { u32 chan_id, chan_type; };
#define EXYNOS_MBOX_CHAN_TYPE_DOORBELL 0
#define mbox_send_message(c, m) ((void)(m), 0)
#define mbox_client_txdone(c, r) do { } while (0)
struct acpm_shmem;
