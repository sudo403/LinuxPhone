# Pixel 6 (google-oriole) – Phase 4: GPU-Beschleunigung (Mali-G78, panfrost)

Datum: 2026-10-12
Status: Entwurf, Spec zur Durchsicht
Roadmap: `docs/roadmap.md` (Teil von D „später GPU“, vorgezogen)

## 1. Ziel und Rahmen

**Ziel Phase 4:** Phosh und Apps rendern auf der **Mali-G78** (panfrost/Mesa) statt in Software (llvmpipe). Anzeige bleibt simpledrm. Erwartung: spürbar flüssigere Oberfläche.

**Rahmen (unverändert):** privat, nichts upstream; schreibende Gerätebefehle nur nach Freigabe; Logbuch; Builds auf dem Baurechner mit sichtbarem Fortschritt (tmux + `pmbootstrap log`).

**Nicht Teil von Phase 4:** echter Display-Treiber/Helligkeit (D), GPU-Taktsteuerung (devfreq), Vulkan, Energiesparen der GPU.

## 2. Ausgangslage (Kernel 7.3-r2, gemessen 2026-10-12)

- `CONFIG_DRM_PANFROST=y`; Kompatibel `google,gs101-mali` existiert (Versorgungen mali, buck8s, ldo1s, buck7m), DT-Knoten `gpu@1c500000` aktiv.
- Probe auf dem Gerät: `More than 1 supply is not supported yet` (nur Info – läuft ohne devfreq weiter), dann **`GPU model not found: mali-unknown id rev 0x9202 0x10` → Fatal error**. Kein `/dev/dri/renderD128`.
- Kernel-Modelltabelle (`panfrost_gpu.c`) endet bei G57 (0x9001/0x9003/0x9093); mainline 7.3-rc7 ebenso. Kein Upstream-Patch.
- Mesa main kennt Valhall G57 (9,0,1/9,0,3) und „G68“ (9,2,4), **nicht G78 (9,2,2)** → eigenes Mesa nötig.
- Inoffizielle Vorlage: https://github.com/m8l8th814n-eng/mesa-gs101 (Kernel-Patch G78 für 7.2 mit tBEx-Errata, Mesa-Patches: Modelleintrag + Transaction Elimination aus). Nicht auf einem Gerät belegt → nur als Referenz lesen, Patches selbst schreiben/prüfen.
- Anzeige: Mesa nutzt für reine Anzeige-Geräte (simpledrm) automatisch „kmsro“: Rendern auf panfrost, Scanout-Puffer als Dumb-Buffer auf simpledrm (CPU-Kopie in den Firmware-Framebuffer). Für simpledrm + echte GPU ist kein funktionierender Aufbau dokumentiert.

## 3. Vorgehen in drei Stufen (jede einzeln prüfbar, jede rückbaubar)

1. **Kernel:** `local:`-Patch für `linux-postmarketos-gs101`: G78 (0x9202) in `gpu_models`, `hw_features_g78`/`hw_issues_g78(_r0p0)` nach G57 + tBEx-Errata aus Arms kbase. pkgrel 3. Einspielen ohne Neuinstallation (Skill `oriole-flash` Schritt 9: apk auf dem Gerät, RAM-Test, dann flashen).
   - Prüfen: Probe ohne Fehler, `/dev/dri/renderD128`, GPU-Version im Log, kein Hänger nach Boot. Phosh bleibt dabei auf llvmpipe (altes Mesa kennt die GPU nicht).
2. **Mesa:** Alpine-Aport `mesa` als lokales Paket in pmaports (`device/testing/mesa-…` oder Override gleichen Namens, höhere pkgrel), Patch: Modelleintrag G78 (9,2,2) nach Vorbild G57/„G68“; Transaction Elimination auf G78 aus. Nur Gallium-Treiber panfrost + kmsro + llvmpipe nötig. Build auf dem Baurechner.
   - Prüfen offscreen per SSH: `eglinfo -B` (Plattform surfaceless/gbm) nennt Mali-G78/panfrost; `glmark2-es2-drm` oder `kmscube` bzw. `glmark2-es2 --off-screen` ohne Fehler; danach keine GPU-Fehler/Hänger im Kernel-Log.
3. **Phosh auf der GPU:** phoc (wlroots, GLES2-Renderer über GBM auf `card0` → kmsro) neu starten; prüfen, welcher Renderer aktiv ist (phoc-Log / `WLR_RENDERER`), GTK4-Apps nutzen `renderD128`.
   - Notbremse ohne Neubau: `WLR_RENDERER=pixman` bzw. `LIBGL_ALWAYS_SOFTWARE=1` für phoc (Drop-in), oder Panfrost per Kernel-Parameter `initcall_blacklist=panfrost_driver_init` abschalten.

## 4. Abnahmekriterien

1. Kernel: panfrost bindet, `/dev/dri/renderD128` vorhanden, keine GPU-Fehler im Log.
2. Mesa: `eglinfo` meldet panfrost/Mali-G78; Offscreen-Benchmark läuft fehlerfrei, Ergebnis deutlich über llvmpipe (Vergleichswert vorher messen).
3. Phosh rendert über die GPU (Nachweis im Log / Prozess hält `renderD128` offen), Bild korrekt (keine Farb-/Kachelfehler), Touch und Tastatur wie bisher.
4. Nutzer: Oberfläche spürbar flüssiger (Wischen, App-Übersicht, Scrollen in Firefox/Einstellungen).
5. Stabil: 30 min normale Benutzung ohne Hänger; Ausschalten/Neustart funktionieren weiter.
6. Rückweg dokumentiert und einmal ausprobiert (Notbremse aus Stufe 3).

## 5. Risiken

- **GPU-Hänger friert das Gerät ein:** Neustart per Power-Taste; Notbremse per SSH/Kernel-Parameter; Kernel r2 liegt als Rückweg vor.
- **Cache-Kohärenz / `dma-coherent`, Leistungsdomäne nur vom Bootloader an:** möglich Bildfehler oder Hänger; dann DT-Anpassung prüfen (eigener Unterschritt, nur mit Befund).
- **GPU läuft mit festem, evtl. niedrigem Takt:** Leistungsgewinn kleiner als erhofft – trotzdem besser als llvmpipe erwartet; devfreq ist eigene spätere Aufgabe.
- **kmsro + simpledrm:** CPU-Kopie je Bild bleibt; falls Dumb-Buffer-Import scheitert, Ausweg wlroots-Mehr-GPU-Pfad (`WLR_RENDER_DRM_DEVICE`) untersuchen.
- **Mesa-Updates aus Alpine** würden unser Paket überschreiben → eigene höhere pkgrel, nach Alpine-Updates neu ziehen.

## 6. Dokumentation

Logbuch je Versuch; `CLAUDE.md` (GPU, Mesa-Paket); Skill `oriole-ui` (Renderer prüfen, Notbremse); Roadmap; Patches nach `patches/pmaports/`.
