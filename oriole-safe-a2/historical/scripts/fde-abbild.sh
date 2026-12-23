#!/bin/sh
# fde-abbild.sh – Verschlüsselung (#10) V8, Schritt 2: aus dem unverschlüsselten pmbootstrap-Abbild ein verschlüsseltes
# userdata-Abbild bauen (als root auf zweitrechner; pmbootstrap install muss vorher gelaufen sein).
#
#   fde-abbild.sh QUELLE.img ZIEL.img VORLAEUFIG.pass TESTSCHLUESSEL AUTHORIZED_KEYS
#
# - Partitionstabelle wie QUELLE (4096-Byte-Sektoren), p2 aber bis zum Ende von userdata (USERDATA_BYTES).
# - p1 (/boot) unverändert übernommen.
# - p2: LUKS2 (aes-xts-plain64, 512-Bit-Schlüssel, 4096-Byte-Sektoren, Label pmOS_root, Subsystem oriole-inline)
#   mit der UUID der bisherigen ext4-Wurzel – die Boot-Abbilder suchen genau diese (pmos_root_uuid). Platz 0 =
#   vorläufiges Notfall-Passwort (der Nutzer ersetzt es am Handy), weiterer Platz = Testschlüssel (nur RAM-Starts).
#   Die ext4 bekommt eine neue UUID; /etc/fstab nennt /dev/mapper/root (wie pmbootstraps eigene Verschlüsselung), damit
#   boot-deploy keine Root-UUID auf die Kernel-Zeile schreibt und das Initramfs über das Label pmOS_root sucht.
#   KEINE /etc/crypttab: systemd hängt sonst systemd-cryptsetup für root an /dev/mapper/root, das unsere
#   inlinecrypt-Abbildung nicht erkennt, über Plymouth nach einem Passwort fragt und den Start ewig aufhält (2026-12-19).
#   Dazu authorized_keys für user.
# - Daten über `oriole-fde open` (hier ohne FMP: dm-crypt, gleiches Format) hineinkopiert; die ext4 wächst beim ersten
#   Start (resize_root_filesystem des Initramfs) auf die volle Größe.
# - Am Ende ZIEL.img als Sparse-Abbild ZIEL.simg für fastboot.
set -eu
Q=$1 Z=$2 PASS=$3 KEY=$4 AK=$5
USERDATA_BYTES=${USERDATA_BYTES:-118398996480}
FDE=${FDE:-/home/user/oriole-fde-host/bin/oriole-fde}
[ "$(id -u)" = 0 ] || { echo "als root"; exit 1; }
[ -x "$FDE" ] || { echo "oriole-fde fehlt: $FDE"; exit 1; }
for f in "$Q" "$PASS" "$KEY" "$AK"; do [ -s "$f" ] || { echo "fehlt: $f"; exit 1; }; done

aufraeumen() {
	set +e
	umount /tmp/fde-wurzel 2>/dev/null
	dmsetup remove fdeabbild 2>/dev/null
	[ -n "${LZ2:-}" ] && losetup -d "$LZ2"
	[ -n "${LZ:-}" ] && losetup -d "$LZ"
	[ -n "${LQ:-}" ] && losetup -d "$LQ"
}
trap aufraeumen EXIT

echo "== Quelle einbinden"
LQ=$(losetup --show -Pf -b 4096 "$Q")
QB=${LQ}p1 QR=${LQ}p2
U=$(blkid -s UUID -o value "$QR")
[ "$(blkid -s TYPE -o value "$QR")" = ext4 ] || { echo "p2 ist keine ext4"; exit 1; }
echo "Wurzel-UUID $U"

echo "== Ziel anlegen ($USERDATA_BYTES Bytes, dünn)"
rm -f "$Z"
truncate -s "$USERDATA_BYTES" "$Z"
LZ=$(losetup --show -f -b 4096 "$Z")
# Tabelle übernehmen, p2 bis zum Ende (Größe weglassen), GPT-Kopie am Ende neu
sfdisk -d "$LQ" | grep -v -E '^(last-lba|first-lba):' | sed -E '/'"$(basename "$QR")"' :/ s/, *size= *[0-9]+//' > /tmp/fde-tabelle
cat /tmp/fde-tabelle
sfdisk --no-reread "$LZ" < /tmp/fde-tabelle
losetup -d "$LZ"; LZ=
LZ=$(losetup --show -Pf -b 4096 "$Z")
ZB=${LZ}p1 ZR=${LZ}p2
sleep 1

