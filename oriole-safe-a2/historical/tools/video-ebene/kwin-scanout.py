# Warum legt KWin ein Video nicht auf eine Anzeige-Ebene? Verfolgt die Vorprüfungen am laufenden KWin.
#
# Auf dem Handy, als root, Pakete gdb und kwin-dbg (gleiche Fassung wie kwin), während das Video läuft:
#   gdb -q -batch -x kwin-scanout.py -p $(pidof kwin_wayland) &   # Bildschirm steht bis zum Laden der Symbole
#   sleep 15; kill -INT <PID von gdb>                             # nie mit TERM/KILL beenden, sonst stürzt KWin ab
#
# Ausgabe: verlangte Farbkette Schritt für Schritt, danach je Prüfung, wie oft sie true/false lieferte.
# early = false und match = false: Farbkette passt nicht. early = true, import = true und trotzdem GPU:
# der Kernel lehnt den Testcommit ab (echo 0x14 > /sys/module/drm/parameters/debug, dmesg).
import collections
import gdb

zaehler = collections.Counter()
gdb.execute("set pagination off")
gdb.execute("set confirm off")
for s in ("SIGUSR1", "SIGPIPE"):
    gdb.execute("handle %s nostop noprint pass" % s, to_string=True)


class Ergebnis(gdb.FinishBreakpoint):
    def __init__(self, name):
        super().__init__(gdb.newest_frame(), internal=True)
        self.silent = True
        self.name = name

    def stop(self):
        zaehler["%s -> %s" % (self.name, self.return_value)] += 1
        return False

    def out_of_scope(self):
        pass


class Pruefung(gdb.Breakpoint):
    def __init__(self, ort, name, kette=False):
        super().__init__(ort)
        self.silent = True
        self.name = name
        self.kette = kette
        self.n = 0

    def stop(self):
        self.n += 1
        if self.kette and self.n == 1:
            zeige_kette()
        if self.n >= 40:    # danach soll KWin wieder in voller Geschwindigkeit laufen
            self.enabled = False
        Ergebnis(self.name)
        return False


def zeige_kette():
    v = gdb.parse_and_eval("pipeline.ops")["_M_impl"]
    erster = v["_M_start"]
    for i in range(int(v["_M_finish"] - erster)):
        op = erster[i]["operation"]
        art = op.type.strip_typedefs().template_argument(int(op["_M_index"]))
        wert = op["_M_u"].address.cast(art.pointer()).dereference()
        print("Schritt %d %s: %s" % (i, art, str(wert)[:600]))


Pruefung("KWin::EglGbmLayer::earlyScanoutChecks", "early")
Pruefung("KWin::DrmAbstractColorOp::matchPipeline(KWin::DrmGpu*, KWin::ColorPipeline const&)", "match", True)
Pruefung("KWin::EglGbmLayer::importScanoutBuffer", "import")
try:
    gdb.execute("continue")
except gdb.error as e:
    print("Ende:", e)
for k, n in sorted(zaehler.items()):
    print("%4d  %s" % (n, k))
gdb.execute("detach")
