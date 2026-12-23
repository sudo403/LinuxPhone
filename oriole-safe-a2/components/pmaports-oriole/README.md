# pmaports-oriole

Build recipes (APKBUILDs) for postmarketOS on the **Google Pixel 6** (`google-oriole`, Google Tensor gs101), used by
the unofficial port [pixel6-nura-postmarketos-unofficial](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial).

> [!IMPORTANT]
> Code and text in this repository were written largely with AI (Claude). Nura and postmarketOS
> [do not accept AI-generated contributions](https://docs.nura.eco/policies-and-processes/development/ai-policy.html):
> do not submit anything from here to them, not even in parts or rewritten, and do not ask them for help with it.
> This is not an official project of Nura, postmarketOS or Google. Issues and questions go to the
> [main project](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/issues).

## Layout

| Folder | Content |
|---|---|
| `device/` | the device package, the kernel and our own services, each built from a tagged release of its repository |
| `forks/` | Alpine/postmarketOS packages with local changes for this phone (pkgrel ≥ 100, so normal rebuilds don't replace them) |
| `tools/` | `install-into-pmaports.sh`: copies the recipes into a pmaports checkout; `update-watch.py`: update watcher; `publish-repo.py`: builds the public package repository |

### Device, kernel and services

| Package | Source |
|---|---|
| `device-google-oriole` | `deviceinfo`, kernel command line, initramfs modules |
| `linux-postmarketos-gs101` | [linux-gs101](https://github.com/Rocho-EL-Locho/linux-gs101), [bcmdhd-gs101](https://github.com/Rocho-EL-Locho/bcmdhd-gs101), [cpif-gs101](https://github.com/Rocho-EL-Locho/cpif-gs101) |
| `oriole-system` | [oriole-system](https://github.com/Rocho-EL-Locho/oriole-system): suspend, Wi-Fi recovery, charging mode, time |
| `oriole-audio` | [oriole-audio](https://github.com/Rocho-EL-Locho/oriole-audio): speaker tuning, microphone, voice |
| `oriole-gnss` | [oriole-gnss](https://github.com/Rocho-EL-Locho/oriole-gnss): GPS |
| `oriole-sensors` | [oriole-sensors](https://github.com/Rocho-EL-Locho/oriole-sensors): sensors through the AoC |
| `oriole-camera` | [oriole-camera](https://github.com/Rocho-EL-Locho/oriole-camera): exposure and autofocus services, default for video recording |
| `oriole-modem` | [oriole-modem](https://github.com/Rocho-EL-Locho/oriole-modem): telephony, SMS, mobile data |
| `oriole-fingerprint` | [oriole-fingerprint](https://github.com/Rocho-EL-Locho/oriole-fingerprint): fingerprint unlock |
| `oriole-plasma`, `oriole-phosh` | [oriole-plasma](https://github.com/Rocho-EL-Locho/oriole-plasma), [oriole-phosh](https://github.com/Rocho-EL-Locho/oriole-phosh): settings of the two shells |
| `plasma-mobile-back-gesture` | [plasma-mobile-back-gesture](https://github.com/Rocho-EL-Locho/plasma-mobile-back-gesture) |

### Forks

| Package | Why |
|---|---|
| `libcamera` | camera pipeline and image tuning for the three cameras, built from [libcamera-gs101](https://github.com/Rocho-EL-Locho/libcamera-gs101); also builds PipeWire's camera plugin (`pipewire-spa-libcamera`) against it |
| `mesa` | panfrost support for the Mali-G78 |
| `gst-plugins-base` | keeps GTK's EGL display alive (second photo in Snapshot crashed) |
| `networkmanager` | keeps the mobile data connection over suspend |
| `qt6-qtsvg` | does not draw the content of unsupported SVG elements (the `<clipPath>` of recent GNOME app icons showed as a black square in Plasma) |
| `powerdevil` | the display stays off when a suspend was aborted |
| `kdeconnect` | keeps its links over suspend and does not announce itself again after every wakeup |
| `ffmpeg` | V4L2 decoders pass their frames as DMA-BUF and can seek, so that Firefox and mpv use the video codec; format lists for the V4L2 encoders |
| `plasma-camera` | videos: stream in the size of the video, right time stamps (files were broken), hardware encoder |

Each fork follows its upstream recipe. `forks/NAME/fork.conf` names the upstream recipe and our own files,
`forks/NAME/fork.diff` holds our changes to the upstream APKBUILD. `tools/refresh-fork.py NAME` fetches the current
upstream recipe, applies `fork.diff`, adds our files, sets pkgrel = upstream pkgrel + 100 (so the fork always wins over
the same upstream version) and recomputes the checksums; if our changes no longer apply it stops and says where.
The update watcher runs it on its own when upstream moves and opens a pull request here; building and checking on the
phone stay with a person.

phosh and gnome-settings-daemon are no longer forked (since 1.2.0): they only matter for the Phosh fallback session and
now come unchanged from postmarketOS and Alpine. Plasma Mobile is the main shell.

## What is not here

Packages with Google's files from the stock Android image are **not published**: the firmware packages
(`firmware-google-oriole-*`) and the Android parts of the services (`oriole-*-android`: Samsung's modem programs,
Google's GPS, camera and fingerprint libraries). `device-google-oriole` depends on them. The tuning files of the three
cameras (`imx355.yaml`, `imx386.yaml`, `s5kgn1.yaml`) are derived from Google's camera tuning; since libcamera r53
they belong to `oriole-camera-android`, so libcamera itself can be shared. Each service repository
explains which files it needs; take them from the [factory image](https://developers.google.com/android/images)
`CP3A.261005.002.A1` for oriole yourself and package them privately.

## Use

```sh
git clone https://github.com/Rocho-EL-Locho/pmaports-oriole
pmaports-oriole/tools/install-into-pmaports.sh "$(pmbootstrap config aports)"
pmbootstrap build --arch aarch64 linux-postmarketos-gs101
```

The script copies (and overwrites) `device/*` to `device/testing/`, the forks to
`temp/`, `networkmanager` to `extra-repos/systemd/` (the port uses the
systemd edition of postmarketOS edge). Files that exist only in the target are kept.

## Update watcher

`tools/update-watch.py` compares the recipes with upstream: Linux stable releases for the kernel, libcamera releases,
the Alpine and postmarketOS versions of the forks, and KWin (the back gesture has to be rebuilt for each KWin version).
With `--issues` it opens one issue per finding in the main project; with `--pull-requests` it also regenerates a fork
whose upstream moved and opens a pull request here. It runs daily on the build machine:

```sh
cp tools/oriole-update-watch.{service,timer} ~/.config/systemd/user/
systemctl --user enable --now oriole-update-watch.timer
```

The units expect this repository at `~/Projekte/oriole/pmaports-oriole`. For `--issues` the watcher needs a GitHub token
that may write issues, in `~/.config/oriole-update-watch/github-token` (mode 600) or `$GITHUB_TOKEN`; without one it
falls back to a logged-in `gh`. On a machine that is not always on, enable lingering so the timer runs without a login. Tests: `python3 tools/test_update_watch.py`.

## Public package repository

Built packages are published at [oriole-packages](https://github.com/Rocho-EL-Locho/oriole-packages)
(`https://rocho-el-locho.github.io/oriole-packages`, tag them `@oriole`), with `tools/publish-repo.py`: it signs every
package again with the repository key, writes and signs the index and refuses packages with Google's files.

## License

The recipes are licensed under the GPL-3.0-or-later like pmaports (see `LICENSE`). Patches keep the license of the project they change.
