> **Historical snapshot.** The introductory boot status below predates NI-01 and NI-02. See [current engineering notes](redesign/engineering.md). The read-only device comparison remains specific to the earlier A2 reference configuration.

# LinuxPhone · Native Linux on the Google Pixel 6

LinuxPhone is an experimental port of Nura / postmarketOS to the Google Pixel 6 (`oriole`, Google Tensor GS101). The first goal is to boot a minimal Linux system from RAM and confirm that its first userspace process, PID 1, runs on the phone. The longer-term goal is a live Phosh desktop that leaves internal storage untouched.

> **Research prototype for Android 17 build `CP3A.261005.002.A2`.** The development build has been tested in QEMU. On the physical phone, the bootloader acknowledged the test image with `Booting OKAY`, then the phone returned to Android. That response alone cannot confirm that the kernel started or that PID 1 ran. A working Phosh session on the phone remains unverified.

**Do not use this repository as an installation guide for your daily phone.** Historical scripts can erase data. You can run the checks below without connecting a phone, unlocking its bootloader or flashing partitions.

## Does my Pixel match the test phone?

**Start with the device codename and firmware.** This project targets the standard Pixel 6 (`oriole`). The Pixel 6 Pro (`raven`) and Pixel 6a (`bluejay`) use different device trees. Do not use the Oriole images on either device.

| Reference phone | Value during the RAM experiment |
| --- | --- |
| Model and capacity | Google Pixel 6, 8 GB RAM, 128 GB storage (owner-reported capacities) |
| Android | 17 · build `CP3A.261005.002.A2` · incremental `16701390` · security patch `2026-10-05` |
| Bootloader | `slider-17.0-15681480` |
| Baseband | `g5123b-145971-260721-B-15910359` |
| Stock device tree overlay | `ro.boot.dtbo_idx=0` on this unit. The [probe](../oriole-safe-a2/safe/first_probe.py) recognizes indices 0–5 and requires the same index before and after unlocking. |
| Partition scheme | Dynamic partitions, Virtual A/B, two slots, active slot `_a`, OTA idle |
| Boot state | Already unlocked, Verified Boot `orange`. The [earlier stock audit](../AUDIT_REPORT.md) recorded locked / green. |
| Boot partitions per slot | `boot` and `vendor_boot` 64 MiB each, `dtbo` 16 MiB, `pvmfw` 1 MiB, `vbmeta`, `vbmeta_system` and `vbmeta_vendor` 64 KiB each |
| Bootloader download limit | 261,095,424 bytes (249 MiB) |

Slot B was marked unbootable on the reference phone. **Do not copy that state or rely on B for recovery.** Slot flags describe this experiment only. The regional SKU, panel revision and individual memory chip vendors were not recorded.

### Read-only comparison from Android

First check **Settings → About phone** and **Settings → Storage**. For a closer comparison, use Bash and [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools) on a trusted computer with one authorized USB debugging device. Keep Android running. This snippet only reads selected properties. It never requests the serial number, IMEI or a full property dump.

```bash
(
  set -eu
  differences=0
  check() {
    actual=$(adb -d shell getprop "$1") || exit 1
    actual=${actual%$'\r'}
    if [[ $actual == "$2" || ( $1 == gsm.version.baseband && $actual == "$2,$2" ) ]]; then
      printf 'MATCH   %s\n' "$1"
    else
      printf 'REVIEW  %s  expected %s  got %s\n' "$1" "$2" "${actual:-<missing>}"
      differences=1
    fi
  }
  check ro.product.device oriole
  check ro.build.version.release 17
  check ro.build.id CP3A.261005.002.A2
  check ro.build.version.incremental 16701390
  check ro.build.version.security_patch 2026-10-05
  check ro.bootloader slider-17.0-15681480
  check gsm.version.baseband g5123b-145971-260721-B-15910359
  check ro.boot.dtbo_idx 0
  check ro.virtual_ab.enabled true
  check ro.boot.dynamic_partitions true
  check ro.boot.slot_suffix _a
  check ro.boot.flash.locked 0
  check ro.boot.vbmeta.device_state unlocked
  check ro.boot.verifiedbootstate orange
  exit "$differences"
)
```

