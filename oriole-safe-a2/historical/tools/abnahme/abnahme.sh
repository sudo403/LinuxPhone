#!/bin/sh
# abnahme.sh <pkgrel> [ram] [Optionen für geraet.py]: Geräteprüfung eines Kernels in einem Lauf (Issue #23).
# abnahme.sh jetzt [Optionen für geraet.py]: dieselbe Prüfung für das laufende System, z. B. nach einem Update oder Rückweg;
#   Bericht dann in stock/pruefung/<Zeit>/.
#   ram   vorher r<pkgrel> mit Rettungsmarke im RAM starten (scripts/ram-boot.sh; dieselben Variablen: APK_DIR, FDE_TESTKEY, CMDLINE, KVER)
#   ohne  prüft den Kernel, der gerade läuft
# Beispiele: APK_DIR=… FDE_TESTKEY=… abnahme.sh 940 ram        abnahme.sh 331 --ohne deep        abnahme.sh 331 --nur netz,kamera
# Bericht: stock/haupt-r<pkgrel>/abnahme.md (Rückgabewert 0 = alles bestanden). Flasht nie: danach oriole-upgrade bzw. ram-boot.sh … flash.
R=${1:?pkgrel oder „jetzt“ fehlt}; shift
HIER=$(cd "$(dirname "$0")" && pwd); WURZEL=$HIER/../..; Z=$WURZEL/stock/haupt-r$R; H=user@172.16.42.1
[ -n "$PIN" ] || { . ~/.config/pixel6/geheim.env && PIN=$PIXEL6_PIN; }; export PIN
S="ssh -o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=5 -o ServerAliveCountMax=3 -i $HOME/.ssh/pixel6"
su_() { printf '%s\n' "$PIN" | timeout "${T:-60}" $S $H "sudo -S -p '' sh -c '$1' 2>&1"; }      # $1 ohne einfache Anführungszeichen
if [ "$R" = jetzt ]; then
  [ "$1" != ram ] || { echo "„ram“ braucht eine Kernelnummer"; exit 2; }
  R=$($S $H uname -r) || { echo "Handy nicht erreichbar"; exit 2; }
  R=${R##*-r}; Z=$WURZEL/stock/pruefung/$(date +%Y%m%d-%H%M)
fi
mkdir -p "$Z"
if [ "$1" = ram ]; then
  shift; set -- --ram "$@"
  su_ "touch /var/lib/oriole-test-boot && sync" || { echo "Handy nicht erreichbar"; exit 2; }
  timeout 600 sh "$WURZEL/scripts/ram-boot.sh" "$R" || { echo "RAM-Start gescheitert"; exit 2; }
  # Module der geflashten Kernel zurücklegen, apk hat sie mit dem Testpaket entfernt (sonst startet der Rückfall ohne Module)
  su_ "cd /var/lib/oriole-kernel/keep && for d in *; do [ -d /usr/lib/modules/\$d ] || { cp -a \$d /usr/lib/modules/ && depmod \$d && echo Module \$d zurückgelegt; }; done; sync"
  i=0; until su_ "journalctl -b -o cat --no-pager -t oriole-test-boot" | grep -q "USB set up"; do i=$((i + 1)); [ $i -lt 40 ] || { echo "Rettungsmarke nicht abgelöst"; exit 2; }; sleep 5; done
fi
L=$($S $H uname -r) || { echo "Handy nicht erreichbar"; exit 2; }
case $L in *-r$R) ;; *) echo "Es läuft $L, nicht r$R"; exit 2 ;; esac
scp -q -i ~/.ssh/pixel6 "$HIER/geraet.py" "$WURZEL/tools/cputakt/taktprobe.py" $H:/tmp/ || exit 2
su_ "install -d /var/tmp/abnahme-r$R && install -m 644 /tmp/geraet.py /tmp/taktprobe.py /var/tmp/abnahme-r$R/ && rm /tmp/geraet.py /tmp/taktprobe.py; systemctl stop abnahme 2>/dev/null; systemctl reset-failed abnahme 2>/dev/null
     rm -f /var/tmp/abnahme-r$R/lauf.log /var/tmp/abnahme-r$R/bericht.md /var/tmp/abnahme-r$R/bericht.json; sync   # sonst gilt das ENDE des vorigen Laufs
     systemd-run -q --unit=abnahme -p StandardOutput=file:/var/tmp/abnahme-r$R/lauf.log -p StandardError=inherit \
       systemd-inhibit --what=sleep:idle --who=abnahme --why=Kernelpruefung python3 -u /var/tmp/abnahme-r$R/geraet.py --ziel /var/tmp/abnahme-r$R/bericht $*" || exit 2
echo "Prüfung läuft, USB fällt dabei mehrmals kurz weg"
t0=$(date +%s); still=$t0; n=0
while :; do
  sleep 4
  if a=$(timeout 15 $S $H "cat /var/tmp/abnahme-r$R/lauf.log; uname -r" 2>/dev/null) && [ -n "$a" ]; then
    still=$(date +%s); l=$(printf '%s\n' "$a" | sed '$d'); m=$(printf '%s\n' "$l" | grep -c .)
    [ "$m" -gt $n ] && { printf '%s\n' "$l" | tail -n +$((n + 1)); n=$m; }
    [ "$(printf '%s\n' "$a" | tail -1)" = "$L" ] || { echo "ABGESTÜRZT: jetzt läuft $(printf '%s\n' "$a" | tail -1)"; break; }
    printf '%s\n' "$l" | grep -q '^ENDE' && break
    # Dienst weg ohne ENDE: das Skript selbst ist gescheitert
    [ "$($S $H systemctl is-active abnahme 2>/dev/null)" = active ] || { sleep 2; $S $H "grep -q ^ENDE /var/tmp/abnahme-r$R/lauf.log" || { echo "Prüfung abgebrochen"; break; }; }
  fi
  j=$(date +%s)
  [ $((j - still)) -lt 300 ] || { echo "Seit 5 min keine Antwort. Letzter Stand siehe oben; ist das Handy zurück: scp $H:/var/tmp/abnahme-r$R/bericht.md"; exit 3; }
  [ $((j - t0)) -lt 1800 ] || { echo "Zeitgrenze von 30 min"; break; }
done
scp -q -i ~/.ssh/pixel6 "$H:/var/tmp/abnahme-r$R/bericht.md" "$Z/abnahme.md" && scp -q -i ~/.ssh/pixel6 "$H:/var/tmp/abnahme-r$R/bericht.json" "$Z/abnahme.json"
echo "Bericht: $Z/abnahme.md"
printf '%s\n' "$l" | grep -q '^ENDE bestanden'
