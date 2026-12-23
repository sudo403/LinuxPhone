# Spike: SUPL für die Broadcom-GNSS-Kette (2026-10-16)

**Frage:** Kann `gpsd` in unserer bionic-Chroot eine SUPL-Sitzung mit `supl.google.com:7275` aufbauen und Assistenzdaten holen?
**Antwort: ja.** Kaltstart ohne gespeicherte Position und ohne LTO, WLAN „WLAN-B“: Sitzung nach ~1 s komplett, Ephemeriden für 32 GPS-Satelliten. Einen Fix gab es im 3-min-Lauf nicht (Empfangsphase mit 1–2 Satelliten am Fenster), die Zeitersparnis bis zum Fix ist deshalb **noch nicht gemessen**.

Wegwerfcode: `2026-10-16-supl-spike/bridge-supl-wegwerf.c`, Belege: `2026-10-16-supl-spike/auszug.txt` (suplflow + Log-Auszug).

## Was SUPL braucht (alle Befunde aus dem Spike)

1. **Positionsmodus `MS_BASED`** statt `STANDALONE` in `set_position_mode`. Bei `STANDALONE` setzt gpsd selbst `SuplEnable = false` (`CustomerModule::OnMessage : MSG_SET_POSITION_MODE(0)`).
2. **AGPS-Erweiterungen der HAL** (`get_extension("agps")`, `"agps_ril"`) initialisieren:
   - `agps->set_server(1, "supl.google.com", 7275)`;
   - `agps_ril->update_network_state(1, 1 /*WIFI*/, 0, NULL)`, `update_network_availability(1, "internet")`;
   - auf `request_setid` mit `set_set_id(0 /*NONE*/, "")` antworten – **aus eigenem Thread**, sonst kommt `glsupl_SetID() must be called` / Absturz;
   - **Broadcoms Rückrufstrukturen weichen vom AOSP-`gps.h` ab:** Der dritte bzw. zweite Platz (`create_thread_cb` laut AOSP) wird mit `(NULL, "%s(%d, %d, …)", …)` bzw. `(1, NULL, NULL)` aufgerufen – kein Thread-Erzeuger, eher Log-/Status-Rückrufe. Mit `cb_create_thread` dort → SIGBUS/SIGSEGV in der Bridge. Im Spike: Platzhalter, die nur protokollieren und 0 liefern.
   - `get_extension("xtra")` liefert NULL; `gps_xtra_download_request_cb`/`gnss_psds_download_request_cb` kommen trotzdem (laufen offenbar intern ins Leere).
   - Eine Datenverbindungsanfrage (`AGPS status 1`) kam nie – mit `SuplUseApn="false"` ist sie nicht nötig.
3. **Dritter Android-Dienst `scd`** (Socket Connection Daemon, `/vendor/bin/hw/scd /vendor/etc/gnss/scd.conf`, aus dem Stock-Vendor-Abbild): baut im Auftrag von gpsd (IPC, `BrcmGpsHalScdClient`) TCP+TLS auf. Braucht nur Bibliotheken, die schon in der Chroot liegen (liblog, libutils, libssl, libcrypto, libandroid_net, libc++). `scd.conf` mit `Log=LOGCAT`, `NvStorageDir=/data/vendor/gps/`, `TcpConnectionTimeout=20`.
4. **Namensauflösung:** `scd` nutzt `getaddrinfo`; ohne Androids `netd` geht das mit `ANDROID_DNS_MODE=local` und einer `/system/etc/hosts` in der Chroot (`<IP> supl.google.com`, auf Linux-Seite aufgelöst). Ob `ANDROID_DNS_MODE=local` auch echtes DNS kann (ohne hosts), ist ungeprüft.
5. **Zertifikate:** `scd` prüft gegen `SuplTlsCertPath` (`/vendor/etc/gnss/gps.cer`, 7 Zertifikate von Broadcom) und übergibt das Verzeichnis `/etc/security/cacerts` nicht (fehlt in der Chroot). Die Kette von supl.google.com endet bei **GlobalSign Root CA** → nicht in `gps.cer` → `TLS Failure` (Fehler 20). Mit `gps.cer` + CA-Liste des Handys (`/etc/ssl/certs/ca-certificates.crt`) klappt TLS (`SSL_VERIFY_PEER` bleibt an).
6. Ohne Netz meldet gpsd „SET-Initiated session, no network connection, default to standalone“ – fällt also sauber auf den bisherigen Betrieb zurück.

## Empfehlung

SUPL lohnt sich als kleine Erweiterung von G.3 („G.3b“), mit Änderungen an drei Stellen:
- **Bridge:** `MS_BASED` (Konfiguration, Standard an), AGPS/AGPS-RIL wie oben, Platzhalter-Rückrufe für die abweichenden Strukturfelder, SetID aus eigenem Thread.
- **Paket:** `scd` + `scd.conf` in die Chroot (Export aus `stock/vendor-extrakt/vendor.img`), Kette startet `scd` mit `ANDROID_DNS_MODE=local`; `gps.cer` = Broadcom-Zertifikate + System-CA-Liste (beim Paketbau oder als Bind-Mount von `/etc/ssl/certs/ca-certificates.crt`, damit Updates greifen).
- **Startskript:** `supl.google.com` beim Start auf Linux-Seite auflösen und als `hosts` in die Chroot binden (`/run/gnss-oriole/hosts`); ohne Netz einfach weglassen.

Nutzen: genaue Rundfunk-Ephemeriden in ~1 s statt nur LTO-Vorhersage; Referenzposition liefert der Server ohne Zellinfo nicht (SetID „keine“, Dummy-Zelle). Wie viel das die Zeit bis zum Fix verkürzt, muss ein Vergleich bei gutem Empfang zeigen (gleiche Zeit, abwechselnd mit/ohne SUPL).
