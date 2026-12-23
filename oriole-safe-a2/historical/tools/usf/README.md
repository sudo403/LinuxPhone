# tools/usf

Der Sensor-Dienst, das Werkzeug `oriole-usf` (früher `usf.py`), ihre Tests und der Abgleich gegen Googles `libusf.so` sind
seit 2026-12-17 ein eigenes Repo: [oriole-sensors](https://github.com/Rocho-EL-Locho/oriole-sensors), auf dem x1 unter
`~/Projekte/oriole/oriole-sensors`, als Paket `oriole-sensors` ab Gerät r70. Den Abgleich startet dort
`conformance/check.sh` mit `USF_ROOT=quellen/usf-rea/root USF_STOCK_REGISTRY=quellen/usf-rea/registry/sensors/registry`.

Die Plasma-Teile, die bis Gerät r72 hier lagen (`oriole-helligkeit-vorgabe`, `plasma-kwin_wayland-oriole.conf`, `kwinrc`, Test
`test_vorgabe.py`), sind seit 2026-12-18 im Repo [oriole-plasma](https://github.com/Rocho-EL-Locho/oriole-plasma)
(`oriole-brightness-default`, Test `test_brightness_default.py`).
