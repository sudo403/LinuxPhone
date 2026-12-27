#define _GNU_SOURCE
#include "diag.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "startup341.h"
#include "thread35.h"
#define POLICY35 "./fake"
static ssize_t regular_write351(int f,const void *p,size_t n){if(ftruncate(f,0))return -1;return write(f,p,n);}
#define WRITE351 regular_write351
// Historical writer tests only. Production uses the generated read-only mode.
#include "ni04/limits.h"
#undef NI04_NATIVE_OWNER
#define NI04_NATIVE_OWNER 0
#include "thermal35.h"
static void attr(int id, const char *name, const char *value) {
  char path[192];
  snprintf(path, sizeof path, "fake/policy%d/%s", id, name);
  FILE *f = fopen(path, "w");
  assert(f);
  fprintf(f, "%s\n", value);
  assert(!fclose(f));
}
int main(void) {
  (void)observe341;
  struct heat35 h = {0};
  uint64_t t = 1000000;
#define STEP(c, g, b) transition35(&h, c, g, b, 35000, 0, 0, (t += 1000000))
  assert(STEP(35000, 35000, 282) == 0);
  assert(STEP(41000, 36000, 282) == 1);
  assert(STEP(50000, 37000, 282) == 1);
  assert(STEP(73000, 37000, 282) == 3 && h.rate == 23000);
  for (int i = 0; i < 64; i++)
    assert(STEP(71000, 37000, 282) == 3);
  for (int i = 0; i < 8; i++)
    assert(STEP(35000, 35000, 280) == 3);
  assert(STEP(35000, 35000, 280) == 2);
  for (int i = 0; i < 18; i++)
    STEP(35000, 35000, 280);
  assert(h.level == 0);
  assert(STEP(73000, 35000, 280) == 3 && h.rate == 38000);
  assert(STEP(NA, 35000, 280) == 3 && (h.why & 16));
  assert(STEP(37000, 250000, 280) == 3 && (h.why & 16));
  assert(STEP(37000, 35000, NA) == 3 && (h.why & 16));
  h = (struct heat35){0};
  assert(STEP(35000, 55000, 300) == 2 && (h.why & 2));
  h = (struct heat35){0};
  assert(STEP(35000, 34000, 380) == 1 && (h.why & 4));
  assert(STEP(35000, 34000, 420) == 3);
  assert(!mkdir("fake", 0700));
  const char *groups[] = {"0 1 2 3", "4 5", "6 7"};
  int ids[] = {0, 4, 6};
  for (int j = 0; j < 3; j++) {
    int id = ids[j];
    char p[80];
    snprintf(p, sizeof p, "fake/policy%d", id);
    assert(!mkdir(p, 0700));
    attr(id, "related_cpus", groups[j]);
    attr(id, "scaling_governor", "ondemand");
    attr(id, "scaling_available_governors", "ondemand schedutil");
    attr(id, "scaling_available_frequencies",
         "500000 851000 1106000 1277000 1745000 2802000");
    attr(id, "scaling_min_freq", "500000");
    attr(id, "scaling_max_freq", "2802000");
    struct cluster35 c = {0};
    assert(!init35(&c, j));
    for (int k = 0; k < 4; k++) {
      assert(!apply35(&c, k));
      assert(c.changed && c.current == c.cap[k]);
    }
    assert(!apply35(&c, 0));
    assert(c.current == 1745000);
    attr(id, "scaling_max_freq", "851000");
    assert(!apply35(&c, 0) && val35(id, "scaling_max_freq") == 851000 && c.external_max == 851000);
    attr(id, "related_cpus", "0 6");
    assert(init35(&c, j) == 1);
    attr(id, "related_cpus", groups[j]);
    attr(id, "scaling_available_frequencies", "0 x");
    assert(init35(&c, j) == 4);
    assert(!set35(id, "missing/unsupported", "1"));
  }
  int64_t v[64] = {0};
  uint64_t a = cost341();
  for (int i = 0; i < 100; i++)
    cores341(v);
  uint64_t b = cost341();
  for (int i = 0; i < 20; i++) {
    memset(v, 0, sizeof v);
    tasks341(v, -i - 1);
    threads35(v);
  }
  uint64_t end = cost341();
  printf("PASS heat ramp, spike, missing, malformed, hysteresis, topology, "
         "external cap, errors. Host cores %llu us/sample, tasks %llu "
         "us/sample, %lld procs\n",
         (unsigned long long)((b - a) / 100),
         (unsigned long long)((end - b) / 20), (long long)v[2]);
}
