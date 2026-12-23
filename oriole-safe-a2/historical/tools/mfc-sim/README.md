# MFC-Nachbildung für die virtuelle Maschine

Prüft die V4L2-Seite des Videocodec-Treibers `gs101-mfc` (linux-gs101) ohne Handy.
Sie ersetzt nur die Hardware: Der Treiber wird unverändert für x86 übersetzt.

- `mfc-sim.c` – Register im Speicher, Stromdomäne (meldet jeden Zugriff ohne Strom als
  `SIM-BUG`), Interrupt; `sim-shim.h` lenkt die Zugriffe des Treibers dorthin um.
- `fw-sim.c` – die „Firmware“: beantwortet die Befehle und dekodiert mit libavcodec.
  Fehler zum Üben über Umgebungsvariablen: `FW_HANG=n`, `FW_EXC=n`, `FW_ERR=n`, `FW_WARN=n`
  (jeweils beim n-ten Bild), `FW_ERRFROM=n`, `FW_DELAY=µs`.
- `vm.sh TEST [Kernelparameter]` – startet qemu mit dem Wirtssystem als Wurzel (nur lesend).
- `videos.sh` – Testvideos und Sollwerte; `t-*.sh` – die Tests (ffmpeg, GStreamer, Springen,
  Größenwechsel, Fehler, Schlaf, Parallelbetrieb, `v4l2-compliance`). `t-erst.sh` prüft den ersten Start mit neuen
  Zielpuffern (nur ein `INIT_BUFFERS` je Kopf), `t-neu.sh` ruft `v4l2-client` auf.
- `t-schleife.sh` – Schleife und Springen, während der Client Bilder festhält (`v4l2-client schleife`, Umgebung `HALTEN`, `MITTE`,
  `SCHLEIFEN`, `PUFFER`, `PAUSE`). `fw-sim` verlangt dafür wie die echte Firmware lückenlose Puffernummern (sonst `0x21`).
- `t-ff.sh` und `t-seek.sh` brauchen `vids=…`, `t-err.sh` braucht `faults=…` als zweites Argument von `vm.sh`; ohne prüfen sie nichts.
- `v4l2-client.c` – Abläufe, die ffmpeg und GStreamer nicht nutzen; läuft auch am Handy:
  `reuse` (neuer Strom auf derselben Datei), `capoff` (nur den Ausgang neu starten), `rennen` (Einstellungen neben
  laufenden Puffer-Aufrufen), `bframes` und `voll` (Encoder mit B-Bildern bzw. zu kleinem Zielpuffer).

Aufbau auf dem Baurechner: `~/nacht/mfc/{linux,vm,sim,vid}`; `vm/` ist ein x86-Kernel mit
KASAN, Lockdep und kmemleak. `regs-user.h` entsteht aus `gs101-mfc-regs.h` ohne die
`#include`-Zeilen.

Was sie nicht zeigen kann: ob die echte Firmware dieselben Werte erwartet.
