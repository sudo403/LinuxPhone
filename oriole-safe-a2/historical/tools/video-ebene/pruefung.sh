#!/bin/sh
# pruefung.sh basis|programm|rest|schalter|stand – Abnahme der Video-Ebene (Zweig video-plane-r337) auf dem Handy, als root.
# Braucht /usr/local/sbin/ebene-test. "basis" mit Vorgaben (video_ebene=0), alles andere mit CMDLINE="gs101_drm.video_ebene=1".
# Rückgabe 0 = bestanden. Jeder Teil startet die Oberfläche am Ende wieder.
D=/sys/kernel/debug/gs101-drm; P=/sys/module/gs101_drm/parameters; T=/usr/local/sbin/ebene-test
fehler=0
pruef() { # pruef <Text> <Befehl …>
	t=$1; shift
	if "$@"; then echo "ok      $t"; else echo "FEHLER  $t"; fehler=$((fehler + 1)); fi
}
hat() { grep -qE "$2" "$D/$1"; }
hat_nicht() { ! grep -qE "$2" "$D/$1"; }
warte() { # warte <Sekunden> <Befehl …>
	n=$1; shift
	while [ "$n" -gt 0 ]; do "$@" && return 0; sleep 1; n=$((n - 1)); done
	return 1
}
oberflaeche() {
	if [ "$1" = aus ]; then systemctl stop oriole-suspend plasma-mobile; sleep 2
	else systemctl start plasma-mobile oriole-suspend; fi
}
ebene_an() { [ "$(cat $P/video_ebene)" = Y ] || { echo "video_ebene ist nicht an: RAM-Start mit CMDLINE=\"gs101_drm.video_ebene=1\""; exit 2; }; }
zaehler() {
	pruef "keine Fehler auf L1" hat dpp1 '^Fehler +0 '
	pruef "keine gesperrte L1" hat_nicht dpp1 'gesperrt'
	pruef "kein Bild ohne Video" hat ebenen '^Bilder ohne Video +0 '
	journalctl -k -b --no-pager | grep -E 'L1 Fehler|L1 gesperrt|SysMMU-Seitenfehler|kein Bildstart|kein Bildende|Bild ohne Video|WARNING:' | grep -v 'pci_pm_suspend+' && {	# bekannte Warnung von bcmdhd
		echo "FEHLER  Meldungen oben"; fehler=$((fehler + 1)); }
}
stand() { cat $D/ebenen $D/dpp1; grep -E 'Zustand|EXTRA|timeouts|Starts' $D/decon; cat /sys/module/gs101_mif/parameters/stand; }

case "$1" in
basis)
	pruef "video_ebene ist aus (Vorgabe)" [ "$(cat $P/video_ebene)" = N ]
	pruef "Fenster 5 liest L0" hat ebenen '^Fenster 5 +Kanal L0'
	pruef "Fenster 4 aus" hat ebenen '^Fenster 4 +aus'
	pruef "Fensterregister nie geschrieben" hat ebenen '^Fenster geschrieben 0'
	pruef "kein DISP-Takt angefasst" hat ebenen 'ACPM-Takt nicht gebraucht'
	pruef "L1 nie eingerichtet" hat dpp1 '^Inits/Ruhe/Stopps +0/'
	pruef "HDR-Block nie benutzt" hat dpp1 '^Kurve +nie benutzt'
	zaehler ;;
programm)
	ebene_an; oberflaeche aus
	for t in "crc nv12 rand skalieren" "drehen farben" "lut kurve" "flips=2000 anaus=200" "takte=100" "ruhe=50"; do
		# shellcheck disable=SC2086
		pruef "ebene-test $t" $T --hz 60 $t
	done
	pruef "ebene-test 90 Hz" $T --hz 90 flips=2000
	zaehler; oberflaeche an ;;
rest)	# Farbkette bleibt auf der Primärebene stehen (Commit "ignore a left over colour pipeline")
	ebene_an; oberflaeche aus
	systemd-run --quiet --unit=rest35 --collect -p StandardOutput=file:/var/log/rest35.log $T --hz 60 kurve=500
	pruef "Video mit Kurve auf Ebene 0" warte 30 hat ebenen '^Ebene 0 +Kanal L1'
	systemctl kill -s KILL rest35; sleep 2
	echo "nach dem Abschuss: $(grep '^Ebene 0' $D/ebenen)"
	oberflaeche an
	pruef "Oberfläche danach wieder auf L0" warte 40 hat ebenen '^Ebene 0 +Kanal L0'
	sleep 5
	pruef "KWin findet eine Anordnung" sh -c '! journalctl -b --since "-60s" --no-pager | grep -q "Failed to find a working output layer"' ;;
schalter)	# Notschalter bei stehendem Bild, dann Tiefschlaf (Commits "let the switches … pass", "give up the clocks …")
	ebene_an; oberflaeche aus
	alt=$(cat /sys/power/suspend_stats/success)
	systemd-run --quiet --unit=schalter35 --collect -p StandardOutput=file:/var/log/schalter35.log $T --hz 60 halten=100
	pruef "Szene steht" warte 30 grep -q 'Szene steht' /var/log/schalter35.log
	sleep 5; echo 0 > $P/video_ebene; echo 1 > $P/bts; sleep 10
	rtcwake -m no -s 30; systemctl suspend -i; sleep 45
	pruef "geschlafen" [ "$(cat /sys/power/suspend_stats/success)" -gt "$alt" ]
	warte 90 sh -c '! systemctl is-active -q schalter35'
	cat /var/log/schalter35.log
	pruef "alle Bilder richtig" grep -qE '^ *ok .*[1-9][0-9]* Bilder, 0 falsche' /var/log/schalter35.log
	echo 1 > $P/video_ebene; echo -1 > $P/bts
	zaehler; oberflaeche an ;;
stand)	stand; exit 0 ;;
*)	sed -n '2,4p' "$0"; exit 2 ;;
esac
stand > "/var/log/stand35-$1.txt" 2>&1
echo "$fehler Fehler, Stand in /var/log/stand35-$1.txt"
[ "$fehler" = 0 ]
