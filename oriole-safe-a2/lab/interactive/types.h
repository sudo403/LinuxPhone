#pragma once
#define SLOTS 16
#define QUEUE 128
#define NA (-99999999)
#define SEC 1000000000ULL
#define SHOT 72000
enum reason {
  NONE,
  CONFIRM,
  CHORD,
  BATTERY_HOT,
  SOC_HOT,
  EMPTY,
  SENSOR,
  GUI,
  NO_INPUT,
  LOW_RAM
};
struct point {
  int id, x, y, rx, ry, p, z;
};
struct event {
  uint64_t t;
  int key, cancel;
  struct point pts[SLOTS];
};
#include "extra.h"
struct live {
  struct power02 p;
  struct graphics02 g;
  _Atomic uint64_t gui, input, sensors, bytes;
  _Atomic int reason, app, fps10, cost, rate, frames, respawns, limited;
  _Atomic int touch, keys, x0, x1, y0, y1, active, last_x, last_y, contacts;
  _Atomic unsigned tx_errors, events, drops, errors, reports;
  _Atomic int battery, mv, ma, temp, peak, charging, online, zone[6], load[8],
      freq[8], free, total, avail, gpu, gfreq, node;
  _Atomic unsigned in, out;
  struct event queue[QUEUE];
  _Atomic unsigned shot, acked;
  uint32_t crc;
  uint8_t img[SHOT];
};
static inline void request(struct live *l, int why) {
  int empty = 0;
  if(!atomic_compare_exchange_strong(&l->reason,&empty,why)&&empty==CONFIRM&&why!=CONFIRM)
    atomic_compare_exchange_strong(&l->reason,&empty,why);
}
struct shared;
void input_worker(struct shared *);
void power_worker(struct shared *);
int policy(struct live *);
