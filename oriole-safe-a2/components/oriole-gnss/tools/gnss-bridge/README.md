# gnss-bridge helpers

Small C programs that run *inside* the bionic (Android) chroot next to Broadcom's `lhd` and `gpsd`.
They are built with the Android NDK (r27c was used) for aarch64, API level 30:

```sh
CC=$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android30-clang
$CC -O2 -Wall -o gnss-bridge gnss-bridge.c
$CC -O2 -Wall -o fake-sensorservice fake-sensorservice.c
$CC -O2 -Wall -o preload-exec preload-exec.c
$CC -O2 -Wall -shared -fPIC -o libgnss-shim.so gnss-shim.c
```

Or run `make bridge NDK_CC=...` in the repository root.

| Program | Role | Goes to (inside the private Android root) |
|---|---|---|
| `gnss-bridge` | loads Broadcom's `gps.default.so`, starts positioning, writes NMEA to a Unix socket | `/vendor/bin/gnss-bridge` |
| `fake-sensorservice` | placeholder for Android's `ISensorManager` service that `gpsd` waits for | `/vendor/bin/fake-sensorservice` |
| `preload-exec` | sets `LD_PRELOAD` and starts `gpsd` | `/vendor/bin/preload-exec` |
| `libgnss-shim.so` | stubs the Samsung modem RIL calls `gpsd` needs (no `rild` here) | `/vendor/lib64/libgnss-shim.so` |

The outputs are copied into the private Android root (`/usr/lib/gnss-oriole/root`), which you assemble
yourself from the official factory image. That root is not part of this repository.

`gnss-bridge` reads `GNSS_SUPL`; `off` selects STANDALONE instead of MS_BASED (no SUPL assistance).