echo "== /boot kopieren"
dd if="$QB" of="$ZB" bs=4M conv=fsync status=none

echo "== Wurzel vorbereiten (neue ext4-UUID, fstab, crypttab, authorized_keys)"
e2fsck -fy "$QR" >/dev/null || [ $? -le 1 ]
tune2fs -U random "$QR" >/dev/null
UN=$(blkid -s UUID -o value "$QR")
mkdir -p /tmp/fde-wurzel
mount "$QR" /tmp/fde-wurzel
W=/tmp/fde-wurzel
grep -q "$U" "$W/etc/fstab" || { echo "fstab nennt $U nicht:"; cat "$W/etc/fstab"; exit 1; }
sed -i "s|^UUID=$U |/dev/mapper/root |" "$W/etc/fstab"
rm -f "$W/etc/crypttab"
install -d -m 700 -o 10000 -g 10000 "$W/home/user/.ssh" 2>/dev/null || install -d -m 700 "$W/home/user/.ssh"
cat "$AK" >> "$W/home/user/.ssh/authorized_keys"
OWN=$(stat -c %u:%g "$W/home/user")
chown -R "$OWN" "$W/home/user/.ssh"; chmod 600 "$W/home/user/.ssh/authorized_keys"
cat "$W/etc/fstab"
umount "$W"
e2fsck -fy "$QR" >/dev/null || [ $? -le 1 ]

echo "== Container (LUKS2, UUID $U)"
# Platz 0 vorläufig, billige Ableitung: der Nutzer ersetzt ihn am Handy (cryptsetup misst dort neu)
cryptsetup luksFormat -q --type luks2 --cipher aes-xts-plain64 --key-size 512 --sector-size 4096 \
	--label pmOS_root --subsystem oriole-inline --uuid "$U" --pbkdf pbkdf2 --pbkdf-force-iterations 1000 \
	--key-slot 0 --key-file "$PASS" "$ZR"
cryptsetup luksAddKey -q --pbkdf pbkdf2 --pbkdf-force-iterations 1000 --key-file "$PASS" --new-keyfile "$KEY" "$ZR"
# oriole-fde bildet nur ganze Geräte direkt ab: eigenes Loop-Gerät für p2 (ohne Teilpartition im Namen)
START=$(cat /sys/block/$(basename "$LZ")/$(basename "$ZR")/start)    # in 512-Byte-Einheiten
SIZE=$(cat /sys/block/$(basename "$LZ")/$(basename "$ZR")/size)
LZ2=$(losetup --show -f -b 4096 -o $((START * 512)) --sizelimit $((SIZE * 512)) "$Z")
"$FDE" status "$LZ2"
"$FDE" open "$LZ2" fdeabbild --keyfile "$KEY" </dev/null
dmsetup table fdeabbild | awk '{print $1, $2, $3, $5, $6, $7, $8, $9, $10, $11, $12}'

echo "== Wurzel hineinkopieren"
QSIZE=$(blockdev --getsize64 "$QR")
DSIZE=$(blockdev --getsize64 /dev/mapper/fdeabbild)
[ "$QSIZE" -le "$DSIZE" ] || { echo "Ziel zu klein"; exit 1; }
dd if="$QR" of=/dev/mapper/fdeabbild bs=4M conv=fsync status=progress
cmp -n "$QSIZE" "$QR" /dev/mapper/fdeabbild && echo "Wurzel im Container gleich der Quelle"
e2fsck -fn /dev/mapper/fdeabbild >/dev/null && echo "e2fsck im Container ohne Fehler"
dmsetup remove fdeabbild
losetup -d "$LZ2"; LZ2=
"$FDE" status "$ZR"
cryptsetup luksDump "$ZR" | grep -E 'UUID|Label|Subsystem|sector|^  [0-9]+: luks2'

echo "== Sparse-Abbild"
losetup -d "$LZ"; LZ=
losetup -d "$LQ"; LQ=
img2simg "$Z" "${Z%.img}.simg"
ls -la "$Z" "${Z%.img}.simg"
du -h "$Z"
