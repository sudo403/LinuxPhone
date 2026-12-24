# Engineering notes

## Evidence and limits

On 24 December 2026, NI-01 ran an interactive RAM environment on a physical Pixel 6. The session recorded five simultaneous contacts and ten available slots. The UI rendered in software. Host collection was interrupted after USB disconnected, so a post-boot Android comparison was unavailable.

NI-02 ran for 182.05 seconds, with 181 sequential telemetry reports and 23 framebuffer screenshots received over USB. Two hardware GPU diagnostic runs each verified twelve changing-colour frames by reading the FBO. Panfrost recorded 96 completed jobs and no GPU or MMU faults in the received kernel log. Framebuffer captures show rendered buffers and are not photographs of the panel.

The interface remained software-rendered. A mode reset caused two requested GLES benchmark runs to be rejected before execution. Two CPU tests used 256 × 256 frames, so their results do not represent full-screen GPU performance. GUI restarts were zero and no kernel panic was observed in the received records. This short experiment does not establish long-term stability.

Android USB reappeared after the NI-02 exit, but an unauthorized ADB response interrupted automatic comparison. Boot completion, slot and verified-boot state after the test were not verified. Battery cycle interpretation and USB charging limits remain unresolved.

## NI-02 path

```mermaid
flowchart LR
 Host[Host computer] -->|USB Fastboot| Images[Temporary boot images]
 Images --> Kernel[GS101 Linux kernel]
 Kernel --> Init[Initramfs and PID 1]
 Init --> Supervisor[Supervisor]
 Supervisor --> UI[Diagnostic UI]
 Kernel --> DRM[DRM/KMS display]
 Kernel --> Touch[Touch input]
 Kernel --> GPU[Panfrost GPU driver]
 GPU --> Mesa[Mesa and EGL diagnostic]
 Touch --> UI
 UI --> DRM
 Supervisor -->|USB CDC ACM| Host
```

The UI uses software rendering. Mesa and Panfrost were used for the separate hardware diagnostic.

## Planned direction

```mermaid
flowchart LR
 Kernel[GS101 Linux kernel] --> Root[SquashFS and OverlayFS]
 Root --> Systemd[systemd]
 Systemd --> Wayland[Wayland / Phoc]
 Wayland --> Phosh[Phosh]
 Phosh --> Apps[Linux applications]
 Systemd --> USB[USB networking and SSH]
```

NI-03 is development work. The diagram is a target architecture and does not assert physical verification. Wi-Fi, Bluetooth, audio, telephony, cameras, suspend, persistent installation and external input remain later goals requiring device-specific testing.

## Attribution

LinuxPhone builds on the community's Nura and postmarketOS work and the unofficial Pixel 6 port linked in the repository sources. The Linux kernel, Mesa, Panfrost and Phosh are developed by their respective communities. LinuxPhone's experiments adapt and test that work on the reference device. Neither Google nor the upstream projects endorse this repository.
