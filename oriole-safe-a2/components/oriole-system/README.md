# oriole-system

System services for the Google Pixel 6 (`google-oriole`) running Nura (formerly postmarketOS):
suspend handling, WiFi recovery, the charging display of the powered-off phone, and a few small
fixes that make the phone behave like Android in the places where it matters for battery life.

Part of the unofficial [Pixel 6 port of Nura (formerly postmarketOS)](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial). Issues go to the main project.

> [!IMPORTANT]
> Code and text in this repository were written largely with AI (Claude). Nura and postmarketOS
> [do not accept AI-generated contributions](https://docs.nura.eco/policies-and-processes/development/ai-policy.html):
> do not submit anything from here to them, not even in parts or rewritten, and do not ask them for help with it.
> This is not an official project of Nura, postmarketOS or Google.

The code assumes the kernel and device tree of the port (sysfs/debugfs paths, kernel parameters such as
`exynos_pmu.gs101_deep`). It is of no use on other devices. The paths in the unit files assume `PREFIX=/usr`.
`oriole-haptics-calibration` needs `debugfs` (e2fsprogs) when the `persist` partition is already mounted elsewhere.

## Components

**oriole-suspend** (`oriole-suspend.service`) puts the phone to sleep on battery as soon as the display is
off, like Android. gsd-power only suspends after 15 minutes of idle, so after every background wake-up
(WiFi push, alarm) the phone would stay awake again for 15 minutes. The service waits a short delay, then
sleeps once nothing was busy in the last 2 s tick (substitute for Android's wakelocks), unless a logind
sleep lock is held, a USB device is connected (host role, like Android's `dwc3-otg` wakelock) or the
phone is on the cable. It also keeps the WiFi driver's suspend mode (`SETSUSPENDMODE`: packet filter, DTIM
saving, ARP offload) in step with the display like Android's `ClientModeImpl.handleScreenStateChanged`,
sets a `CLOCK_BOOTTIME_ALARM` timer for the DHCP lease renewal like Android's `DhcpClient`, and logs one
line per sleep phase (duration, mAh and mean mA from the gauge's coulomb counter).

**oriole-sleep-hook** (installed as `/usr/lib/systemd/system-sleep/oriole-sleep`) makes the sleep path safe:
CPU idle states and the deeper idle levels (CPD/SICD) for the duration of the sleep, WiFi that stays
connected with Wake-on-WLAN, waiting for quiet wakeup sources before sleeping (like Android's libsuspend),
and the markers and balance values that `oriole-suspend` reads. `wifi-sleep-mode` sends the bcmdhd private
command for the suspend mode.

**oriole-wifi-recovery** (`oriole-wifi-recovery.service`) restarts WiFi after a bcmdhd firmware crash
("HANG" vendor event) or when all known networks keep failing, following Android's
`SelfRecovery`/`ActiveModeWarden.recoveryRestartWifi` and `WifiLastResortWatchdog`. Background:
[docs/wlan/2026-12-17-wlan-heilung.md](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/wlan/2026-12-17-wlan-heilung.md) (German).

**oriole-charging-mode** (`oriole-charging.target`, `oriole-charging.service`, generator
`oriole-charging-mode-generator`) shows a battery icon and the charge level when the bootloader started the
phone only for charging (`androidboot.mode=charger`), like Android's `healthd_mode_charger`. Holding the
power button for 2 s starts the phone normally; removing the cable powers it off after 10 s. Background:
[docs/e/2026-12-17-lademodus.md](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/e/2026-12-17-lademodus.md) (German).

**oriole-time** (`oriole-time.service`/`.timer`) sets the clock from the network after boot and twice a day,
like Android's `NetworkTimeUpdateService`, and stops `systemd-timesyncd` afterwards. timesyncd otherwise
queries after every wake-up, which with mobile data woke the phone again every 7 to 10 s.

**oriole-mark-boot-successful** marks the active A/B slot as successfully booted in the `devinfo` partition,
like Android's `markBootSuccessful`. Without it the bootloader ends up in fastboot after a few reboots.

**oriole-boot-log** saves the bootloader's log of each boot to `/var/log/oriole-boot-log` (root only, the last 30) and
prints the reset and power-off reasons to the journal (`journalctl -u oriole-boot-log`). The bootloader overwrites the log
at every boot, so after an unexplained restart it is the only trace of the cause.

**oriole-video.js** sets two Firefox defaults (ESR and release): pages that stream video are not offered AV1 and VP9, so
they send H.264, which the video codec decodes in hardware (kernel r331 and later). See the comment in the file.

**oriole-test-boot** is a self-rescue for RAM tests of new kernels: with the marker
`/var/lib/oriole-test-boot` it reboots into the flashed kernel if the USB gadget was not set up within 150 s of
boot time. It does nothing without the marker.

**oriole-haptics-calibration** applies the factory calibration of the vibration motor (f0, ReDC, quality
factor, strength) like Android's vibrator HAL, started by udev when the motor appears.

**Small fixes**: hardware watchdog (60 s), immediate reboot after a kernel panic like Android's stock kernel,
LLMNR off in systemd-resolved (Android has none and it keeps the phone awake), touch does not wake from
s2idle, NetworkManager settings for bcmdhd (unmanaged extra interfaces, Wake-on-WLAN, endless autoconnect),
suspend-to-RAM "deep" as the default sleep mode, tuned without its one-second tick (`tuned-quiet`) with a
power-saving profile at 60 Hz (`oriole-powersave`), and a mask for `gvfs-afc-volume-monitor` (it asks for an
iPhone every second).

More background on the sleep work (German):
[docs/suspend/2026-11-11-s2-3-naechste-schritte.md](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/suspend/2026-11-11-s2-3-naechste-schritte.md).

## Safe upgrades

`oriole-upgrade` (as root) upgrades the system the careful way: it shows the plan first, marks changes to the boot
chain, asks before large plans, lets apk download everything before it changes anything, keeps the packages it is about to
replace and checks afterwards that the files needed to boot are still there. Kernel updates go into the inactive A/B slot (see below).

```sh
oriole-upgrade --check      # only show the plan
oriole-upgrade              # upgrade, asking if needed
oriole-upgrade --rollback   # undo the last upgrade; once more: the one before
```

The old packages lie in `/var/lib/oriole-upgrade/<time>/packages`, for the last three upgrades. The mirrors of edge only hold the
newest version, so an old one cannot be downloaded any more: what is not in the apk cache is packed again from the installed
files (about 100 packages take half a minute and 220 MB). If that fails, nothing is upgraded. The rollback puts back exactly
what the upgrade replaced or removed. Packages you installed since then, `/etc/apk/world` and your settings
in `/etc` stay, and a changed kernel or initramfs goes into the other slot like on an upgrade. `make check-container` tries all
of this with the real apk in a throwaway container.

## Kernel updates through the A/B slots

`oriole-kernel-update` (as root) writes the installed kernel (`/boot/boot.img`, `/boot/vendor_boot.img`) into the
inactive A/B slot, checks it by reading it back and makes that slot active for the next boot with three tries, like
Android's update engine. The running slot stays marked as successful, so if the new kernel does not come up, the
bootloader returns to it. `oriole-mark-boot-successful` marks the new slot once it booted. `oriole-upgrade` calls it
when an upgrade contains the kernel. `--status` shows both slots, `--prune` removes module folders no slot needs.
Each kernel build has its own module folder; the kernel package keeps the folder of the running kernel on upgrades.

## Installed files

| Source | Installed as |
|---|---|
| `src/oriole-suspend` | `/usr/lib/oriole-system/oriole-suspend` |
| `src/oriole-upgrade` | `/usr/bin/oriole-upgrade` |
| `src/oriole-kernel-update` | `/usr/bin/oriole-kernel-update` |
| `src/wifi-sleep-mode` | `/usr/lib/oriole-system/wifi-sleep-mode` |
| `src/oriole-wifi-recovery` | `/usr/lib/oriole-system/oriole-wifi-recovery` |
| `src/oriole-charging-mode` | `/usr/lib/oriole-system/oriole-charging-mode` |
| `src/oriole-time` | `/usr/lib/oriole-system/oriole-time` |
| `src/oriole-test-boot` | `/usr/lib/oriole-system/oriole-test-boot` |
| `src/oriole-mark-boot-successful` | `/usr/lib/oriole-system/oriole-mark-boot-successful` |
| `src/oriole-haptics-calibration` | `/usr/lib/oriole-system/oriole-haptics-calibration` |
| `src/tuned-quiet` | `/usr/lib/oriole-system/tuned-quiet` |
| `config/tuned-ppd.conf` | `/usr/lib/oriole-system/tuned-ppd.conf` |
| `src/oriole-sleep-hook` | `/usr/lib/systemd/system-sleep/oriole-sleep` |
| `src/oriole-charging-mode-generator` | `/usr/lib/systemd/system-generators/oriole-charging-mode-generator` |
| `systemd/*.service`, `*.timer`, `*.target` | `/usr/lib/systemd/system/` |
| `config/oriole-suspend.conf` | `/etc/oriole-suspend.conf` |
| `config/90-google-oriole-suspend.conf` | `/usr/lib/systemd/sleep.conf.d/90-google-oriole-suspend.conf` |
| `config/90-oriole-wakeup.rules` | `/usr/lib/udev/rules.d/90-oriole-wakeup.rules` |
| `config/71-oriole-haptics.rules` | `/usr/lib/udev/rules.d/71-oriole-haptics.rules` |
| `config/90-oriole-wifi.conf` | `/usr/lib/NetworkManager/conf.d/90-oriole-wifi.conf` |
| `config/90-oriole-resolved.conf` | `/usr/lib/systemd/resolved.conf.d/90-oriole.conf` |
| `config/50-oriole-watchdog.conf` | `/usr/lib/systemd/system.conf.d/50-oriole-watchdog.conf` |
| `config/90-oriole-panic.conf` | `/usr/lib/sysctl.d/90-oriole-panic.conf` |
| `config/oriole-video.js` | `/usr/lib/firefox-esr/defaults/pref/`, `/usr/lib/firefox/defaults/pref/` |
| `config/tuned-oriole.conf` | `/usr/lib/systemd/system/tuned.service.d/50-oriole.conf` |
| `config/tuned-ppd-oriole.conf` | `/usr/lib/systemd/system/tuned-ppd.service.d/50-oriole.conf` |
| `config/oriole-powersave.conf` | `/usr/lib/tuned/profiles/oriole-powersave/tuned.conf` |
| (symlink) | `/etc/systemd/user/gvfs-afc-volume-monitor.service` -> `/dev/null` |

`make install` also enables `oriole-suspend`, `oriole-mark-boot-successful`, `oriole-wifi-recovery` and
`oriole-test-boot` (symlinks in `multi-user.target.wants`) and `oriole-time.timer` (`timers.target.wants`).

```
make check                                  # syntax checks and tests (needs python3, py3-gobject, dbus-daemon)
make install DESTDIR=/tmp/root PREFIX=/usr
```

`oriole-charging-mode` additionally needs `py3-cairo`; `oriole-wifi-recovery` needs `py3-gobject3`.

## Configuration: `/etc/oriole-suspend.conf`

Read by `oriole-suspend` (every 2 s tick) and by the sleep hook (at every suspend). Plain `KEY=value`
lines, comments with `#`.

| Key | Default | Meaning |
|---|---|---|
| `WIFI_IN_SLEEP` | `on` | `on`: WiFi stays connected during sleep, incoming data wakes the phone. `off`: take wlan0 down before sleep and up afterwards |
| `SUSPEND_AFTER_WAKEUP` | `2` | seconds (0 = never) to wait after a background wake-up before sleeping again |
| `SUSPEND_AFTER_SCREEN_OFF` | `5` | seconds (0 = never) after the display was switched off |
| `ACTIVITY_THRESHOLD` | `10` | after the delay, only sleep once no core ran above this percentage and no packets flowed over wlan0/rmnet* in the last tick (0 = ignore activity) |
| `SUSPEND_LATEST_AFTER_WAKEUP` | `20` | seconds after which to sleep regardless of activity (after a wake-up) |
| `SUSPEND_LATEST_AFTER_SCREEN_OFF` | `60` | the same after the display was switched off |
| `SUSPEND_ON_CABLE` | `no` | `yes`: also sleep while a cable is connected (tests only) |
| `C2_IN_SLEEP` | `on` | CPU idle state C2 during sleep (`on`, needed for CPD/SICD) or WFI only (`off`) |
| `DEEP_IN_SLEEP` | `2` | 0 = C2 only, 1 = plus clusters 1/2 off (CPD), 2 = plus system idle clock down (SICD) |

## Turning parts off

- Deep sleep back to s2idle: `/etc/systemd/sleep.conf.d/99-s2idle.conf` with `[Sleep]` `MemorySleepMode=s2idle`
  (takes effect at run time; the kernel parameter `exynos_pmu.gs101_deep` may stay). No suspend at all:
  `/etc/systemd/sleep.conf.d/99-no-suspend.conf` with `[Sleep]` `AllowSuspend=no`.
- Suspend service: `systemctl mask --now oriole-suspend.service` (it also contains the DHCP alarm).
  Fixed delays as before the activity check: `SUSPEND_AFTER_WAKEUP=20`, `SUSPEND_AFTER_SCREEN_OFF=60`,
  `ACTIVITY_THRESHOLD=0` in `/etc/oriole-suspend.conf`.
- WiFi during sleep: `WIFI_IN_SLEEP=off`. Deeper CPU idle: `DEEP_IN_SLEEP=0` and/or `C2_IN_SLEEP=off`.
- WiFi recovery: `systemctl disable --now oriole-wifi-recovery`.
- Charging display: `touch /etc/oriole-charging-mode-off` = normal start even on the cable. Probe without
  powering off: `touch /var/lib/oriole-charging-mode-probe`, reboot.
- Clock: `systemctl disable --now oriole-time.timer; systemctl start systemd-timesyncd` queries the time
  continuously again.
- Hardware watchdog: put `[Manager]` `RuntimeWatchdogSec=off` into `/etc/systemd/system.conf.d/50-oriole-watchdog.conf`
  (a file of the same name there shadows the packaged one).
- Panic reboot: a file of the same name in `/etc/sysctl.d` with the value you want.
- Vibration calibration: `systemctl mask oriole-haptics-calibration.service`. Vibration too strong:
  `echo 80 > /sys/class/leds/vibrator/device/dig_scale` (-10 dB).
- A/B marker: `systemctl mask oriole-mark-boot-successful.service`. Self-rescue: `systemctl mask oriole-test-boot.service`.
- tuned: drop-ins of the same name under `/etc/systemd/system/tuned.service.d/` and `tuned-ppd.service.d/`.
- NetworkManager snippet: a file of the same name in `/etc/NetworkManager/conf.d/`.
- Firefox video defaults: set `media.av1.enabled` and `media.mediasource.vp9.enabled` to `true` in `about:config`.
- gvfs-afc mask: remove `/etc/systemd/user/gvfs-afc-volume-monitor.service`.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE).
