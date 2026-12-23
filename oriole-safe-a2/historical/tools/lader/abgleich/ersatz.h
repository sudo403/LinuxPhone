/* Ersatz für die Kernel-Header, damit max77759_msc.c auf dem Rechner übersetzt */
#ifndef ERSATZ_H
#define ERSATZ_H
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;
typedef uint8_t u8;
struct device;
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define DIV_ROUND_CLOSEST(x, d) (((x) + (d) / 2) / (d))
int device_property_count_u32(struct device *d, const char *n);
int device_property_read_u32_array(struct device *d, const char *n, u32 *z, size_t a);
int device_property_read_u32(struct device *d, const char *n, u32 *z);
#endif
