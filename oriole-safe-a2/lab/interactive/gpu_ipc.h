#pragma once
#include "layer.h"
#include <stdatomic.h>
#include <stdint.h>
// Only this region crosses the musl/NDK boundary. No supervisor data.
#define SIDE 256
#define PX (SIDE * SIDE)
#define LAB_MAGIC 0x4e493032
enum { CHECK_G78 = 1, RUN_CPU, RUN_GLES, PLAY_GLES };
struct result02 {
  int count, avg, min, p50, p95, p99, max, low, missed, prep, draw, copy, cpu,
      rss;
};
struct ipc02 {
  uint32_t magic, command, node, target;
  _Atomic int stop, published, consumed, cores, stage;
  _Atomic unsigned messages;
  char log[48][780];
  int frame_us[240];
  struct result02 r;
  uint32_t pixels[PX];
  struct layer ui;
};
