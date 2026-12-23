# Phase 5e.1 (90 Hz) – Vorarbeit, zurückgestellt

Stand: 2026-10-14. Brainstorming begonnen, dann zugunsten von WLAN (Roadmap C) zurückgestellt (Nutzer). Noch keine Spec.

## Entscheidungen bisher (Nutzer)
- 5e wird geteilt: **5e.1 = nur 90 Hz**; weitere Ebenen (L1–L5) und SysMMU später als 5e.2/5e.3.
- Verhalten: **wählbar, Standard 90 Hz** (Panel meldet 60 + 90, bevorzugt 90; Umschalten per Phosh-Einstellungen bzw. wlr-randr).
- Umschalten **nahtlos** (kein Aus/An, kein Schwarzbild).
- Offen: Ansatz. Empfehlung A = Panel wird eigene `drm_bridge` (wie Android `exynos_panel`) mit `get_modes` (60+90) und `mode_set`; DSIM-Encoder-`atomic_check` setzt bei reiner Taktänderung `mode_changed = false` (Fastset wie i915/amdgpu); unser `commit_tail` ruft vor `commit_planes` den Umschaltschritt (DSIM-Register, dann `drm_bridge_chain_mode_set`). Alternativen: B = `drm_panel` bleibt + private Umschalt-Schnittstelle, C = DSIM schickt den Panel-Befehl selbst (abgeraten).

## Befunde
- **Quelle:** `google-modules/display`, Zweig `android-gs-raviole-5.10-android15`, lokal `quellen/display/` (gitignored). Panel: `samsung/panel/panel-samsung-s6e3fc3.c`.
- **Panel-Umschaltung** (`s6e3fc3_change_frequency`): `F0 5A 5A` → `60 08` (90 Hz) bzw. `60 00` (60 Hz) → `F7 0F` (freq_update) → `F0 A5 A5`. Beim Einschalten nach der Init-Folge gesendet, beim Wechsel per `mode_set`. Nahtlos laut `s6e3fc3_is_mode_seamless`, wenn sich nur der Takt ändert (`drm_mode_equal_no_clocks`).
- **Modi:** identische Timings (1080/1112/1124/1150 × 2400/2412/2416/2442), Takt 168498 kHz (60 Hz) bzw. 252747 kHz (90 Hz); gleiche DSC/PPS. `te_usec` 5630 (60 Hz) bzw. 140 (90 Hz) → das Panel scannt offenbar immer im 90-Hz-Tempo, bei 60 Hz bleibt TE ~5,5 ms länger hoch.
- **TE2** (`s6e3fc3_update_te2`): getrennte Einstellungen für 60/90 Hz, beide `CB 00 00 30` – für uns ohne Bedeutung (TE2 nutzt nur Android).
- **DSIM, bildratenabhängig** (Android `dsim_set_display_mode` → `dsim_reg_set_vrr_config`, auch im laufenden Betrieb):
  - `CMD_TE_CTRL1` = TE-Schutz << 16 | TE-Timeout; CAL: Schutz = hs × 95 × 100 / fps / 16, Timeout = hs × 110 × 100 / fps / 16 (TE_MARGIN 5, hs = 1120). 60 Hz: CAL `0x2B4B3221`, Bootloader `0x2B343138`. **90 Hz (CAL): `0x1CDC216B`.** Mit den 60-Hz-Werten bei 90 Hz läge der Schutz (15,8 ms) über der Bildperiode (11,1 ms) → Neuberechnung Pflicht.
  - Underrun (`dsim_calc_underrun`, te_idle_us 700, te_var 1 aus `underrun_param`): 60 Hz CAL `0x1E79`, Bootloader `0x1DA7`; **90 Hz (CAL): `0xF6E`** (3950).
- **DECON:** nur Stopp-Timeouts hängen von fps ab (bei 60 Hz länger → für 90 Hz unkritisch); EWR rechnet selbst Android fest mit 60.
- **Bandbreite:** Im Command-Mode wird jedes Bild mit DSI-Geschwindigkeit übertragen (~4,7 ms bei 4 × 1120 Mbit/s), unabhängig von 60/90 Hz → Spitzenlast gleich, nur mehr Bilder pro Sekunde. Android passt BTS (Busbandbreite) an; wir haben kein BTS.
- **Android-Ablauf nahtlos:** `decon_atomic_check` → `seamless_mode_changed` statt Modeset → im Commit `decon_seamless_mode_set`: `drm_bridge_chain_mode_set` (Panel) + Encoder `atomic_mode_set` (DSIM).
- **Unser Treiber heute:** Panel = `drm_panel` + `drmm_panel_bridge_add` + `drm_bridge_connector_init` (`gs101_dsim.c`), ein fester Modus (`drm_connector_helper_get_modes_fixed`); Flip-Ereignis bei FRAME_DONE (keine Vblanks), `GS101_FRAME_TIMEOUT_MS`-Wächter. `drm_panel_funcs` (7.3) hat keinen Moduswechsel-Hook.
- **Zu beachten:** Schon die fbdev-Konsole wählt beim Laden den bevorzugten Modus → mit Standard 90 Hz müssen Übernahme-, Init- und Wechselweg die Bildrate setzen. Notschalter (Modulparameter „nur 60 Hz“) vorsehen. Prüfen: ob Phosh-Einstellungen die Bildrate anbieten, `mode =` in phoc.ini.
- **Messidee:** `frame_count`-Zuwachs unter Dauer-Animation (≈ 600 bzw. 900 je 10 s); Strom 60 ↔ 90 Hz bei Display an (Stillstand und Animation).
