#pragma once
#include <stdatomic.h>
#include <stdint.h>
#include <time.h>
#define BUILD_ID "NI-03"
#define KRELEASE "7.3.10-gs101-a2-diagnostic"
#define BOARD_ID "oriole-20304-10000"
#define KMSG_SIZE (4u * 1024 * 1024)
enum status { UNKNOWN = 0, WAITING = 1, READY = 2, FAILED = 3 };
#include "types.h"
#include "ni039/finish392.h"
#define EVENTS31 512
struct event31 { _Atomic int ready; int stage,error,line,pct; unsigned bytes,ram; uint64_t at; char fn[36]; char why[32],text[320]; };
struct shared {
  struct finish392 finish;
  _Atomic int thermal351_pid,observer351_pid;
  _Atomic int pending352;
  _Atomic int64_t policy352[3][32];
  _Atomic int return351_source;
  _Atomic int power351, bounded39;
  _Atomic int cold04; // Number of released CPU cooling votes in this boot
  _Atomic unsigned guard_seq391;
  _Atomic uint64_t guard391[6];
  _Atomic int cap351; // 0 pending, 1 all policies verified, -1 denied
  _Atomic unsigned seq351[3];
  _Atomic int64_t policy351[3][32];
  _Atomic uint64_t life351_at;
  _Atomic int life351_pid,life351_status,life351_signal,life351_source;
  _Atomic unsigned in35,out35,lost35,burst35;
  int workers35[5];
  _Atomic int64_t heat35[20],top35[20],budget35[20];
  int64_t ring35[192][20];
  _Atomic int phoc342,phosh342,stop342;
  _Atomic unsigned ready341,mask341;
  int64_t samples341[100][64]; // append only, release via ready341
  _Atomic unsigned latest31,count31,fault31,received31,rate31;
  struct event31 events31[EVENTS31];
  struct live l;
  _Atomic int gpu32;
  _Atomic int delivery, progress, handoff;
  uint64_t start_ns, deadline_ns;
  // One writer, no locks or waits. Top 24 bits count accepted writes.
  _Atomic uint64_t frame_token; // bits 39:36 driver, 35:32 minor, 31:0 CRC32
  _Atomic int usb[11];          // index 1..10, enum status, worker writes
  _Atomic int screen;           // enum status, screen worker writes
  _Atomic int fb_index_plus1, drm_cards, kms_connectors,
      fb_driver; // 0 unknown, driver 1 SimpleDRM / 2 GS101. Counts -1 unknown
  _Atomic int usb_error, screen_error;            // positive errno, 0 none
  _Atomic int screen_dead, usb_dead, logger_dead; // supervisor
  _Atomic unsigned heartbeat; // PID 1 advances once per second
  _Atomic unsigned kmsg_len;  // append-only raw, first KMSG_SIZE bytes
  _Atomic int kmsg_error;
  char kmsg[KMSG_SIZE];
};
static inline uint64_t mono_ns(void) {
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts))
    return 0;
  return (uint64_t)ts.tv_sec * 1000000000ull + ts.tv_nsec;
}
void screen_worker(struct shared *);
void usb_worker(struct shared *);