**REVIEW** means a field differs or is unavailable. Stop and investigate before considering a device trial. Do not downgrade, unlock or change slots to make the output match. **MATCH** on every line only confirms those Android properties. It cannot verify storage capacity, USB reliability, partition sizes, recovery readiness or a successful Linux boot.

### What can I run?

- **On a computer:** run the [local checks](#run-the-local-checks) below. For a source build, follow the [lab notes](../oriole-safe-a2/LAB_BUILD.md) and [QEMU results](../oriole-safe-a2/BUILD_RESULT.md). The build requires additional inputs outside this repository.
- **On a phone:** there is no ready-to-boot image in this checkout. The [seven-second RAM trial](../oriole-safe-a2/lab/timer7/TRIAL_7.md) tests early startup and restart timing. It has no desktop or interactive shell. Its commands depend on local lab files, including a matching set of `boot.img`, `vendor_boot.img` and `ram-overlays.img`, trusted checksums and the phone's own locked-state baseline. Never substitute another phone's records.
- **Before any physical experiment:** the [preflight checks](../oriole-safe-a2/safe/ram_preflight.py) require independent verification of backups, recovery and USB stability. The trial assumes a previously unlocked test device, a cool battery at 70% or more and working buttons. If any prerequisite is missing, stay with the host tests.

<details>
<summary><strong>Pixel 6 hardware specifications and regional variants</strong></summary>

These are model specifications. For Linux driver status, see the [hardware matrix](../HARDWARE_SUPPORT.md).

| Component | Specification |
| --- | --- |
| SoC and CPU | Google Tensor GS101, ARM64, 2 × Cortex-X1, 2 × Cortex-A76, 4 × Cortex-A55 |
| Graphics and security | Arm Mali-G78 GPU, Titan M2 security coprocessor |
| Memory and storage | 8 GB LPDDR5, 128 or 256 GB UFS 3.1 depending on market. The 256 GB version was not tested here. |
| Display | 6.4-inch OLED, 1080 × 2400, 20:9, 411 ppi, up to 90 Hz, always-on mode |
| Cameras | Rear 50 MP wide ƒ/1.85 with OIS and 12 MP ultrawide ƒ/2.2 (114°), front 8 MP ƒ/2.0. Rear video up to 4K at 60 fps. |
| Cellular and SIM | LTE and 5G, nano-SIM plus eSIM. GB7N6 and Japanese GR1YH support sub-6 GHz. G9S9B adds mmWave. |
| Wireless and location | Wi-Fi 6/6E (6 GHz availability varies by region), Bluetooth 5.2, NFC, dual-band GNSS with GPS, GLONASS, Galileo and QZSS |
| Audio and input | Stereo speakers, three microphones, under-display fingerprint reader, power and volume buttons |
| Sensors | Accelerometer, gyroscope, magnetometer, barometer, proximity and ambient light sensors |
| Battery and charging | 4,614 mAh typical, 4,524 mAh minimum, USB PD 3.0 PPS, Qi wireless charging and Battery Share |
| USB and enclosure | USB-C 3.1 Gen 1, 158.6 × 74.8 × 8.9 mm, 207 g |

Sources include [Google's Pixel 6 specifications](https://support.google.com/pixelphone/answer/7158570?hl=en), the [pinned GS101 device tree](https://github.com/Rocho-EL-Locho/linux-gs101/blob/0c13bcfaec931291f93dabf37da330ce8deed539/arch/arm64/boot/dts/exynos/google/gs101.dtsi) and the [project hardware notes](../oriole-safe-a2/HARDWARE_SUPPORT.md).

</details>

## Where to start

| Question | Read first |
| --- | --- |
| What happened during the boot attempt? | [Restart timing](../oriole-safe-a2/lab/timer7/REPORT.md) and [USB and display diagnostics](../oriole-safe-a2/lab/timer7/NEXT_DIAGNOSTICS.md) |
| How does the RAM boot work? | [Minimal probe without UFS](../oriole-safe-a2/lab/first/README.md) and [Phosh live environment](../oriole-safe-a2/LIVE.md) |
| Which hardware works? | [Hardware support](../oriole-safe-a2/HARDWARE_SUPPORT.md) and [remaining blockers](../oriole-safe-a2/REMAINING_BLOCKERS.md) |
| How was the build tested? | [Lab setup](../oriole-safe-a2/LAB_BUILD.md) and [build results](../oriole-safe-a2/BUILD_RESULT.md) |
| What can go wrong? | [Initial audit](../AUDIT_REPORT.md), [risk assessment](../RISK_REPORT.md), [recovery plan](../RECOVERY_PLAN.md) and [slot B analysis](../outputs/oriole-slot-b/SLOT_B_PLAN.md) |

Most lab reports are in Russian. Some upstream documentation is in German. The root audit describes the initial assessment. For later experiments, start with the reports in [lab](../oriole-safe-a2/lab/).

## Run the local checks

Use a Linux host with Git, Python 3, the Python packages `cryptography` and `pyelftools`, a C compiler, GNU cpio and OpenSSL. See the [build notes](../oriole-safe-a2/BUILD_INSTRUCTIONS.md) for the tested environment and additional tools.

```sh
git clone https://github.com/sudo403/LinuxPhone.git
cd LinuxPhone
sha256sum -c reports.sha256
cd oriole-safe-a2
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s components/oriole-fingerprint/tests -v
```

The default suite skips two integration checks. To enable the file-backed LUKS test, install cryptsetup and set `ORIOLE_TEST_LUKS=1`. To test package assembly, set `ORIOLE_FACTORY` to the absolute path of the official A2 factory ZIP. Run the main suite again with those variables exported.

## Repository layout

- [oriole-safe-a2](../oriole-safe-a2/) contains the [safety checks](../oriole-safe-a2/safe/), [lab builds](../oriole-safe-a2/lab/), [device components](../oriole-safe-a2/components/) and [tests](../oriole-safe-a2/tests/).
- [oriole_avb_check.py](../oriole_avb_check.py) checks image structure and the factory archive checksum offline. It cannot establish whether the bootloader will trust an image.
- [evidence](../evidence/) and [work](../work/) contain audit scripts. Some use paths from the original lab machine. Device logs, private keys, factory archives and generated images stay outside Git. Some reports refer to these local files.
- [External source trees](../.gitmodules) are pinned as Git submodules. From the repository root, run `git submodule update --init linux-gs101` for the kernel alone or `git submodule update --init` for all top-level dependencies. Check [sources.lock](../oriole-safe-a2/sources.lock) and [archives.lock](../oriole-safe-a2/archives.lock) for the inputs required by a specific build.

## Commit messages and automatic pushes

Describe **what changed and why** in each commit. Include verification results in the body when relevant. GitHub displays this message alongside the diff.

In a fresh clone with write access, review the [post-commit hook](../.githooks/post-commit) and enable it once from the repository root. The SSH remote requires a key authorized for this repository.

```sh
git remote set-url origin git@github.com:sudo403/LinuxPhone.git
git config --local core.hooksPath .githooks
```

For example, after editing the test instructions:

```sh
git add README.md
git diff --cached
git commit -m "Document test dependencies so contributors can run checks on a clean host"
```

Each commit pushes the current branch to the same branch name on `origin`. The hook skips detached HEAD and does not push submodule commits. If a push fails, the commit remains local. Resolve the error and retry with `git push origin HEAD`. To disable the hook, run `git config --local --unset core.hooksPath`.

## Credits and licensing

LinuxPhone builds on the [unofficial Pixel 6 Nura port](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial). See the [source list](../SOURCES.md), [license texts](../oriole-safe-a2/LICENSES/) and individual component notices.
