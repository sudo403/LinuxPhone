// Generated from policy.json. No boot parameter can override the guard.
#pragma once
#define NI04_NATIVE_OWNER 1
#define NI04_COLD 55000
#define NI04_GRAPHICS 65000
#define NI04_BAT_COLD 380
#define NI04_BAT_GRAPHICS 400
#define NI04_RESPONSE_MS 100
#define NI04_GPU_MAX_KHZ 848000
#define NI04_TRIPS {{70000, 90000, 103000}, {70000, 90000, 98000}, {70000, 95000, 0}, {70000, 90000, 98000}}
#define NI04_A2_PI {{2000, 60, 60, 50, 2, 10}, {1000, 60, 60, 20, 5, 20}, {200, 20, 20, 20, 5, 20}, {200, 60, 60, 20, 5, 20}, {200, 60, 60, 20, 5, 20}}
#define NI04_PI_MASK 0
#define NI04_BACKUP_MS 1000
#define NI04_ZONE_GUARDS {90000, 90000, 90000, 70000, 70000, 70000}
#define NI04_GUARD 70000
#define NI04_EMERGENCY 90000
#define NI04_BAT 420
#define NI04_BAT_EMERGENCY 460
#define NI04_LEGACY {{1803000, 1328000, 1098000, 738000}, {1999000, 1491000, 1197000, 799000}, {1745000, 1277000, 851000, 500000}}
#define NI04_STOCK {1803000, 2253000, 2802000}
#ifdef __KERNEL__
int ni04_release_boot(void);
struct thermal_cooling_device;
int ni04_gpu_cap(struct thermal_cooling_device *cdev, unsigned long state);
#endif
