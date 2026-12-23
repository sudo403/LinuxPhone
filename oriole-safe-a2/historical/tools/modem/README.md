# tools/modem

Modemdienst, Programme, Tests, Messproben und der Bau der Android-Umgebung (`cbd`, `rfsd`, `libprop`) sind seit
2026-12-18 ein eigenes Repo: [oriole-modem](https://github.com/Rocho-EL-Locho/oriole-modem), auf dem x1 unter
`~/Projekte/oriole/oriole-modem`, als Pakete `oriole-modem` und das private `oriole-modem-android` (ersetzen
`modem-google-oriole`). Die Umgebung baut dort `tools/assemble-android-root.sh`; `modem-umgebung` heißt jetzt `modem-env`,
`gespraech.py` `call_audio.py`, `oriole-ohr` `oriole-ear`.

Hier liegen nur noch Werkzeuge für die Inbetriebnahme, die kein Teil des Pakets sind: `at-dienst.py`, `modem-pins.py`,
`pcie-fehler.py`, `pegel.py`.
