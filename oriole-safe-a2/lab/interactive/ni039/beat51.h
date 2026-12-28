// SPDX-License-Identifier: GPL-2.0-only
#pragma once
// Sensors run on their own absolute schedule. Do not re-arm a competing
// 1 Hz relative timer every time PID 1 happens to wake up.
struct publication51 { uint64_t stamp, sent; };
static int publish51(struct publication51 *p, uint64_t now, uint64_t stamp) {
    // Allow a full extra scheduler tick at the boundary. A stuck worker
    // still sends its old stamp (never synthesise a fresh timestamp).
    if (stamp == p->stamp && now - p->sent < 1100000000ULL)
        return 0;
    *p = (struct publication51){ stamp, now };
    return 1;
}
