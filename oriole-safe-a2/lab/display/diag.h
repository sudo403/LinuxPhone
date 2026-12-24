#pragma once
#include <stdint.h>
#include <stdatomic.h>
#include <time.h>
#define BUILD_ID "ND45-A2"
#define KRELEASE "7.3.10-gs101-a2-diagnostic"
#define BOARD_ID "oriole-20304-10000"
#define DURATION 45
#define KMSG_SIZE (4u*1024*1024)
enum status { UNKNOWN=0, WAITING=1, READY=2, FAILED=3 };
struct shared {
    uint64_t start_ns, deadline_ns;
    // One writer, no locks or waits. Top 24 bits count accepted writes.
    _Atomic uint64_t frame_token; // bits 39:36 driver, 35:32 minor, 31:0 CRC32
    _Atomic unsigned preview_frame; // publish once, after filling preview
    uint32_t preview_crc;
    char preview[18000]; // 180x400 1-bit render, hex, no framebuffer readback
    _Atomic int usb[11]; // index 1..10, enum status, worker writes
    _Atomic int screen; // enum status, screen worker writes
    _Atomic int fb_index_plus1, drm_cards, kms_connectors, fb_driver; // 0 unknown, driver 1 SimpleDRM / 2 GS101. Counts -1 unknown
    _Atomic int usb_error, screen_error; // positive errno, 0 none
    _Atomic int screen_dead,usb_dead,logger_dead; // supervisor
    _Atomic unsigned heartbeat; // PID1 increments once per second AFTER writing hb[index-1]
    char hb[DURATION+1][192]; // complete lines including newline
    _Atomic unsigned kmsg_len; // append-only raw, first KMSG_SIZE bytes
    _Atomic int kmsg_error;
    char kmsg[KMSG_SIZE];
};
static inline uint64_t mono_ns(void){
    struct timespec ts;
    if(clock_gettime(CLOCK_MONOTONIC,&ts)) return 0;
    return (uint64_t)ts.tv_sec*1000000000ull+ts.tv_nsec;
}
void screen_worker(struct shared *);
void usb_worker(struct shared *);
