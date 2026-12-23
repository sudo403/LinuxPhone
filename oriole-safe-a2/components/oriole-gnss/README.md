# oriole-gnss

GPS for the Google Pixel 6 (`google-oriole`) on Linux, using Broadcom's own GNSS chain from the stock image.

Part of the unofficial [Pixel 6 port of Nura (formerly postmarketOS)](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial). Issues go to the main project.

> [!IMPORTANT]
> Code and text in this repository were written largely with AI (Claude). Nura and postmarketOS
> [do not accept AI-generated contributions](https://docs.nura.eco/policies-and-processes/development/ai-policy.html):
> do not submit anything from here to them, not even in parts or rewritten, and do not ask them for help with it.
> This is not an official project of Nura, postmarketOS or Google.

## What it does

- Runs Broadcom's GNSS chain from the stock image (`lhd`, `gpsd`, plus `scd` for SUPL) in a small bionic chroot,
  on demand: systemd socket activation starts it when GeoClue connects to `/run/gnss-share.sock`, and it stops
  again after 60 s without a client.
- Replaces Android's `logd` write socket (`logdw_receiver.py`): the NMEA sentences that `gpsd` logs are
  extracted and fed to GeoClue (`nmea-socket`). The last position is stored (at most once a minute) and injected at
  the next start.
- Downloads the Broadcom LTO assistance data (`gnss-oriole-lto`, daily timer) like Android's PSDS download:
  under a sleep inhibitor, for at most 60 s, with an exponential backoff (5 min up to 4 h) after failures.
- SUPL assistance via `supl.google.com` (MS_BASED), resolved outside the chroot.

## Private parts (not included)

The chain needs files that are proprietary and are therefore **not** in this repository. You have to assemble them yourself:

- an Android root (`/usr/lib/gnss-oriole/root`) with `lhd`, `gpsd`, `scd`, `vndservicemanager`, `gps.default.so`, their
  libraries, Broadcom's configuration and certificate (`gps.xml`, `lhd.conf`, `gps.cer`), taken from the official
  [factory image](https://developers.google.com/android/images) (`/vendor`, `/system`), plus the helpers built from
  `tools/gnss-bridge` (see there);
- a SELinux policy stub (`/usr/lib/gnss-oriole/dummy.pol`) that is loaded into selinuxfs so that the Android programs do not
  get denied; it is derived from the stock SELinux policy.

Both stay out of this repository for licensing reasons. The scripts expect them at the paths above.

## Install

```sh
make check
make install DESTDIR=/tmp/pkg        # PREFIX=/usr, LIBDIR, SYSCONFDIR are adjustable
```

Installs the programs to `/usr/lib/gnss-oriole/`, the units to `/usr/lib/systemd/system` (socket and LTO timer are enabled by
symlink), the GeoClue configuration to `/etc/geoclue/conf.d/90-oriole-gnss.conf` and the tmpfiles entry for
`/var/lib/gnss-oriole`. Depends on `python3`, `geoclue`, `ca-certificates`.

Settings (environment of `gnss-oriole.service` via drop-in):

| Variable | Meaning |
|---|---|
| `GNSS_SUPL=off` | no SUPL (STANDALONE) |
| `GNSS_LOG=full` | full log of the chain to `/var/lib/gnss-oriole/log/`, diagnostic `/vendor/etc/gnss/gps-diagnose.xml` (must exist in the private root) |
| `FALLBACK_POSITION` (in `/etc/gnss-oriole.conf`) | "latitude longitude accuracy" used if no last position is stored |

## Turning it off

- GPS completely: `systemctl mask --now gnss-oriole.socket`
- Without SUPL: drop-in for `gnss-oriole.service` with `Environment=GNSS_SUPL=off`

## Documentation

German notes in the main project:

- [Spike: Broadcom chain on Linux](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/gps/2026-10-14-gps-spike.md)
- [Ledger G.1](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/gps/2026-10-14-g1-ledger.md)
- [SUPL spike](https://github.com/Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial/blob/main/docs/gps/2026-10-16-supl-spike.md)

## License

GPL-3.0-or-later, see `LICENSE`, except the C helpers in `tools/gnss-bridge/`, which are GPL-2.0 as stated in
their SPDX lines.
