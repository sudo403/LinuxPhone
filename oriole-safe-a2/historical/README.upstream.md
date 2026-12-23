# Pixel 6 with postmarketOS (Nura)

Linux instead of Android on the Google Pixel 6 (`google-oriole`, Tensor gs101), based on [Nura](https://nura.eco), formerly known as postmarketOS. The goal is a phone for daily use that behaves the way it does under Android.

**It works:** The Pixel 6 boots into Linux on its own, has a touch interface, Wi-Fi and mobile data, takes photos, plays sound, sends text messages and made its first phone call on 16 December 2026. Asleep, it uses about as little power as under Android. The project started on 12 October 2026 and has reached kernel package r322. It is still too early to use it as your only phone, mainly because of telephony.

> [!IMPORTANT]
> **Please report bugs and ask questions only here: [issues of this repository](../../issues). Never at Nura or postmarketOS.**
>
> Most of the code and text was written with AI (Claude). Nura [forbids AI-generated contributions](https://docs.nura.eco/policies-and-processes/development/ai-policy.html). Please respect that:
> - do not submit anything from here to them, not even in part or rewritten
> - do not ask for help with this project there, neither in the issue tracker nor in chat
> - report bugs here first, even if you are not sure where they come from
>
> This is not an official project of Nura, postmarketOS or Google.

> [!WARNING]
> **The rest of the documentation is entirely in German.** Only this page, the [build guide](docs/building.md) and the commit messages are in English. Everything else in `docs/`, the logbook, `CLAUDE.md` and most code comments are in German. Issues are welcome in English or German.

> [!WARNING]
> **Emergency calls have never been tested. Do not rely on this phone for them.** Everything is at your own risk: installing erases all data, and some of the tools access the hardware directly. Read the warnings in the [build guide](docs/building.md#warnings) before your first attempt.

## How far is it?

As of December 22, 2026, kernel r336, device package r74. ✅ works · 🟡 works partly or is barely tested · ❌ does not work

| | Area | What works today |
|---|---|---|
| ✅ | Booting | boots from internal storage, on the mobile network after about 48 seconds |
| ✅ | User interface | Phosh or Plasma Mobile, touch, on-screen keyboard; Android's back gesture under Plasma Mobile |
| ✅ | Display | 90 Hz, saves power when idle, screen rotation; automatic brightness under Plasma Mobile |
| ✅ | Graphics | full GPU acceleration, up to 848 MHz |
| ✅ | Wi-Fi | connects on its own, even after the Wi-Fi chip crashes, stays connected while asleep, messages wake the phone |
| ✅ | Mobile data and SMS | LTE with eSIM, IPv4 and IPv6, switches between Wi-Fi and mobile data by itself, messages wake the phone even without Wi-Fi |
| ✅ | Battery | in deep sleep about 12 mA without the modem like on Android, about 24 mA with mobile data and Wi-Fi; correct charge level |
| ✅ | Cameras | main, ultra-wide and front camera; the main camera focuses in about 0.4 seconds |
| ✅ | Videos | play and record in 1080p with the chip's video codec; AV1 (YouTube's own choice) only on the processor, so Firefox takes H.264 |
| ✅ | Sound | stereo speakers with Android's sound tuning and factory calibration, all three microphones |
| ✅ | Vibration, flashlight, thermal control | as in Android |
| ✅ | Calls | making and receiving calls over VoLTE, also from deep sleep; earpiece, loudspeaker and volume keys checked in a real call. No calls without LTE |
| 🟡 | Warning messages | cell broadcast (DE-Alert) with tone and display is installed, no real warning received yet |
| ✅ | GPS | finds your location, in under a minute at a window, with assistance data from the network |
| 🟡 | Bluetooth | pairing, music and call audio work (tested with a laptop), real headsets and keyboards not tested yet |
| 🟡 | Charging | works, shows a charging screen while powered off like Android; fast charging and different chargers not yet tested |
| ✅ | Proximity sensor | the screen turns off at the ear during calls and back on afterwards |
| 🟡 | Headphones and devices on the USB-C port | the phone supplies 5 V to attached devices and can act as USB host, not yet tested with real devices |
| ✅ | Fingerprint | enrol a finger in the settings and unlock the screen with it; matching runs in the isolated part of the processor, as on Android |
| ❌ | NFC | no driver yet |
| ⚠️ | **Emergency calls** | **never tested** |

What comes next is in the [roadmap](#to-do), everything finished is listed with dates and references under [Done](#done).

## Where to find what

| I want to … | Go to |
|---|---|
| see what comes next | [Roadmap: to do](#to-do) |
| see what is finished | [Done](#done) |
| install it on my own Pixel 6 | [guide](docs/install.md) |
| build it myself | [Building, missing files and licences](docs/building.md) |
| read about a topic in detail | [Documentation](#documentation) |
| follow the history | [docs/status.md](docs/status.md) and [logbuch.md](logbuch.md) |
| report a bug | [Issues](../../issues) |
| look at the components one by one | separate repositories: [linux-gs101](https://github.com/Rocho-EL-Locho/linux-gs101) (kernel), [bcmdhd-gs101](https://github.com/Rocho-EL-Locho/bcmdhd-gs101) (Wi-Fi driver), [cpif-gs101](https://github.com/Rocho-EL-Locho/cpif-gs101) (modem driver), [oriole-system](https://github.com/Rocho-EL-Locho/oriole-system) (suspend, Wi-Fi recovery, charging mode), [oriole-audio](https://github.com/Rocho-EL-Locho/oriole-audio) (sound), [oriole-gnss](https://github.com/Rocho-EL-Locho/oriole-gnss) (GPS), [oriole-sensors](https://github.com/Rocho-EL-Locho/oriole-sensors) (sensors), [oriole-plasma](https://github.com/Rocho-EL-Locho/oriole-plasma) and [oriole-phosh](https://github.com/Rocho-EL-Locho/oriole-phosh) (user interfaces), [plasma-mobile-back-gesture](https://github.com/Rocho-EL-Locho/plasma-mobile-back-gesture) (back gesture), [libcamera-gs101](https://github.com/Rocho-EL-Locho/libcamera-gs101) and [oriole-camera](https://github.com/Rocho-EL-Locho/oriole-camera) (camera), [oriole-modem](https://github.com/Rocho-EL-Locho/oriole-modem) (telephony), [oriole-fingerprint](https://github.com/Rocho-EL-Locho/oriole-fingerprint) (fingerprint), [oriole-fde](https://github.com/Rocho-EL-Locho/oriole-fde) (encryption), [pmaports-oriole](https://github.com/Rocho-EL-Locho/pmaports-oriole) (build recipes of all packages) |

An issue should contain the kernel and package versions (`uname -v`, `apk list -I | grep oriole`), what you did, what happened and the relevant part of `journalctl -b`. **Remove personal data first**, such as phone numbers, IMEI, serial number, Wi-Fi names and locations.

# Roadmap

## To do

Open tasks are tracked as [issues](../../issues). The labels show the order: `status: now` is being built or tested, `status: next` comes after that, `status: later` has no date. Everything that has to be done before the Pixel 6 can be someone's only phone is collected in the milestone [Daily driver](../../milestone/1). Tests that can only be done on the device are listed with instructions in [open tests](docs/offene-tests.md) (German). As a board: [Pixel 6 roadmap](https://github.com/users/Rocho-EL-Locho/projects/2).

### Postponed or dropped

| Topic | Reason |
|---|---|
| Always-on display | A lot of work, and Phosh has no suitable screen for it ([groundwork, section 5](docs/vorarbeit/2026-11-24-kleine-posten.md)) |
| MMS | According to press reports the carriers in Germany have switched the service off, the last ones around 1 July 2026. Our attempt after that got no answer from the MMS server ([investigation](docs/telefonie/2026-12-22-mms.md)) |
| Image processor of the Tensor chip (ISP) | How to program it is not documented anywhere. The cameras use libcamera and the GPU instead ([investigation](docs/kamera/2026-10-20-isp-spike.md)) |

## Done

The codes in the first column are the names of the phases used throughout the documentation. "Done" is the date since when a part has been usable, or when it was last brought up to Android's level.

| Phase | Result | Done | Documentation |
|---|---|---|---|
| M | Incoming calls wake the phone from deep sleep: it rings about one second after waking up (one real call after 30 s of sleep; text messages over the same connection also wake it after 12 minutes) | 2026-12-22 | [Evaluation](docs/telefonie/2026-12-16-modem-dienst.md) |
| M | Calls: volume keys in 7 steps, louder speakerphone with Android's voice processing, screen off at the ear ([oriole-modem](https://github.com/Rocho-EL-Locho/oriole-modem)). Also fixed: after a fresh install the speaker was about 6.5 dB too quiet ([oriole-audio](https://github.com/Rocho-EL-Locho/oriole-audio) 1.0.1) | 2026-12-22 | [Call volume](docs/telefonie/2026-12-17-gespraechslautstaerke.md) |
| M | Warning messages of the mobile networks (cell broadcast, DE-Alert) with tone, vibration and display by Android's rules; no real warning received yet | 2026-12-22 | [State and tests](docs/telefonie/2026-12-22-warnmeldungen.md) |
| – | Our changed packages (Mesa, GStreamer, NetworkManager and others) follow Alpine: a daily watcher notices new versions, regenerates the recipe with our change and opens an issue and a pull request for it; building and checking on the phone stay manual | 2026-12-22 | [pmaports-oriole](https://github.com/Rocho-EL-Locho/pmaports-oriole) |
| – | System updates can be undone: `oriole-upgrade --rollback` restores exactly the state before the update (tested on the phone with 119 changes, 27 s) | 2026-12-22 | [Guide](docs/install.md#6-updates) |
| C.3 | Bluetooth link to the chip at 4 Mbaud like on Android (kernel r335), switching it on takes 2.0 instead of 2.4 s | 2026-12-22 | [Measurements](docs/bt/2026-10-14-c3-ledger.md) |
| – | Kernel on Linux 7.3.10 (r334). At start and reboot the memory clock now behaves like on Android; before, first boots from a newly written slot sometimes aborted shortly after the PIN (5 of 5 good so far with r334) | 2026-12-22 | [Cause and fix](docs/2026-12-22-r331-kaltstart.md) |
| – | Video codec of the Tensor chip (MFC) with our own driver: H.264, HEVC, VP8 and VP9 are played and recorded in hardware, in Firefox too (H.264). Decoding a 1080p60 video costs 72 instead of 1028 mW. Video recording in Plasma Camera repaired as well | 2026-12-22 | [Driver, tests, measurements](docs/video/2026-12-22-mfc-treiber.md) |
| C.2 | Wi-Fi with WPA3 like Android, also on mixed WPA2/WPA3 networks ([bcmdhd-gs101](https://github.com/Rocho-EL-Locho/bcmdhd-gs101) 1.2) | 2026-12-22 | [Causes and fix](docs/wlan/2026-12-22-wpa3-sae.md) |
| S.1 | With Wi-Fi kept on in sleep the phone sleeps through on the home network too: the display stays off after background wakeups, Wi-Fi stays connected across sleep, KDE Connect no longer wakes it (36 instead of 174 mA) | 2026-12-20 | [Causes and fix](docs/suspend/2026-12-20-wlan-weckt-im-heimnetz.md) |
| V | Encryption like Android: the whole root encrypted, data through the encryption in the UFS controller (FMP), PIN protection through Weaver in the Titan M2, unlocking at boot with unl0kr, charging display and recovery passphrase ([oriole-fde](https://github.com/Rocho-EL-Locho/oriole-fde)); sleep, kernel updates through the A/B slots and charging mode checked, sleep current as before (14 mA) | 2026-12-20 | [Plan and acceptance](docs/e/2026-12-19-verschluesselung-plan.md) |
| V | The Titan M2 throttles wrong PINs as on Android: 1 minute after the 5th failed attempt, then 5, 15, 30 minutes and ever longer (found in the Titan firmware, checked on the phone); [oriole-fde](https://github.com/Rocho-EL-Locho/oriole-fde) 0.1.3 shows the wait | 2026-12-19 | [Report](docs/e/2026-12-19-titan-weaver-drosselung.md) |
| B | GNOME app icons (camera, image viewer, audio player …) without a black square in Plasma: fork `qt6-qtsvg` with a patch for Qt's SVG reader | 2026-12-19 | [history](docs/status.md) (German) |
| K | libcamera on the current release 0.8.0 ([libcamera-gs101](https://github.com/Rocho-EL-Locho/libcamera-gs101) v0.8.0-r54): all three cameras work as before, the tuning files now live in `ipa/softisp/` | 2026-12-19 | [History](docs/status.md) |
| – | Every component in its own English repository with releases; the kernel and libcamera are built straight from their tags, all build recipes in [pmaports-oriole](https://github.com/Rocho-EL-Locho/pmaports-oriole) | 2026-12-18 | [history](docs/status.md) (German) |
| – | Kernel on the stable 7.3.9 release instead of a pre-release from October | 2026-12-18 | [history](docs/status.md) (German) |
| B | Only one PIN prompt after boot: Plasma no longer locks again right after login ([oriole-plasma](https://github.com/Rocho-EL-Locho/oriole-plasma) 1.1.0) | 2026-12-18 | [history](docs/status.md) (German) |
| 1 | Boots from internal storage, SSH over USB | 2026-10-12 | [spec](docs/superpowers/specs/2026-10-12-pixel6-pmos-phase1-design.md), [plan](docs/superpowers/plans/2026-10-12-pixel6-pmos-phase1.md) |
| 2 | Phosh user interface, touch, German keyboard | 2026-10-12 | [spec](docs/superpowers/specs/2026-10-12-pixel6-phase2-phosh-touch-design.md), [plan](docs/superpowers/plans/2026-10-12-pixel6-phase2-phosh-touch.md) |
| 3 | Charging, battery level, clean power-off | 2026-10-12 | [spec](docs/superpowers/specs/2026-10-12-pixel6-phase3-akku-laden-design.md), [plan](docs/superpowers/plans/2026-10-12-pixel6-phase3-akku-laden.md) |
| 3 | Battery model as in Android: correct level, ageing and charge cycles | 2026-12-14 | [plan and result](docs/e/2026-12-14-akkumodell-portierungsplan.md) |
| 3 | Powered off while plugged in: charging screen like Android instead of a restart | 2026-12-17 | [Cause and implementation](docs/e/2026-12-17-lademodus.md) |
| 4 | GPU acceleration (Mali-G78), up to 848 MHz since November | 2026-10-13 | [spec](docs/superpowers/specs/2026-10-12-pixel6-phase4-gpu-design.md) |
| 5a | Own display driver with brightness control, the panel really turns off | 2026-10-13 | [spec](docs/superpowers/specs/2026-10-13-pixel6-phase5a-display-treiber-design.md), [ledger](docs/phase5/2026-10-13-phase5a-ledger.md) |
| 5b, 5c | Display interface and display controller started and stopped by our own code | 2026-10-13 | [ledger 5b](docs/phase5/2026-10-13-phase5b-ledger.md), [ledger 5c](docs/phase5/2026-10-13-phase5c-ledger.md) |
| 5d | Unused parts of the chip powered down, and the display when off | 2026-10-14 | [spec](docs/superpowers/specs/2026-10-13-pixel6-phase5d-energiedomaenen-design.md), [ledger](docs/phase5/2026-10-13-phase5d-ledger.md) |
| 5d | Display also sleeps while the picture does not change (hibernation) | 2026-12-13 | [plan](docs/phase5/2026-11-25-decon-hibernation-plan.md) |
| 5e.1 | 90 Hz, lowered when idle | 2026-12-14 | [plan and result](docs/phase5/2026-12-14-5e1-90hz-portierungsplan.md) |
| 5e.3 | Address translation (SysMMU) for the display | 2026-12-14 | [plan and result](docs/phase5/2026-12-13-5e3-sysmmu-portierungsplan.md) |
| C.1, C.2 | Wi-Fi with Google's driver, connects by itself at boot | 2026-10-14 | [ledger PCIe](docs/wlan/2026-10-14-c1-ledger.md), [ledger Wi-Fi](docs/wlan/2026-10-14-c2-ledger.md) |
| C.2 | The link to the Wi-Fi chip rests when idle, as in Android | 2026-11-24 | [plan and result](docs/wlan/2026-11-24-pcie-l1ss-portierungsplan.md) |
| C.3 | Bluetooth, pairing tested | 2026-10-14 | [ledger](docs/bt/2026-10-14-c3-ledger.md) |
| C.2 | Wi-Fi with a random address per network like Android (since kernel r259, verified 2026-12-17) | 2026-12-17 | [Preparation, section 7](docs/vorarbeit/2026-11-24-kleine-posten.md) |
| C.3 | Bluetooth “off” cuts power to the chip, sleep behaviour like Android | 2026-12-17 | [Ledger](docs/bt/2026-10-14-c3-ledger.md) |
| G | GPS with assistance data from the network (SUPL), starts on demand, confirmed by the user 2026-12-17 | 2026-10-16 | [Spec](docs/superpowers/specs/2026-10-15-pixel6-g3-gps-dauerbetrieb-design.md), [SUPL](docs/gps/2026-10-16-supl-spike.md) |
| S.1 | Suspend and resume, Wi-Fi stays connected and wakes the phone | 2026-10-17 | [ledger S.1](docs/suspend/2026-10-16-s1-ledger.md), [ledger Wi-Fi during sleep](docs/suspend/2026-10-17-s1b-ledger.md) |
| S.2 | Deep sleep by default, 11.9 mA in daily use (Android: 11 to 12 mA by calculation, without modem) | 2026-12-02 | [comparison with Android](docs/suspend/2026-11-25-android-bezugswert-schlafstrom.md), [history](docs/suspend/2026-11-11-s2-3-naechste-schritte.md) |
| S.2 | USB part of the chip powered down without a cable | 2026-11-23 | [plan and result](docs/suspend/2026-11-21-hsi0-portierungsplan.md) |
| S.2 | Awake with the display off under Phosh: 54 to 58 mA instead of 109 to 119 mA | 2026-12-02 | [breakdown by consumer](docs/suspend/2026-11-25-odpm-wach-zerlegung.md) |
| E.1 | Vibration for notifications (feedbackd) | 2026-10-19 | [report](docs/e/2026-10-18-e-spike.md), [history](docs/status.md#haptik-und-audio-e1-e2) |
| E.2 | Speakers with factory calibration as in Android | 2026-12-15 | [AoC plan](docs/e/2026-10-19-e2-aoc-treiber-plan.md), [calibration](docs/e/2026-12-15-mikrofon-plan.md) |
| E.2 | Speakers: Android's sound tuning (Waves) and the missing right channel, 5 to 7 dB louder | 2026-12-17 | [Causes, measurements, implementation](docs/e/2026-12-17-lautsprecher-waves.md) |
| E.2 | Speakers: channels follow the screen rotation, current limits like Android | 2026-12-17 | [Addendum](docs/e/2026-12-17-lautsprecher-waves.md) |
| E.1 | Vibration with adjustable strength and factory calibration | 2026-12-17 | [Groundwork, section 1](docs/vorarbeit/2026-11-24-kleine-posten.md) |
| K.4 | Minor bugs in the camera driver fixed (M1 to M6) | 2026-12-17 | [Ledger K.4](docs/kamera/2026-10-20-k4-ledger.md) |
| 5e.1 | 60 Hz in power-saving mode and for videos up to 30 frames per second | 2026-12-17 | [90 Hz plan](docs/phase5/2026-12-14-5e1-90hz-portierungsplan.md) |
| S.2 | Unnecessary wakeups while awake removed | 2026-12-17 | [Addendum](docs/suspend/2026-11-25-odpm-wach-zerlegung.md) |
| C.3 | Bluetooth line state during sleep as on Android | 2026-12-17 | [Ledger](docs/bt/2026-10-14-c3-ledger.md) |
| C.3 | Bluetooth devices stay connected in deep sleep and can wake the phone | 2026-12-17 | [Description](docs/bt/2026-12-17-telefonieren-bluetooth.md) |
| C.2 | Wi-Fi restarts itself within 13 seconds after a chip crash, like Android | 2026-12-17 | [Description and measurement](docs/wlan/2026-12-17-wlan-heilung.md) |
| E.2b | Microphone using all three microphones as in Android | 2026-12-15 | [plan and result](docs/e/2026-12-15-mikrofon-plan.md) |
| E.5 | Flashlight, brightness as in Android | 2026-11-13 | [report](docs/e/2026-11-13-taschenlampe-rea.md) |
| E.4 | All 37 sensors are loaded at boot, screen rotation | 2026-12-16 | [protocol, service and measurements](docs/e/2026-12-15-sensoren-usf-protokoll.md) |
| E.4 | Automatic brightness with Android's curve | 2026-12-16 | [values, implementation and differences](docs/e/2026-12-16-automatische-helligkeit.md) |
| E.2 | Device file `/dev/aoc` restricted to root, AoC audio buffer protected | 2026-12-17 | [Preparation](docs/vorarbeit/2026-11-24-kleine-posten.md) |
| E.4 | Proximity sensor: screen off at the ear during calls like Android | 2026-12-17 | [Sequence and implementation](docs/e/2026-12-15-sensoren-usf-protokoll.md#9-näherung-bildschirm-am-ohr-aus-2026-12-17-gerät-r59) |
| T | Thermal control as in Android | 2026-11-13 | [report](docs/e/2026-11-13-thermal-rea.md) |
| – | Memory clock on demand | 2026-11-12 | [status](docs/mif/2026-11-11-mif-regler-stand.md) |
| K.1 to K.4 | Front camera in the Snapshot camera app | 2026-10-20 | [ledger K.2](docs/kamera/2026-10-20-k2-ledger.md), [ledger K.4](docs/kamera/2026-10-20-k4-ledger.md) |
| K.5 | Image quality: Android's colours, exposure and tone values, noise reduction | 2026-10-25 | [ledger](docs/kamera/2026-10-24-k5a-ledger.md), [noise reduction](docs/kamera/k5d/2026-10-25-k5d-ledger.md) |
| K.6 | Ultra-wide and main camera, autofocus in about 0.4 s | 2026-10-25 | [ledger](docs/kamera/k6/2026-10-25-k6-ledger.md) |
| B | Plasma Mobile next to Phosh, back gesture as in Android | 2026-12-14 | [back gesture](docs/bedienung/2026-12-14-zurueck-geste.md) |
| M.0–M.2 | Modem data backed up, modem powered on, firmware loaded, first reply to AT commands | 2026-12-16 | [description and start guide](docs/telefonie/2026-12-16-modem-start.md) |
| M.3 | Registered on an LTE network with an eSIM, mobile data, SMS over 2G (all by hand) | 2026-12-16 | [description](docs/telefonie/2026-12-16-modem-start.md#m3--netzanmeldung), [SIT protocol](docs/telefonie/2026-12-16-sit-protokoll.md) |
| M.4 | Modem starts with the phone, shown in the user interface, SMS in Chatty, switching between Wi-Fi and mobile data | 2026-12-16 | [description](docs/telefonie/2026-12-16-modem-dienst.md) |
| M.4 | Push messages over mobile data wake the sleeping phone | 2026-12-17 | [Causes, measurements, implementation](docs/telefonie/2026-12-17-push-mobilfunk.md) |
| F | In-display fingerprint sensor: Android's service and Trusty app in an isolated environment, enrolment in the settings, unlocking the screen | 2026-12-17 | [Description](docs/e/2026-12-17-fingerabdruck.md) |

## Documentation

Most of the documents below were written in German.

| File | Content |
|---|---|
| [docs/building.md](docs/building.md) | How to build it, missing files, licences |
| [docs/status.md](docs/status.md) | History with findings, causes and kernel versions |
| [docs/offene-tests.md](docs/offene-tests.md) | Checklist of tests on the device |
| [logbuch.md](logbuch.md) | Log of every attempt on the device |
| [CLAUDE.md](CLAUDE.md) | Current state of the device, facts, pitfalls, emergency switches and working rules |
| [docs/superpowers/](docs/superpowers/) | Specs and plans of the individual phases |
| [docs/vorarbeit/](docs/vorarbeit/) | Analyses of topics that are still open |
| [patches/pmaports/](patches/pmaports/) | All changes to postmarketOS as patches |
| [.claude/skills/](.claude/skills/) | Guides for flashing, SSH, the user interface and going back to Android |

Open tasks are tracked in the [issues](../../issues). When one is done, the issue is closed and the result goes into the table "Done" with date and link.
