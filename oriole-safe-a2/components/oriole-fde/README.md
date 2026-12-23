# oriole-fde

Pixel 6 disk encryption like Android: UFS inline encryption (FMP), PIN protected by the Titan M2 (Weaver)

Part of the unofficial [Pixel 6 port of Nura (formerly postmarketOS)](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial). Issues and questions go to the
[main project](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/issues).

> [!IMPORTANT]
> Code and text in this repository were written largely with AI (Claude). Nura and postmarketOS
> [do not accept AI-generated contributions](https://docs.nura.eco/policies-and-processes/development/ai-policy.html):
> do not submit anything from here to them, not even in parts or rewritten, and do not ask them for help with it.
> This is not an official project of Nura, postmarketOS or Google.

## What it does

oriole-fde encrypts the root partition of the Pixel 6 the way Android does: the PIN is protected by the Titan M2 and
the data is encrypted by the UFS inline crypto engine (FMP).

- The LUKS2 header is used **only for its key slots**. The data path does not go through dm-crypt but through
  `dm-inlinecrypt` on the UFS inline crypto engine, with a fallback to `dm-crypt` if the disk cannot do
  AES-256-XTS inline (or with `oriole_fde.inline=0` on the kernel command line). Both use the identical on-disk
  format: `aes-xts-plain64`, 4096-byte sectors, `iv_large_sectors`. **Never open the container with plain
  `cryptsetup open`**: it would not set `iv_large_sectors` and return garbage.
- Key chain: PIN -> scrypt (N=2^11, r=2^3, p=2^1, 16-byte salt from the LUKS2 token) -> Weaver read in the Titan M2
  (the Titan throttles wrong attempts) -> HMAC-SHA256 chain -> LUKS2 key slot. A recovery passphrase (at least 12
  characters) sits in key slot 0 and also works if the Titan M2 is unavailable.
- The container is marked by LUKS2 label `pmOS_root` and subsystem `oriole-inline`; the PIN slot is described by a
  LUKS2 token of type `oriole-weaver`.

## Commands

```
oriole-fde format DEV                      stdin: recovery passphrase
oriole-fde enroll DEV WSLOT                stdin: line 1 existing secret (recovery passphrase or PIN), line 2 new PIN
oriole-fde add-keyfile DEV FILE            stdin: existing secret (key slot for a key file, for testing)
oriole-fde open DEV NAME [--keyfile FILE]  stdin: PIN or recovery passphrase
oriole-fde close NAME
oriole-fde status DEV
```

`open` exits with 0 (open), 2 (wrong PIN or passphrase), 3 (throttled by the Titan M2) or 1 (error). The throttle time
is left in `/run/oriole-fde.wait`. For a partition of a loop device (postmarketOS maps `userdata` as `loop0p2`) the
mapping is created directly on the device behind the loop, otherwise FMP cannot reach the data.

Debug tools:

```
oriole-weaver config | read SLOT KEYHEX | write SLOT KEYHEX VALUEHEX | erase SLOT
oriole-fde-charging start | image FILE.ppm PERCENT [charging [line]]
```

`oriole-fde-charging start` takes over the display and must only be run in the initramfs of the phone; `image`
renders the picture to a PPM file on any machine.

## Initramfs flow

The package installs a mkinitfs hook (`50-oriole-fde.sh`), a files list, a modules list, a modprobe configuration and
a unl0kr configuration (German keyboard). The hook runs after the root partitions are mounted and before
postmarketOS unlocks the root itself:

1. Find a LUKS partition with an `oriole-inline` container; otherwise do nothing.
2. Load `exynos_mailbox`, `gsa_aoc` and `gs101_drm` itself, after `/hooks/00-enable-fb.sh`. udev must not load them
   earlier (they are blacklisted in the initramfs by `initramfs-modprobe.conf`): loading them before that script
   hangs the phone. Wait for `/dev/gsc0`, the display and the touch screen.
3. `udevadm settle` before unl0kr starts, otherwise libinput sees the touch device twice and every tap arrives twice.
4. If the phone was started powered off on a cable (`androidboot.mode=charger`), show the charging display first
   (`oriole-fde-charging`). Holding the power button for 2 s continues with the PIN prompt.
5. Ask for the PIN with unl0kr and pipe it into `oriole-fde open DEV root`; show messages for wrong PIN and throttle
   time and repeat until `/dev/mapper/root` exists. postmarketOS then finds the root already open.

## Requirements

- Kernel [linux-gs101](https://github.com/Rocho-EL-Locho/linux-gs101) 7.3.9-r327 or later (`/dev/gsc0` for the Titan M2,
  FMP inline encryption).
- Build: libcryptsetup, libdevmapper (lvm2) and OpenSSL development files. Runtime: `unl0kr`, `cryptsetup`, `blkid`.
- `make` builds into `bin/`, `make install` honours `DESTDIR` and `PREFIX` (default `/usr`), `make check` compiles with
  `-Wall -Wextra -Werror` and syntax-checks the hook. `tools/glyphs.py` (needs pycairo) regenerates `src/glyphs.h`.

## Safety

- Only the Nugget version and device id calls and the Weaver app (app 3) of the Titan M2 are used. The kernel refuses
  all other calls. Never send others (firmware update, reboot, factory reset, storage writes) from your own tools.
- Wrong Weaver keys increase the throttle time of the slot in the chip. Test with a wrong key only on a spare slot.
  The chip counts a wrong key only once while it remembers it (up to the last 16), so test throttling with
  different wrong keys.
- `/oriole-fde-test.key`, `/oriole-fde-test.fallback` and `/oriole-fde-test.charging` are test files for RAM test
  images only. A test key in the flashed initramfs would bypass the PIN.

## Do not use /etc/crypttab

Do not list the root partition in `/etc/crypttab`. systemd's cryptsetup generator makes `dev-mapper-root.device`
require the instance `root` of `systemd-cryptsetup@.service` (also with `noauto`). That service does not recognise the dm-inlinecrypt
mapping as an active volume, asks for a passphrase through Plymouth and stops the boot without a timeout. The
postmarketOS initramfs finds the root through its LUKS label `pmOS_root` or the UUID on the kernel command line.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE), unless a file says otherwise.
