# Building, missing files and licences

**Report bugs and ask questions only in the issues of this repository, never at Nura or postmarketOS** (reason: [README](../README.md)).

## Layout

- Everything is built from separate repositories: recipes in [pmaports-oriole](https://github.com/Rocho-EL-Locho/pmaports-oriole), the kernel in
  [linux-gs101](https://github.com/Rocho-EL-Locho/linux-gs101) with [bcmdhd-gs101](https://github.com/Rocho-EL-Locho/bcmdhd-gs101) and [cpif-gs101](https://github.com/Rocho-EL-Locho/cpif-gs101), the services in
  the `oriole-*` repositories (list in the [README](../README.md)). `tools/install-into-pmaports.sh` from pmaports-oriole copies
  the recipes into a pmaports checkout.
- `patches/pmaports/`: the history of all changes to [pmaports](https://gitlab.postmarketos.org/postmarketOS/pmaports) in order,
  starting at commit `ec98dddc8d525c874603a8e91ae6113d2b0c66d1`. For a new build, pmaports-oriole is enough.
- `tools/`, `scripts/`: measuring and bring-up tools. `docs/`, `logbuch.md`: findings, plans and the history of all attempts.

The packages with Google's files (`firmware-google-oriole-*`, `oriole-*-android`) are not published, and `device-google-oriole`
depends on them. Assemble them yourself first (next section), then run `pmbootstrap build --arch aarch64 <package>` for each package.

## What is missing

**Files from Google, Samsung, Broadcom and Cirrus** must not be here. They come from the
[official factory image](https://developers.google.com/android/images) `CP3A.261005.002.A1` for oriole, mostly from the `vendor`
partition. The README of each service repository lists the files it needs.

| Package | Content | Description |
|---|---|---|
| `firmware-google-oriole-{audio,bt,haptics,sensors,wlan}` | firmware and settings | – |
| `oriole-audio-android` | tuning and libraries for sound | [oriole-audio](https://github.com/Rocho-EL-Locho/oriole-audio) |
| `oriole-gnss-android` | Broadcom's GPS chain | [oriole-gnss](https://github.com/Rocho-EL-Locho/oriole-gnss) |
| `oriole-camera-android` | Google's exposure and autofocus | [oriole-camera](https://github.com/Rocho-EL-Locho/oriole-camera) |
| `oriole-modem-android` | Samsung's `cbd` and `rfsd` | [oriole-modem](https://github.com/Rocho-EL-Locho/oriole-modem) |
| `oriole-fingerprint-android` | Goodix service and Trusty app | [oriole-fingerprint](https://github.com/Rocho-EL-Locho/oriole-fingerprint) |
| `libcamera` | camera tuning `imx355.yaml`, `imx386.yaml`, `s5kgn1.yaml` | `tools/lyric-tuning/` |

**Raw logs** (`*.log` and similar) and details about individual devices and networks were removed from the history or replaced. Some
references in the texts therefore lead nowhere.

## Warnings

- Unlocking the bootloader and installing erase all data on the phone.
- Back up the modem data (`efs`, `efs_backup`, `modem_userdata`, `persist`) first and never write to it. It contains the IMEI and the radio
  calibration and cannot be replaced.
- Never lock the bootloader unless the original Android is installed.
- Emergency calls have never been tested.

## Licences

- Kernel and kernel modules ([linux-gs101](https://github.com/Rocho-EL-Locho/linux-gs101), [bcmdhd-gs101](https://github.com/Rocho-EL-Locho/bcmdhd-gs101),
  [cpif-gs101](https://github.com/Rocho-EL-Locho/cpif-gs101)): GPL-2.0-only unless a file says otherwise. Much of it is taken from Google's and Samsung's
  GPL sources for Android.
- Our other scripts and programs: GPL-3.0-or-later unless a file says otherwise.
- Changes to existing packages and programs: licence of the respective project.
- Call control (`ims.py` in [oriole-modem](https://github.com/Rocho-EL-Locho/oriole-modem)) and call audio build on
  [pixel6-mainline-nura](https://github.com/TheNoswad/pixel6-mainline-nura) by TheNoswad (GPL-3.0-or-later).

The licence texts are in [LICENSES/](../LICENSES/).
