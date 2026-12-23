#!/bin/sh
# fde-pin-probe.sh HOOK: Abnahme Verschlüsselung (#10 V9) im laufenden System, ohne Neustart und ohne den echten
# PIN-Platz: Probe-Container (64 MiB Datei, Loop) mit Notfall-Passwort und PIN 2468 auf dem Weaver-Testplatz 62,
# dann die PIN-Schleife des Hooks (HOOK = 50-oriole-fde.sh, Zeilen ab "n=0" bis "done", wörtlich) mit einem Ersatz
# für unl0kr, der die angezeigte Meldung mitschreibt und nacheinander die Eingaben aus $EINGABEN liefert.
# Prüft: Meldungen bei falscher PIN und Wartezeit des Titan M2, Notfall-Passwort geht nicht an den Titan (0.1.2),
# richtige PIN öffnet. Als root. Protokoll auf stdout.
# Erwartung nach der Titan-Firmware (REA 2026-12-19, docs/e/2026-12-19-titan-weaver-drosselung.md): ein falscher
# Schlüssel, den der Chip noch kennt, zählt nicht erneut (die Wiederholung von 1111 bleibt ohne Folgen); der 5.
# verschiedene falsche Schlüssel gibt 60 s Wartezeit, der Versuch danach wird mit THROTTLE abgewiesen
# ("Too many attempts"), nach dem Warten öffnet die richtige PIN. Bis 2026-12-19 nahm das Skript sechsmal
# dieselbe falsche PIN – daher die Fehldeutung „Titan drosselt nicht“ (Issue #31).
set -u
HOOK=$1; T=/var/tmp/fde-pin-probe; WSLOT=62; PIN=2468; NOTFALL="probe-notfall-$(date +%s)"
rm -rf $T; mkdir -p $T/bin
dd if=/dev/zero of=$T/probe.img bs=1M count=64 2>/dev/null
L=$(losetup -f --show $T/probe.img) || exit 1
aufraeumen() { [ -e /dev/mapper/fdeprobe ] && oriole-fde close fdeprobe; losetup -d $L; rm -rf $T; }
trap aufraeumen EXIT
echo "$NOTFALL" | oriole-fde format $L || exit 1
printf '%s\n%s\n' "$NOTFALL" "$PIN" | oriole-fde enroll $L $WSLOT || exit 1
oriole-fde status $L
# Ersatz für unl0kr: Meldung mitschreiben, nächste Eingabe ausgeben
cat > $T/bin/unl0kr <<EOF
#!/bin/sh
[ "\$1" = -m ] && echo "  Anzeige: \$2" >&2
n=\$(cat $T/zaehler 2>/dev/null || echo 1)
e=\$(sed -n "\${n}p" $T/eingaben)
echo \$((n + 1)) > $T/zaehler
[ "\$e" = WARTEN ] && { w=\$(cat /run/oriole-fde.wait 2>/dev/null || echo 0); echo "  (warte \$w s)" >&2; sleep "\$w"; e=$PIN; }
echo "  Eingabe: \$e" >&2
echo "\$e"
EOF
chmod +x $T/bin/unl0kr
log() { echo "  hook: $*" >&2; }
# Eingaben: Notfall-Passwort einer anderen Länge (falsch, darf den Titan nicht erreichen), 1111 zweimal (zählt einmal),
# vier weitere verschiedene falsche PINs (der 5. Fehlversuch → 60 s), eine sechste während der Wartezeit (THROTTLE),
# dann warten + richtige PIN
{ echo "kein-pin-falsches-passwort"; echo 1111; echo 1111; for p in 1112 1113 1114 1115 1116; do echo $p; done; echo WARTEN; } > $T/eingaben
dev=$L
sed -n '/^n=0$/,/^done$/p' "$HOOK" | sed 's|/dev/mapper/root|/dev/mapper/fdeprobe|g; s|open "\$dev" root|open "$dev" fdeprobe|' > $T/schleife.sh
grep -q fdeprobe $T/schleife.sh || { echo "Schleife nicht gefunden"; exit 1; }
rm -f /run/oriole-fde.wait
echo "== PIN-Schleife des Hooks"
PATH=$T/bin:$PATH . $T/schleife.sh
echo "== Restwartezeit Platz $WSLOT laut GetTimeout: $(oriole-weaver timeout $WSLOT 2>&1) ms (nach der richtigen PIN 0)"
echo "== nach der Schleife: $( [ -e /dev/mapper/fdeprobe ] && echo offen || echo zu)"
oriole-fde close fdeprobe
echo "== Notfall-Passwort öffnet:"
echo "$NOTFALL" | oriole-fde open $L fdeprobe && echo "  ja" && oriole-fde close fdeprobe
