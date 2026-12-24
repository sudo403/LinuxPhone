<p align="center"><img src="assets/banner.svg" alt="LinuxPhone — Native Linux on Google Pixel 6" width="100%"></p>

<p align="center">
  <b>Native Linux on Google Pixel 6</b><br>
  An experimental, RAM-booted mobile Linux environment built on community work.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Pixel_6-oriole-18232D?style=flat-square" alt="Pixel 6 oriole">
  <img src="https://img.shields.io/badge/ARM64-GS101-18232D?style=flat-square" alt="ARM64 GS101">
  <img src="https://img.shields.io/badge/Linux-7.3.10-18232D?style=flat-square" alt="Linux 7.3.10">
  <img src="https://img.shields.io/badge/Status-experimental-00a98b?style=flat-square" alt="Experimental">
</p>

<p align="center"><b>English</b> · <a href="README.ru.md">Русский</a> · <a href="docs/index.md">Documentation</a> · <a href="ROADMAP.md">Roadmap</a></p>

> [!WARNING]
> Experimental research on one Pixel 6. This is not a daily-driver distribution or an installation release. Images and private test records are not included. Bootloader changes and device experiments carry a risk of data loss.

## Linux, running on the phone

The NI-02 experiment booted a custom Linux 7.3.10 kernel and an interactive diagnostic environment from RAM on a Google Pixel 6. The phone's display, touchscreen and USB telemetry were exercised. Separate EGL tests rendered verified frames on the Mali-G78 through Mesa and Panfrost.

The diagnostic interface itself used CPU rendering. Android reappeared on USB after the session, but ADB authorization prevented the automated post-boot comparison. [Read the measurements and limitations](docs/redesign/engineering.md).

## Gallery

Actual framebuffer captures transferred from the phone during NI-02. These are not photographs of the display. Sensor readings reflect one short experiment.

<p align="center">
<img src="assets/00000.png" alt="NI-02 diagnostic screen" width="23%">
<img src="assets/00002.png" alt="NI-02 diagnostic screen" width="23%">
<img src="assets/00016.png" alt="NI-02 diagnostic screen" width="23%">
<img src="assets/00018.png" alt="NI-02 diagnostic screen" width="23%">
</p>

[View the full gallery](docs/gallery.md)

## What works on the test device

| Component | NI-02 observation |
| --- | --- |
| Boot and display | Native ARM64 kernel, RAM environment, DRM/DECON, 1080 × 2400 display |
| Input | Physical touchscreen and buttons, five simultaneous contacts tested, ten touch slots |
| GPU | Mali-G78 MC20, Panfrost, Mesa 26.3.2, EGL 1.5, OpenGL ES 3.1, verified offscreen rendering |
| Diagnostics | USB CDC ACM, kernel logs, screenshots, CPU, battery and thermal telemetry |
| Return | Android USB appeared. Post-boot ADB comparison was incomplete. |

Wi-Fi, Bluetooth, audio, cellular, cameras, suspend and a persistent installation have not been established on this device by NI-02. A full desktop, Wayland, Phoc and Phosh are development goals. Upstream results are not treated as results from this phone.

## Measurements

| NI-02 physical session | Observed |
| --- | --- |
| Duration and reporting | 182.05 seconds, 181 sequential reports, 23 captures |
| GPU | 96 completed jobs, 24 verified hardware-rendered frames, no reported GPU errors |
| Touch | Up to 187 Hz observed, five simultaneous contacts, ten available slots |
| CPU and memory | Eight cores, peak 2802 MHz, minimum available RAM 7.19 GiB |
| Temperature | Battery 27.8 °C, CPU 55 °C, GPU 38 °C maximum |
| Stability | No observed GUI restarts or kernel panics during this session |

These figures describe a short, instrumented run. They do not establish long-term stability, full-screen GPU performance or battery life. The first completed display frame was reported at 436.9 ms. [Details and methodology](docs/redesign/engineering.md).

![NI-02 observed temperature maxima](assets/charts/ni02-thermal.svg)

## Architecture

The host uses Fastboot to start temporary images. A GS101 Linux kernel boots an initramfs with PID 1, a supervisor and diagnostics. Drivers connect the display, touch and GPU to the diagnostic interface and USB telemetry. See the [current and planned architecture](docs/redesign/engineering.md).

## Progress

| Stage | Status |
| --- | --- |
| ND45 / ND45-A2 | Native diagnostics and display bring-up |
| NI-01 | Interactive touchscreen tested |
| NI-02 | Power diagnostics and separate hardware GPU tests |
| NI-03 | Full Linux environment in development, physical results not yet claimed |
| NI-04 and beyond | Persistent installation, connectivity and a handheld enclosure are plans |

See the [development story](docs/development-story.md) and [roadmap](ROADMAP.md).

## Start here

This repository contains source and historical reports. The main branch does not contain a ready-to-boot image. Check the [reference device and read-only compatibility check](docs/compatibility.md), then review [documentation](docs/index.md) and [recovery guidance](RECOVERY_PLAN.md). The NI-02 source snapshot is available in the [development branch](https://github.com/sudo403/LinuxPhone/tree/codex/nura-interactive-02). That branch may change.

To explore the repository locally:

```sh
git clone https://github.com/sudo403/LinuxPhone.git
cd LinuxPhone
git submodule update --init linux-gs101
```

See [CONTRIBUTING.md](CONTRIBUTING.md) before submitting changes and [SECURITY.md](SECURITY.md) for vulnerability reporting. Existing audit and recovery documents are historical snapshots and need to be read alongside the newer NI reports.

## Credits

LinuxPhone builds on the [unofficial Pixel 6 Nura port](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial), postmarketOS, the Linux kernel, Mesa, Panfrost and their contributors. LinuxPhone is an independent experiment and is not an official Google, Nura or postmarketOS project. Refer to [SOURCES.md](SOURCES.md), [license texts](oriole-safe-a2/LICENSES/) and individual source files for attribution and license terms.
