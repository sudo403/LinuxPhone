// Logical surface coordinates, independent of output transform and scale.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
enum { STRIP = 6, WIDTH = 44, DISTANCE = 46 };
struct gesture {
    int direction, id, x, y;
    uint32_t start;
    bool active, armed;
};

static inline void begin(struct gesture *g, int side, int id, int x, int y, uint32_t t)
{
    *g = (struct gesture){side, id, x, y, t, true, false};
}

static inline void move_touch(struct gesture *g, int id, int x, int y, uint32_t t)
{
    if (!g->active || id != g->id) return;
    int dx = g->direction * (x - g->x), dy = abs(y - g->y);
    uint32_t aged = t - g->start;
    if (aged > 850 || (aged > 300 && dx < 12) || (dy > 9 && 2 * dy > dx)) {
        g->active = g->armed = false;
        return;
    }
    g->armed = dx >= DISTANCE;
}

static inline bool finish_touch(struct gesture *g, int id, uint32_t t)
{
    bool commit = g->active && g->armed && id == g->id && t - g->start <= 850;
    g->active = g->armed = false;
    return commit;
}
