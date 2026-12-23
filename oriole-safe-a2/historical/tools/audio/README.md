# tools/audio

Lautsprecher-Abstimmung, Sprachabstimmung und Audiokonfiguration liegen seit 2026-12-18 im eigenen Repo
[oriole-audio](https://github.com/Rocho-EL-Locho/oriole-audio), auf dem x1 unter `~/Projekte/oriole/oriole-audio`, als Paket
`oriole-audio` (Googles Teile im privaten `oriole-audio-android`; ersetzt `klang-google-oriole`). `waves/oriole-klang`
heißt `src/oriole-speaker-tuning`, `waves/bau.sh` heißt `tools/waves/build.sh`, `sprache/sprache.py` heißt
`src/voice_tuning.py`, `sprache/fvsam.c` liegt unter `tools/voice/`; die Konfigurationen liegen unter `config/`.

Hier bleiben Werkzeuge für die Inbetriebnahme, die kein Teil des Pakets sind: `aoc-blockprobe.py`, `aoc-prep-test.py`,
`klirr.py`, `toene.py`, `pegel-messen.sh` (Mess- und Testskripte) und `oriole-mic-tuning` (Mikrofon-Abstimmung, im Repo
noch nicht enthalten).
