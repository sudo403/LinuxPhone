#!/bin/sh
# ram-boot.sh <pkgrel> [flash]: Kernelpaket r<pkgrel> aufs Handy spielen, dort erzeugte Abbilder nach
# stock/haupt-r<pkgrel>/ holen (Hashvergleich), in den Bootloader neu starten und im RAM booten.
# Mit "flash": statt RAM-Boot boot/vendor_boot des aktiven Slots (a oder b, seit 2026-12-18 beide eingerichtet) schreiben (nur nach bestandener RAM-Abnahme) und neu starten.
# Handy-sudo-PIN in $PIN (nicht im Repo). Kernelversion in $KVER (Vorgabe 7.3.9; bis r322 7.3). Außerhalb der Sandbox ausführen (fastboot).
# Verschlüsselte Wurzel (oriole-fde): FDE_TESTKEY=<Schlüsseldatei> hängt nur ans RAM-Abbild den Testschlüssel an
# (scripts/fde-testschluessel.py), damit der Start ohne PIN durchläuft; beim Flashen nie.
# Zusätzliche Kernel-Parameter nur für den RAM-Start: CMDLINE="gs101_drm.video_ebene=1" (scripts/bootimg-cmdline.py).
set -e
R=$1; V=${KVER:-7.3.9}; H=user@172.16.42.1; D=$(dirname "$0")/../stock/haupt-r$R
A=${APK_DIR:-$HOME/.local/var/pmbootstrap/packages/edge/aarch64}/linux-postmarketos-gs101-$V-r$R.apk
# PIN über stdin, damit sie in keiner Prozessliste steht
su_() { printf '%s\n' "$PIN" | timeout 240 ssh -o ServerAliveInterval=5 -o ServerAliveCountMax=3 $H "sudo -S -p '' sh -c '$1' 2>&1"; }
if [ "$2" != flash ]; then
  scp -q -l 48000 "$A" $H:kt/
  su_ "apk add --no-network --allow-untrusted /home/user/kt/linux-postmarketos-gs101-$V-r$R.apk | tail -1"
  # apk kann trotz Dateiangabe eine andere Fassung nehmen (2026-12-17: r315 verlangt, r314 installiert -> Start ohne Module)
  ist=$(ssh $H "apk list -I 2>/dev/null" | grep -o "^linux-postmarketos-gs101-[0-9.]*-r[0-9]*")
  [ "$ist" = "linux-postmarketos-gs101-$V-r$R" ] || { echo "INSTALLIERT IST $ist"; exit 1; }
  mkdir -p "$D"; scp -q $H:/boot/boot.img $H:/boot/vendor_boot.img "$D/"
  a=$(su_ "sha256sum /boot/boot.img /boot/vendor_boot.img" | cut -c1-64 | tr '\n' ' ')
  b=$(sha256sum "$D/boot.img" "$D/vendor_boot.img" | cut -c1-64 | tr '\n' ' ')
  [ "$a" = "$b" ] || { echo "HASH UNGLEICH"; exit 1; }
  echo "Abbilder: $b"
fi
pgrep -a fastboot && { echo "fastboot läuft noch"; exit 1; }
su_ "systemctl reboot --reboot-argument=bootloader" || true
until timeout 5 fastboot devices 2>/dev/null | grep -q SERIENNUMMER; do sleep 2; done
S=$(timeout 30 fastboot getvar current-slot 2>&1 | head -1 | sed -n "s/^current-slot: \([ab]\)$/\1/p")
[ -n "$S" ] || { echo "aktiver Slot unbekannt"; exit 1; }
echo "aktiver Slot: $S"
if [ "$2" = flash ]; then
  timeout 120 fastboot flash boot_$S "$D/boot.img" 2>&1 | grep -E "OKAY|FAIL"
  timeout 120 fastboot flash vendor_boot_$S "$D/vendor_boot.img" 2>&1 | grep -E "OKAY|FAIL"
  timeout 30 fastboot reboot 2>&1 | tail -1
else
  VB="$D/vendor_boot.img"
  if [ -n "$FDE_TESTKEY" ]; then
    VB="$D/vendor_boot-testschluessel.img"
    python3 "$(dirname "$0")/fde-testschluessel.py" "$D/vendor_boot.img" "$FDE_TESTKEY" "$VB" || exit 1
  fi
  B="$D/boot.img"
  if [ -n "$CMDLINE" ]; then
    B="$D/boot-cmdline.img"
    python3 "$(dirname "$0")/bootimg-cmdline.py" "$D/boot.img" "$B" "$CMDLINE" || exit 1
  fi
  timeout 60 fastboot stage "$VB" 2>&1 | tail -1
  timeout 60 fastboot boot "$B" 2>&1 | tail -1
fi
until timeout 6 ssh -o ConnectTimeout=4 $H true 2>/dev/null; do sleep 4; done
ssh $H 'uname -v; apk info -v 2>/dev/null | grep linux-postmarketos-gs101'; date +%T
