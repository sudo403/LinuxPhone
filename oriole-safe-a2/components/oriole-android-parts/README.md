# oriole-android-parts

Builds the eleven **private** packages of the postmarketOS port for the Google Pixel 6 (`google-oriole`) from Google's
official factory image, on your own computer. These packages hold Google's firmware, libraries and tuning data, which
may not be redistributed. This tool contains none of Google's files: it reads them from the factory image you
download yourself, and writes ready-to-install apk packages plus a signed local repository.

| Package | Contents |
|---|---|
| `firmware-google-oriole-audio` | AoC firmware, CS35L41 speaker amplifier firmware and tuning |
| `firmware-google-oriole-bt` | BCM4389C1 Bluetooth firmware |
| `firmware-google-oriole-haptics` | CS40L25A haptics firmware |
| `firmware-google-oriole-sensors` | sensor registry (USF) for the AoC |
| `firmware-google-oriole-video` | firmware of the video codec (MFC), for kernel r331 and later |
| `firmware-google-oriole-wlan` | BCM4389 Wi-Fi firmware, NVRAM and CLM |
| `oriole-audio-android` | Android runtime with Waves MaxxAudio for [oriole-audio](https://github.com/Rocho-EL-Locho/oriole-audio), voice tuning for calls |
| `oriole-camera-android` | gcam AE and PDAF libraries, HDRnet weights, the libcamera tuning files of the three cameras, services for [oriole-camera](https://github.com/Rocho-EL-Locho/oriole-camera), the on-phone autofocus calibration of the main camera |
| `oriole-fingerprint-android` | Goodix fingerprint service and Trusty app for [oriole-fingerprint](https://github.com/Rocho-EL-Locho/oriole-fingerprint) |
| `oriole-gnss-android` | Broadcom GNSS chain in an Android chroot for [oriole-gnss](https://github.com/Rocho-EL-Locho/oriole-gnss) |
| `oriole-modem-android` | modem programs `cbd`/`rfsd`, carrier configuration and device properties for [oriole-modem](https://github.com/Rocho-EL-Locho/oriole-modem) |

Names, versions, dependencies and file trees are the same as those of the packages the port uses (see "Tests").


This tool is step 2 of the [installation guide](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/install.md).
## Legal note

The packages you build contain files from Google's factory image (firmware, libraries, tuning data, and data derived
from them). They are for your own phone only: **do not upload, share or publish them**, and do not publish the
generated repository. Google's files never leave your machine through this tool; it does not download anything from
Google. The factory image is subject to Google's terms, which you accept when you download it.

This repository holds only our own code, manifests (file names and SHA-256 hashes of the files to produce),
documentation and tests. Our code is licensed under GPL-3.0-or-later (see `LICENSE`).

## The factory image

Only this exact image is accepted (the tool checks size and SHA-256 and refuses anything else):

- Device: Pixel 6 (`oriole`), Android 17, build **CP3A.261005.002.A1** (October 2026)
- File: `oriole-cp3a.261005.002.a1-factory-1257b58e.zip`, 3 759 340 224 bytes,
  SHA-256 `1257b58e11a666ecb8fe02330bf196a78d57f2bc85c1427b2aa98d68be50c258`
- Download: <https://developers.google.com/android/images#oriole>

The `image-oriole-cp3a.261005.002.a1.zip` inside it is accepted as well (SHA-256
`a2cf89f51d0bc7e0973dbd36cecdfb9b9d9f0a9c039f7024c2be1c5cff9c6617`). Nothing is extracted: `vendor.img`,
`system.img` and the APEX payloads inside them are read straight from the zip.

## Requirements

For `oriole-android-parts build`:
- Python 3.11 or newer (standard library), and `numpy` for the HDRnet weights
- `qemu-aarch64` (QEMU user mode, e.g. package `qemu-user`) for the voice tuning files
- `openssl` for the package signatures
- disk: the factory zip (3.8 GB) plus about 60 MB for the output; memory: about 0.6 GB
- our helper programs (see below)

For `tools/build-prebuilt.sh` (our helper programs):
- Android NDK **r27c** (`NDK=/path/to/android-ndk-r27c`)
- `clang` and `ld.lld` on the host (with the aarch64 target), `git`, `sha256sum`

Not needed: `simg2img`, `lpunpack`, `debugfs`, erofs tools, `checkpolicy`.

## Usage

1. Get our helper programs. Easiest: use the ready-built archive of the release (checked against the SHA-256 in
   `manifest/prebuilt.json`) by passing its URL as `--prebuilt` in step 2:

   ```sh
   --prebuilt https://github.com/Rocho-EL-Locho/oriole-android-parts/releases/download/v1.0.0/oriole-android-parts-prebuilt-1.0.0.tar.gz
   ```

   Or build them yourself from the public sources (clones the source repositories at tag `v1.0.0` from GitHub
   into `prebuilt/src` unless `SRC` points to existing checkouts):

   ```sh
   NDK=~/android-ndk-r27c tools/build-prebuilt.sh prebuilt
   ```

   These are 15 small programs (gcam AE and PDAF services, GL stubs, fingerprint bridge, GNSS helpers, Waves tuning
   tool, voice tuning converter `fvsam`, `libprop.so`), listed with their sources in `manifest/prebuilt.json`. Other
   compiler versions build working programs with other hashes; the tool warns about that and uses them.

2. Build the packages:

   ```sh
   ./oriole-android-parts build --factory ~/Downloads/oriole-cp3a.261005.002.a1-factory-1257b58e.zip \
       --prebuilt prebuilt --out repo
   ```

   This takes about half a minute plus the time to hash the 3.8 GB zip. Options:
   - `--key KEY.rsa`: sign with this private key. Without it, a key already in `--out` is reused, otherwise a new
     4096-bit key `oriole-local-<hex>.rsa` is created there. Keep the private key to yourself.
   - `--package NAME`: build only this package (repeatable); the index then lists all packages in `repo/aarch64`.
   - `--skip-factory-check`: check only the size of the zip, not its hash (for repeated runs).

   The result is a local apk repository:

   ```
   repo/oriole-local-<hex>.rsa            private key (stays on your computer)
   repo/oriole-local-<hex>.rsa.pub        public key (goes to the phone)
   repo/aarch64/APKINDEX.tar.gz           signed index
   repo/aarch64/*.apk                     the eleven packages
   ```

   The output is reproducible: the same key gives byte-identical packages (`SOURCE_DATE_EPOCH` changes the build
   date, which is otherwise the date of the factory image).

## Installing on the phone

Copy the public key and the `aarch64` directory to the phone (not the private key), for example:

```sh
ssh user@phone 'mkdir -p /tmp/oriole-local'
scp -r repo/aarch64 repo/*.rsa.pub user@phone:/tmp/oriole-local/
```

On the phone, as root, put the repository in place and add it as a **tagged** repository, so that apk takes these
packages only when you ask for them with the tag `@oriole-local`:

```sh
mkdir -p /var/lib/oriole-android-parts
cp -r /tmp/oriole-local/aarch64 /var/lib/oriole-android-parts/
cp /tmp/oriole-local/*.rsa.pub /etc/apk/keys/
echo '@oriole-local /var/lib/oriole-android-parts' >> /etc/apk/repositories
apk update
apk add --simulate firmware-google-oriole-wlan@oriole-local     # check first what apk would change
apk add firmware-google-oriole-audio@oriole-local firmware-google-oriole-bt@oriole-local \
    firmware-google-oriole-haptics@oriole-local firmware-google-oriole-sensors@oriole-local \
    firmware-google-oriole-video@oriole-local firmware-google-oriole-wlan@oriole-local \
    oriole-audio-android@oriole-local \
    oriole-camera-android@oriole-local oriole-fingerprint-android@oriole-local \
    oriole-gnss-android@oriole-local oriole-modem-android@oriole-local
```

For a new build, copy the new `aarch64` directory over the old one, then `apk update && apk upgrade`.

## How it works

`manifest/factory.json` names the accepted image and the file sources in it: `vendor` (vendor.img), `system`
(system.img), and the APEX payloads `runtime` (`com.android.runtime`), `tethering` (`com.google.android.tethering`,
a compressed APEX) and `camera` (`com.google.pixel.camera.hal`). `manifest/packages/*.json` describes each package:
its metadata (as in the original APKBUILD recipes) and every entry of its file tree with mode and expected SHA-256.
Entry kinds (details in `oriole_android_parts/build.py`):

- `copy`, `tree`, `slice`: files, whole directories or byte ranges from the image (e.g. the complete
  `/firmware/carrierconfig` of vendor.img for the modem)
- `edit`, `props`: GNSS configuration with our settings (regular expressions, each must match once); `props.default`
  of the modem = the `key=value` lines of `vendor/build.prop` plus five fixed lines
- `text`, `file`: our own small files (`data/`: SELinux dummy policy, service manifests, toybox applet list)
- `prebuilt`: our helper programs
- `phone`: our own on-phone program and service from `oriole_android_parts/phone/` (the GN1 calibration step)
- `generate`:
  - `voice`: our `fvsam` runs Google's `libfvsam_prm_parser.so` on the `/etc/aoc/*.dat` tuning under qemu-aarch64
    and writes the voice tuning per device and bandwidth
  - `hdrnet`: the HDRnet model is taken from the model table in `libgoog_catpipe.so`, deobfuscated with gcam's
    scheme and reduced to its weights (`oriole_android_parts/hdrnet.py`)
  - `tuning`: the libcamera tuning files `imx355.yaml`, `imx386.yaml`, `s5kgn1.yaml` are generated from the camera
    HAL's protobuf tuning (schemas cut from the HAL libraries, colour tables from `libg3a.so`, the
    `slider_*.binarypb` tuning; `oriole_android_parts/tuning/`). For the main camera the autofocus parameters come
    from the gAF and actuator tables in `libg3a.so` and the noise table from the HQDNS tuning; the remaining
    constant blocks are in `data/s5kgn1-blocks.yaml`
- `link`, `dir`, `links`: symlinks (e.g. the 210 toybox applets) and empty directories

Every produced file is checked against its SHA-256; our helper programs are checked against
`manifest/prebuilt.json` (a mismatch there is only a warning). The packages are written as apk v2 (signature, control
and data streams, `APK-TOOLS.checksum.SHA1` per file) and indexed and signed like `apk index` and `abuild-sign` do,
so no apk-tools are needed on the build machine.

`data/dummy.pol` is an allow-all SELinux policy compiled from `data/dummy-policy.conf` (output of the Linux
kernel's `scripts/selinux/mdp`) with `checkpolicy -U allow` (policy version 35); it contains no data from Google.
Every symbol name in it occurs in `dummy-policy.conf`.

## GN1 (main camera) calibration on the phone

The autofocus of the main camera needs a per-module calibration that is stored only in the flash of the LC898128 OIS
chip of each phone, not in the factory image: the AK7377 infinity/macro codes and the two 8x6 PDAF DCC maps. The
packaged `/usr/share/libcamera/ipa/softisp/s5kgn1.yaml` therefore has two marked placeholder lines
(`# @CALIBRATION:af@`, `# @CALIBRATION:pdaf@`); without calibration the lens uses the full actuator range with
contrast autofocus only.

`oriole-camera-android` ships the step that fills them in: `/usr/lib/gcam-oriole/oriole-gn1-calibrate` (Python
standard library only). It reads the calibration **read-only**, with the same sequence as Google's camera HAL:

1. find the AK7377 lens sub-device and the I2C bus it sits on (the LC898128 is at address 0x24 on the same bus);
   refuse if the camera, the lens or the bus is open in another process, or a kernel driver is bound to 0x24;
2. keep the camera supplies on by setting the AK7377 focus control every 0.5 s;
3. check the chip version, load Google's 1725-byte helper program (`lc898128-af-helper.bin`, cut from
   `liblyric_hwl.so`, checked by SHA-256) into the chip's program memory, check its checksum, let it load the user
   area, and read flash words. Writes go only to the RAM/command addresses of this sequence (an allow-list in the
   program); the flash and write-protection registers are never written. Any I2C error ends the run without retry;
4. take infinity/macro like the HAL (forward pair, else up, else down) and the DCC slope/offset maps
   (big-endian u16/s16 divided by 4), stop holding the supplies (the chip restarts its OIS firmware when they switch
   off), insert the values at the markers and write `/etc/libcamera/ipa/softisp/s5kgn1.yaml` atomically. libcamera
   prefers `/etc/libcamera/ipa` over `/usr/share/libcamera/ipa`.

**Automatic:** `oriole-gn1-calibrate.service` runs it once at boot, before the graphical login, as long as
`/etc/libcamera/ipa/softisp/s5kgn1.yaml` does not exist and the packaged file still has the markers. Check with
`journalctl -b -u oriole-gn1-calibrate`. Turn it off with `systemctl mask oriole-gn1-calibrate.service`.

**By hand** (as root, with no camera app or other libcamera user running):

```sh
/usr/lib/gcam-oriole/oriole-gn1-calibrate --values-only        # print the values as JSON, change nothing
/usr/lib/gcam-oriole/oriole-gn1-calibrate                      # write /etc/libcamera/ipa/softisp/s5kgn1.yaml
/usr/lib/gcam-oriole/oriole-gn1-calibrate --input IN.yaml --output /tmp/calibrated.yaml
```

Options: `--input PATH` (tuning file with the markers), `--output PATH`, `--force` (overwrite an existing output; by
default the program refuses before touching the chip), `--helper PATH`, `--bus /dev/i2c-N` (instead of the bus of
the AK7377), `--wait SECONDS` (wait for the AK7377 to appear, used by the service).

**Undo:** delete `/etc/libcamera/ipa/softisp/s5kgn1.yaml`. The packaged file is never changed; the service then
calibrates again at the next boot unless it is masked.

## Tests

```sh
python3 -m unittest discover tests          # manifests, packaging, calibration step (no image or phone needed)
tests/compare-with-reference.py --out repo --reference DIR [--reference DIR ...] --apk /path/to/apk.static
```

The second test is for maintainers who have the original packages: it compares every generated package with the
reference package of the same name and version (paths, types, symlink targets, modes, SHA-256, metadata), verifies
packages and index with apk-tools 2 and checks that `apk index` lists all eleven packages and agrees with the
generated index. Allowed differences are listed in `tests/expected-differences.json`:

- `waves` (oriole-audio-android) and `libprop.so` (oriole-modem-android): built from the current English sources;
  the reference packages were built from earlier sources with other strings and symbol names
- `s5kgn1.yaml`: without the per-phone calibration (see above)
- `lc898128-af-helper.bin`, `oriole-gn1-calibrate`, `oriole-gn1-calibrate.service` and its link in
  `multi-user.target.wants`: new files (with their parent directories)

The unit tests of the calibration step replay an I2C transcript (`tests/data/lc898128-read.json`) that was recorded
from the logic of the original read script against a simulated chip with synthetic values: every write must be
byte-identical and in the same order. They also check that the insertion gives the same file as
`oriole_android_parts.tuning.gn1.calibrate()`.

Everything else is byte-identical.

## License

GPL-3.0-or-later, see `LICENSE`. The camera tuning generator is ported from the Pixel 6 port's `tools/lyric-tuning`,
the HDRnet extraction from oriole-camera's `tools/hdrnet_weights.py` and `tools/graphdef.py`.
