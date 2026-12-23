# C.2 WLAN mit bcmdhd – Implementierungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** WLAN auf dem Pixel 6 mit Googles bcmdhd (BCM4389) über den eigenen PCIe-Treiber `pcie-gs101` – verbinden (WPA2/WPA3/802.1X) und stabil Daten übertragen.

**Architecture:** `pcie-gs101` bekommt eine Kompatibilitätsschicht mit den sechs `exynos_pcie_*`-Funktionen, die bcmdhd aus Samsungs RC-Treiber erwartet (Android-Semantik: Aus/An lässt das PCI-Gerät bestehen). bcmdhd (Google `android17-6.18-gs101`) wird als externes Modul im Kernelpaket gebaut und bekommt WLAN_EN nicht selbst, sondern schaltet über die Kompatibilitätsschicht. Firmware/NVRAM/CLM kommen aus dem Stock-Image in ein lokales Paket.

**Tech Stack:** Linux 7.3 (DesignWare-PCIe), KUnit (arm64-QEMU), bcmdhd 4389, pmbootstrap/abuild, NetworkManager/wpa_supplicant auf postmarketOS.

**Spec:** `docs/superpowers/specs/2026-10-14-pixel6-c2-wlan-bcmdhd-design.md`

## Global Constraints

- NICHTS upstream einreichen; im pmaports-Klon nie `git push`.
- Bauen nur auf dem Baurechner: `pmbootstrap build --lax --force linux-postmarketos-gs101` in tmux `pixel6-build`, **Bereich `0.0`** (Bereich `0.1` = `pmbootstrap log`); pmbootstrap außerhalb der Sandbox.
- Schreibende Gerätebefehle (`fastboot flash/erase`) nur nach ausdrücklicher Freigabe; RAM-Boot (`fastboot stage` + `fastboot boot`) ist frei.
- Jeder Geräteversuch ins `logbuch.md`.
- Handy-PIN nur zur Laufzeit in `sudo -S`-Befehlen, **nie** in Dateien, Plan, Ledger oder Logbuch (im Plan steht `$PIN`).
- Nie S2MPU-HSI2-`STATUS` (0x14480068) lesen; kein `/dev/mem` auf PMU/SysMMU.
- bcmdhd-Quelle: Google `kernel/google-modules/wlan/bcmdhd/bcm4389`, Commit `3c27c64da28d46fdf0298e0956381cf6fac5d83d` (Zweig `android17-6.18-gs101`).
- Firmware-Blobs nur privat (lokales Paket, privates Repo), nie öffentlich.
- Kernel und Rootfs-Module immer gemeinsam installieren und booten.
- Kernel-Arbeitsbaum `linux/`: neuer Zweig `c2-bcmdhd` ab `master`; pmaports: Zweig `local/x1-akku`. Kernel-pkgrel ab **45** (r33–r44 belegt der brcmfmac-Spike), Gerätepaket ab 9.
- Große Kopien aufs Handy gedrosselt: `scp -l 48000`.
- Ledger: `docs/wlan/2026-10-14-c2-ledger.md` (erste Zeile `# SDD ledger — plan: docs/superpowers/plans/2026-10-14-pixel6-c2-wlan-bcmdhd.md`).

## Review Focus

1. **Konfigzugriff im Aus-Zustand:** sysfs-Lesen von `0000:00:00.0/config` und `0000:01:00.0/config` bei „aus“ → `0xff…`, kein Hänger (Task 3, Schritt 6).
2. **Doppelte Aufrufe:** zweimal `aus`, zweimal `an` → idempotent, kein Fehler, Zähler korrekt (KUnit Task 1; Gerät Task 3, Schritt 7).
3. **`rmmod` bei verbundenem WLAN:** Chip danach stromlos, kein Oops; `modprobe` verbindet wieder (Task 7, Schritt 3).
4. **Ereignis nach Abmeldung:** kein Aufruf eines abgemeldeten Rückrufs (KUnit `event_sub`/`event_wanted` Task 1; `cancel_work_sync` + Sperre Task 2).
5. **Neustart/Ausschalten bei aktivem WLAN:** `.shutdown` schaltet ab, Neustart landet in pmOS (A/B-Merker) (Task 7, Schritt 6).

---

### Task 0: Arbeitsbäume vorbereiten

**Files:**
- Modify: `.gitignore` (Pixel6-Repo)
- Create: `docs/wlan/2026-10-14-c2-ledger.md`

- [ ] **Step 1: Zweige wechseln**

```bash
cd ~/Projekte/Pixel6/linux && git status --short | head -3 && git switch master && git switch -c c2-bcmdhd && git log --oneline -1
cd ~/Projekte/Pixel6/pmaports && git status --short | head -3 && git switch local/x1-akku && grep -n "^pkgrel" device/testing/linux-postmarketos-gs101/APKBUILD device/testing/device-google-oriole/APKBUILD
```
Expected: `linux` auf `c2-bcmdhd` bei `0b051f8c0`; pmaports `pkgrel=32` (Kernel) und `pkgrel=8` (Gerät); keine offenen Änderungen.

- [ ] **Step 2: bcmdhd-Arbeitsbaum anlegen**

```bash
cd ~/Projekte/Pixel6 && cp -a quellen/bcmdhd4389-a17 bcmdhd && cd bcmdhd && git rev-parse HEAD && git tag google-basis && git switch -c oriole && printf '*.o\n*.ko\n*.mod\n*.mod.c\n*.cmd\n.*.cmd\nmodules.order\nModule.symvers\n.tmp_versions/\n' >> .git/info/exclude
cd ~/Projekte/Pixel6 && grep -qx "bcmdhd/" .gitignore || echo "bcmdhd/" >> .gitignore
```
Expected: `3c27c64da28d46fdf0298e0956381cf6fac5d83d`.

- [ ] **Step 3: Ledger anlegen, committen**

```bash
cd ~/Projekte/Pixel6 && printf '# SDD ledger — plan: docs/superpowers/plans/2026-10-14-pixel6-c2-wlan-bcmdhd.md\n\nSpec: docs/superpowers/specs/2026-10-14-pixel6-c2-wlan-bcmdhd-design.md\nPre-flight: Task 1 → Task 2 (gs101_pcie_compat_ch, gs101_pcie_resume_action, gs101_pcie_suspend_action, gs101_pcie_event_set/clear/wanted, GS101_PCIE_RES_*/SUS_*), Task 2 → Task 4 (exynos_pcie_pm_resume/suspend/l1_exit/rc_l1ss_ctrl/register_event/deregister_event, Header include/linux/exynos-pci-*.h), Task 4 → Task 5 (bcmdhd-oriole.diff, Tarball), Task 5 → Task 6.\n' > docs/wlan/2026-10-14-c2-ledger.md && git add .gitignore docs/wlan/2026-10-14-c2-ledger.md && git commit -qm "C.2: Ledger, bcmdhd/ ignoriert" && git push -q
```

---

### Task 1: Header und reine Zustandslogik der Kompatibilitätsschicht (KUnit)

**Files:**
- Create: `linux/include/linux/exynos-pci-noti.h`, `linux/include/linux/exynos-pci-ctrl.h`
- Modify: `linux/drivers/pci/controller/dwc/pcie-gs101-seq.h`, `pcie-gs101-seq.c`, `pcie-gs101-seq-test.c`

**Interfaces:**
- Produces (für Task 2): `#define GS101_PCIE_WLAN_CH 1`; `int gs101_pcie_compat_ch(int ch)`; `unsigned int gs101_pcie_resume_action(bool an, bool ep_da)` mit Bits `GS101_PCIE_RES_AN 0x1U`, `GS101_PCIE_RES_SCAN 0x2U`; `unsigned int gs101_pcie_suspend_action(bool an, bool ep_da, bool ep_treiber)` mit Bits `GS101_PCIE_SUS_ENTFERNEN 0x1U`, `GS101_PCIE_SUS_AUS 0x2U`; `int gs101_pcie_event_set(struct exynos_pcie_register_event **slot, struct exynos_pcie_register_event *reg)`; `int gs101_pcie_event_clear(…gleich…)`; `bool gs101_pcie_event_wanted(const struct exynos_pcie_register_event *reg, u32 event)`.
- Produces (für Task 2/4): Header `<linux/exynos-pci-noti.h>` (Googles Typen) und `<linux/exynos-pci-ctrl.h>` (Prototypen der sechs Funktionen, Bedingung `IS_ENABLED(CONFIG_PCIE_GS101)`).

- [ ] **Step 1: Header anlegen**

`linux/include/linux/exynos-pci-noti.h` = Googles `quellen/soc/gs/include/linux/exynos-pci-noti.h` wörtlich, ergänzt um `#include <linux/types.h>` und `struct completion;` direkt nach `#define __PCI_NOTI_H`:

```bash
cd ~/Projekte/Pixel6/linux && python3 - <<'EOF'
src = open('../quellen/soc/gs/include/linux/exynos-pci-noti.h', encoding='utf-8').read()
src = src.replace('#define __PCI_NOTI_H\n', '#define __PCI_NOTI_H\n\n#include <linux/types.h>\n\nstruct completion;\n', 1)
open('include/linux/exynos-pci-noti.h', 'w', encoding='utf-8').write(src)
EOF
```

`linux/include/linux/exynos-pci-ctrl.h`:

```c
/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * PCIe driver header file for gs101 SoC
 *
 * Copyright (C) 2020 Samsung Electronics Co., Ltd.
 *              http://www.samsung.com
 *
 * Pixel 6 / postmarketOS (Phase C.2): Bedingung CONFIG_PCI_EXYNOS_GS durch
 * CONFIG_PCIE_GS101 ersetzt; dazu die Funktionen, die bcmdhd aus Samsungs
 * pcie-exynos-rc.c nutzt – hier bereitgestellt von pcie-gs101-exynos.c.
 * Lokal, nicht für upstream.
 */
#ifndef __EXYNOS_PCIE_CTRL_H
#define __EXYNOS_PCIE_CTRL_H

/* PCIe L1SS Control ID */
#define PCIE_L1SS_CTRL_ARGOS	(0x1 << 0)
#define PCIE_L1SS_CTRL_BOOT	(0x1 << 1)
#define PCIE_L1SS_CTRL_CAMERA	(0x1 << 2)
#define PCIE_L1SS_CTRL_MODEM_IF	(0x1 << 3)
#define PCIE_L1SS_CTRL_WIFI	(0x1 << 4)
#define PCIE_L1SS_CTRL_SPEED	(0x1 << 30)
#define PCIE_L1SS_CTRL_TEST	(0x1 << 31)

struct exynos_pcie_register_event;

#if IS_ENABLED(CONFIG_PCIE_GS101)
extern int exynos_pcie_rc_l1ss_ctrl(int enable, int id, int ch_num);
extern int exynos_pcie_pm_resume(int ch_num);
extern void exynos_pcie_pm_suspend(int ch_num);
extern int exynos_pcie_l1_exit(int ch_num);
extern int exynos_pcie_register_event(struct exynos_pcie_register_event *reg);
extern int exynos_pcie_deregister_event(struct exynos_pcie_register_event *reg);
#endif

#endif
```

- [ ] **Step 2: Tests schreiben (RED)**

In `pcie-gs101-seq-test.c` vor `static struct kunit_case gs101_pcie_cases[]` einfügen und die fünf Fälle in die Liste aufnehmen; oben `#include <linux/exynos-pci-noti.h>` ergänzen:

```c
/* C.2: Kompatibilitätsschicht für bcmdhd – nur Kanal 1 */
static void gs101_pcie_test_compat_ch(struct kunit *test)
{
	KUNIT_EXPECT_EQ(test, gs101_pcie_compat_ch(1), 0);
	KUNIT_EXPECT_EQ(test, gs101_pcie_compat_ch(0), -ENODEV);
	KUNIT_EXPECT_EQ(test, gs101_pcie_compat_ch(2), -ENODEV);
	KUNIT_EXPECT_EQ(test, gs101_pcie_compat_ch(-1), -ENODEV);
}

/* pm_resume: aus → Strom + Link; kein Endgerät → Bus scannen; alles da → nichts */
static void gs101_pcie_test_resume_action(struct kunit *test)
{
	KUNIT_EXPECT_EQ(test, gs101_pcie_resume_action(true, true), 0U);
	KUNIT_EXPECT_EQ(test, gs101_pcie_resume_action(true, false), GS101_PCIE_RES_SCAN);
	KUNIT_EXPECT_EQ(test, gs101_pcie_resume_action(false, true), GS101_PCIE_RES_AN);
	KUNIT_EXPECT_EQ(test, gs101_pcie_resume_action(false, false),
			GS101_PCIE_RES_AN | GS101_PCIE_RES_SCAN);
}

/* pm_suspend: an → aus; Endgerät ohne Treiber zusätzlich entfernen (nach rmmod) */
static void gs101_pcie_test_suspend_action(struct kunit *test)
{
	KUNIT_EXPECT_EQ(test, gs101_pcie_suspend_action(true, true, true), GS101_PCIE_SUS_AUS);
	KUNIT_EXPECT_EQ(test, gs101_pcie_suspend_action(true, true, false),
			GS101_PCIE_SUS_AUS | GS101_PCIE_SUS_ENTFERNEN);
	KUNIT_EXPECT_EQ(test, gs101_pcie_suspend_action(true, false, false), GS101_PCIE_SUS_AUS);
	KUNIT_EXPECT_EQ(test, gs101_pcie_suspend_action(false, true, true), 0U);
	KUNIT_EXPECT_EQ(test, gs101_pcie_suspend_action(false, true, false),
			GS101_PCIE_SUS_ENTFERNEN);
	KUNIT_EXPECT_EQ(test, gs101_pcie_suspend_action(false, false, false), 0U);
}

static void gs101_pcie_test_cb(struct exynos_pcie_notify *n)
{
}

/* genau ein Abonnent; ohne Rückruf ungültig; fremdes Abmelden abgelehnt */
static void gs101_pcie_test_event_sub(struct kunit *test)
{
	struct exynos_pcie_register_event a = {
		.events = EXYNOS_PCIE_EVENT_LINKDOWN, .callback = gs101_pcie_test_cb,
	};
	struct exynos_pcie_register_event b = a;
	struct exynos_pcie_register_event ohne = { .events = EXYNOS_PCIE_EVENT_LINKDOWN };
	struct exynos_pcie_register_event *slot = NULL;

	KUNIT_EXPECT_EQ(test, gs101_pcie_event_set(&slot, NULL), -EINVAL);
	KUNIT_EXPECT_EQ(test, gs101_pcie_event_set(&slot, &ohne), -EINVAL);
	KUNIT_EXPECT_EQ(test, gs101_pcie_event_set(&slot, &a), 0);
	KUNIT_EXPECT_PTR_EQ(test, slot, &a);
	KUNIT_EXPECT_EQ(test, gs101_pcie_event_set(&slot, &a), 0);
	KUNIT_EXPECT_EQ(test, gs101_pcie_event_set(&slot, &b), -EBUSY);
	KUNIT_EXPECT_EQ(test, gs101_pcie_event_clear(&slot, &b), -EINVAL);
	KUNIT_EXPECT_PTR_EQ(test, slot, &a);
	KUNIT_EXPECT_EQ(test, gs101_pcie_event_clear(&slot, &a), 0);
	KUNIT_EXPECT_NULL(test, slot);
	KUNIT_EXPECT_EQ(test, gs101_pcie_event_clear(&slot, &a), -EINVAL);
}

/* Ereignis nur an einen Abonnenten, der es bestellt hat */
static void gs101_pcie_test_event_wanted(struct kunit *test)
{
	struct exynos_pcie_register_event beide = {
		.events = EXYNOS_PCIE_EVENT_LINKDOWN | EXYNOS_PCIE_EVENT_CPL_TIMEOUT,
		.callback = gs101_pcie_test_cb,
	};
	struct exynos_pcie_register_event nur_ld = {
		.events = EXYNOS_PCIE_EVENT_LINKDOWN, .callback = gs101_pcie_test_cb,
	};

	KUNIT_EXPECT_TRUE(test, gs101_pcie_event_wanted(&beide, EXYNOS_PCIE_EVENT_LINKDOWN));
	KUNIT_EXPECT_TRUE(test, gs101_pcie_event_wanted(&beide, EXYNOS_PCIE_EVENT_CPL_TIMEOUT));
	KUNIT_EXPECT_FALSE(test, gs101_pcie_event_wanted(&nur_ld, EXYNOS_PCIE_EVENT_CPL_TIMEOUT));
	KUNIT_EXPECT_FALSE(test, gs101_pcie_event_wanted(NULL, EXYNOS_PCIE_EVENT_LINKDOWN));
}
```

Fälle in `gs101_pcie_cases[]` ergänzen: `KUNIT_CASE(gs101_pcie_test_compat_ch)`, `KUNIT_CASE(gs101_pcie_test_resume_action)`, `KUNIT_CASE(gs101_pcie_test_suspend_action)`, `KUNIT_CASE(gs101_pcie_test_event_sub)`, `KUNIT_CASE(gs101_pcie_test_event_wanted)`.

- [ ] **Step 3: RED prüfen**

```bash
S=${S:?Scratchpad-Verzeichnis der Sitzung setzen}   # z. B. /tmp/claude-1000/…/scratchpad
cd ~/Projekte/Pixel6/linux && sudo -n prlimit --memlock=unlimited:unlimited --pid $$ && ./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 --build_dir=../linux-kunit-pcie --kunitconfig=drivers/pci/controller/dwc --jobs=24 > $S/kunit.log 2>&1; echo exit=$?; grep -E "error:|\[(PASSED|FAILED)\]|Testing complete" $S/kunit.log | head
```
Expected: Bau scheitert mit `error: call to undeclared function 'gs101_pcie_compat_ch'` (bzw. unbekannte `GS101_PCIE_RES_*`).

- [ ] **Step 4: Implementierung (GREEN)**

In `pcie-gs101-seq.h` vor `#endif` ergänzen:

```c
/*
 * C.2: Kompatibilitätsschicht für bcmdhd (pcie-gs101-exynos.c), reine Entscheidungen.
 * Semantik wie Samsungs exynos_pcie_rc_poweron/poweroff: Aus/An lässt das
 * PCI-Gerät bestehen; nur ein Endgerät ohne Treiber (nach rmmod) wird entfernt.
 */
#define GS101_PCIE_WLAN_CH		1	/* bcmdhd: DT „ch-num“ */

#define GS101_PCIE_RES_AN		0x1U	/* Strom an, Link aufbauen */
#define GS101_PCIE_RES_SCAN		0x2U	/* Bus 1 neu scannen */
#define GS101_PCIE_SUS_ENTFERNEN	0x1U	/* Endgerät ohne Treiber entfernen */
#define GS101_PCIE_SUS_AUS		0x2U	/* Link aus, Strom aus */

struct exynos_pcie_register_event;

int gs101_pcie_compat_ch(int ch);
unsigned int gs101_pcie_resume_action(bool an, bool ep_da);
unsigned int gs101_pcie_suspend_action(bool an, bool ep_da, bool ep_treiber);
int gs101_pcie_event_set(struct exynos_pcie_register_event **slot,
			 struct exynos_pcie_register_event *reg);
int gs101_pcie_event_clear(struct exynos_pcie_register_event **slot,
			   struct exynos_pcie_register_event *reg);
bool gs101_pcie_event_wanted(const struct exynos_pcie_register_event *reg, u32 event);
```

In `pcie-gs101-seq.c` `#include <linux/exynos-pci-noti.h>` ergänzen und am Ende:

```c
int gs101_pcie_compat_ch(int ch)
{
	return ch == GS101_PCIE_WLAN_CH ? 0 : -ENODEV;
}

unsigned int gs101_pcie_resume_action(bool an, bool ep_da)
{
	unsigned int act = 0;

	if (!an)
		act |= GS101_PCIE_RES_AN;
	if (!ep_da)
		act |= GS101_PCIE_RES_SCAN;
	return act;
}

unsigned int gs101_pcie_suspend_action(bool an, bool ep_da, bool ep_treiber)
{
	unsigned int act = 0;

	if (ep_da && !ep_treiber)
		act |= GS101_PCIE_SUS_ENTFERNEN;
	if (an)
		act |= GS101_PCIE_SUS_AUS;
	return act;
}

int gs101_pcie_event_set(struct exynos_pcie_register_event **slot,
			 struct exynos_pcie_register_event *reg)
{
	if (!reg || !reg->callback)
		return -EINVAL;
	if (*slot && *slot != reg)
		return -EBUSY;
	*slot = reg;
	return 0;
}

int gs101_pcie_event_clear(struct exynos_pcie_register_event **slot,
			   struct exynos_pcie_register_event *reg)
{
	if (!reg || *slot != reg)
		return -EINVAL;
	*slot = NULL;
	return 0;
}

bool gs101_pcie_event_wanted(const struct exynos_pcie_register_event *reg, u32 event)
{
	return reg && reg->callback && (reg->events & event);
}
```

- [ ] **Step 5: GREEN prüfen** – Befehl aus Step 3 (vorher `touch drivers/pci/controller/dwc/pcie-gs101-seq*.c`).
Expected: `Testing complete. Ran 13 tests: passed: 13` (8 aus C.1 + 5 neu).

- [ ] **Step 6: Commit**

```bash
cd ~/Projekte/Pixel6/linux && git add include/linux/exynos-pci-noti.h include/linux/exynos-pci-ctrl.h drivers/pci/controller/dwc/pcie-gs101-seq.h drivers/pci/controller/dwc/pcie-gs101-seq.c drivers/pci/controller/dwc/pcie-gs101-seq-test.c && git commit -qm "PCI: gs101: Zustandslogik der bcmdhd-Kompatibilitätsschicht, Header exynos-pci-ctrl/-noti (KUnit 13/13)"
```

---

### Task 2: Kompatibilitätsschicht im Treiber

**Files:**
- Create: `linux/drivers/pci/controller/dwc/pcie-gs101.h`, `linux/drivers/pci/controller/dwc/pcie-gs101-exynos.c`
- Modify: `linux/drivers/pci/controller/dwc/pcie-gs101-drv.c`, `Makefile` (`pcie-gs101-y`), `Kconfig` (Hilfetext)

**Interfaces:**
- Consumes: alles aus Task 1.
- Produces (für Task 4): exportierte Symbole `exynos_pcie_pm_resume`, `exynos_pcie_pm_suspend`, `exynos_pcie_l1_exit`, `exynos_pcie_rc_l1ss_ctrl`, `exynos_pcie_register_event`, `exynos_pcie_deregister_event` (Prototypen aus `<linux/exynos-pci-ctrl.h>`); debugfs `pcie-gs101/wlan` (lesen: Zustand/Endgerät/Zähler/Abonnent; schreiben: `aus`/`an`).

- [ ] **Step 1: Gemeinsamen Header anlegen, Struktur verschieben**

`enum gs101_pcie_state`, `struct gs101_pcie` und `#define to_gs101_pcie` aus `pcie-gs101-drv.c` (Zeilen 93–137) nach `pcie-gs101.h` verschieben (`gs101_pcie_state_name[]` bleibt in drv.c); in drv.c stattdessen `#include "pcie-gs101.h"`. Der Header:

```c
/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * gs101-PCIe, Kanal 1 (WLAN): gemeinsame Struktur von pcie-gs101-drv.c und
 * der bcmdhd-Kompatibilitätsschicht pcie-gs101-exynos.c (Phase C.2).
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#ifndef __PCIE_GS101_H__
#define __PCIE_GS101_H__

#include <linux/mutex.h>
#include <linux/spinlock.h>
#include <linux/workqueue.h>

#include "pcie-designware.h"
#include "pcie-gs101-seq.h"

struct clk_bulk_data;
struct dentry;
struct exynos_pcie_register_event;
struct gpio_desc;
struct pci_saved_state;
struct regmap;
struct regulator;

/*
 * Hierhin kommen enum gs101_pcie_state und struct gs101_pcie wörtlich aus
 * pcie-gs101-drv.c (dort Zeilen 93–135); die Struktur endet danach mit:
 *
 *	bool pll, cdr, oc;
 *
 *	// C.2: Kompatibilitätsschicht (pcie-gs101-exynos.c)
 *	struct pci_saved_state *rp_state;	// Root-Port-Konfiguration während „aus“
 *	unsigned int pm_ons, pm_offs;		// An/Aus über die Kompatibilitätsschicht
 *	spinlock_t event_lock;			// schützt event_pending
 *	u32 event_pending;			// EXYNOS_PCIE_EVENT_* aus dem IRQ
 *	struct work_struct event_work;
 *	struct mutex event_mutex;		// event_sub; während des Rückrufs gehalten
 *	struct exynos_pcie_register_event *event_sub;
 * };
 */

#define to_gs101_pcie(x) container_of(x, struct gs101_pcie, pci)

/* pcie-gs101-drv.c */
int gs101_pcie_bring_up(struct gs101_pcie *p);
void gs101_pcie_link_off(struct gs101_pcie *p);

/* pcie-gs101-exynos.c */
int gs101_pcie_compat_init(struct gs101_pcie *p);	/* Probe, vor dw_pcie_host_init() */
void gs101_pcie_compat_attach(struct gs101_pcie *p);	/* Probe, nach dw_pcie_host_init() */
void gs101_pcie_compat_detach(struct gs101_pcie *p);	/* Remove, vor dw_pcie_host_deinit() */
void gs101_pcie_event_raise(struct gs101_pcie *p, u32 event);	/* aus dem IRQ */

#endif
```
(Der Kommentarblock beschreibt den Inhalt: Struktur und Enum werden als echter Code eingefügt, die sieben C.2-Felder mit `/* */`-Kommentaren am Strukturende.)

- [ ] **Step 2: drv.c anpassen**

1. `static void gs101_pcie_link_off(…)` → `void gs101_pcie_link_off(…)`.
2. Nach `gs101_pcie_host_post_init()` neue Funktion:

```c
/*
 * C.2: Aufbau ohne dw_pcie_host_init() (keine devm-Neuzuteilung) für
 * exynos_pcie_pm_resume(): wie Samsungs exynos_pcie_rc_poweron.
 */
int gs101_pcie_bring_up(struct gs101_pcie *p)
{
	int ret;

	ret = gs101_pcie_power_on(p);
	if (ret)
		return ret;
	ret = gs101_pcie_core_up(p);
	if (!ret)
		ret = dw_pcie_setup_rc(&p->pci.pp);
	if (!ret)
		ret = gs101_pcie_start_link(&p->pci);
	if (ret) {
		gs101_pcie_link_off(p);
		return ret;
	}
	gs101_pcie_host_post_init(&p->pci.pp);
	return 0;
}
```
3. IRQ-Handler: im Link-Abbruch-Zweig nach `dev_err(…)` `gs101_pcie_event_raise(p, EXYNOS_PCIE_EVENT_LINKDOWN);`, im CPL-Zweig nach `dev_err_ratelimited(…)` `gs101_pcie_event_raise(p, EXYNOS_PCIE_EVENT_CPL_TIMEOUT);`; oben `#include <linux/exynos-pci-noti.h>`.
4. Probe: vor `dw_pcie_host_init()`:
```c
	ret = gs101_pcie_compat_init(p);
	if (ret)
		return ret;
```
nach erfolgreichem `dw_pcie_host_init()`: `gs101_pcie_compat_attach(p);`
5. Remove: vor `dw_pcie_host_deinit()`: `gs101_pcie_compat_detach(p);`

- [ ] **Step 3: `pcie-gs101-exynos.c` anlegen**

```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * gs101-PCIe, Kanal 1: Kompatibilitätsschicht für Googles bcmdhd (Phase C.2,
 * Spec docs/superpowers/specs/2026-10-14-pixel6-c2-wlan-bcmdhd-design.md 3.3).
 * Die sechs exynos_pcie_*-Funktionen, die bcmdhd aus Samsungs pcie-exynos-rc.c
 * erwartet, mit derselben Semantik wie exynos_pcie_rc_poweron/poweroff:
 * Aus/An lässt das PCI-Gerät bestehen (bcmdhd stellt seine Konfiguration
 * selbst wieder her); nur ein Endgerät ohne Treiber wird entfernt.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/debugfs.h>
#include <linux/exynos-pci-ctrl.h>
#include <linux/exynos-pci-noti.h>
#include <linux/fs.h>
#include <linux/pci.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/string.h>
#include <linux/uaccess.h>

#include "pcie-gs101.h"

/* einzige Instanz (Kanal 1); die Sperre serialisiert auch alle An/Aus-Aufrufe */
static struct gs101_pcie *gs101_pcie_inst;
static DEFINE_MUTEX(gs101_pcie_pm_lock);

/* Referenzen mit pci_dev_put() abgeben */
static struct pci_dev *gs101_pcie_rp(struct gs101_pcie *p)
{
	return pci_get_slot(p->pci.pp.bridge->bus, PCI_DEVFN(0, 0));
}

static struct pci_dev *gs101_pcie_ep(struct pci_dev *rp)
{
	return rp && rp->subordinate ? pci_get_slot(rp->subordinate, PCI_DEVFN(0, 0)) : NULL;
}

/*
 * Wie Samsungs skip_config: im Zustand „aus“ kein DBI-Zugriff auf den
 * Root-Port (Takte aus → Hänger), Lesen liefert ~0. Bus 1 schützt der
 * DW-Kern über link_up().
 */
static void __iomem *gs101_pcie_own_map_bus(struct pci_bus *bus, unsigned int devfn, int where)
{
	struct gs101_pcie *p = to_gs101_pcie(to_dw_pcie_from_pp(bus->sysdata));

	if (READ_ONCE(p->state) != GS101_PCIE_AN)
		return NULL;
	return dw_pcie_own_conf_map_bus(bus, devfn, where);
}

static struct pci_ops gs101_pcie_root_ops = {
	.map_bus = gs101_pcie_own_map_bus,
	.read = pci_generic_config_read,
	.write = pci_generic_config_write,
};

static void gs101_pcie_rescan(struct gs101_pcie *p)
{
	pci_lock_rescan_remove();
	pci_rescan_bus(p->pci.pp.bridge->bus);
	pci_unlock_rescan_remove();
}

int exynos_pcie_pm_resume(int ch_num)
{
	struct pci_dev *rp, *ep;
	struct gs101_pcie *p;
	unsigned int act;
	int ret = 0;

	if (gs101_pcie_compat_ch(ch_num))
		return -ENODEV;
	guard(mutex)(&gs101_pcie_pm_lock);
	p = gs101_pcie_inst;
	if (!p)
		return -ENODEV;
	rp = gs101_pcie_rp(p);
	ep = gs101_pcie_ep(rp);
	act = gs101_pcie_resume_action(READ_ONCE(p->state) == GS101_PCIE_AN, ep);
	if (act & GS101_PCIE_RES_AN) {
		ret = gs101_pcie_bring_up(p);
		if (!ret) {
			p->pm_ons++;
			if (rp && p->rp_state) {
				pci_load_saved_state(rp, p->rp_state);
				pci_restore_state(rp);
			}
		}
	}
	if (!ret && (act & GS101_PCIE_RES_SCAN))
		gs101_pcie_rescan(p);
	pci_dev_put(ep);
	pci_dev_put(rp);
	return ret;
}
EXPORT_SYMBOL_GPL(exynos_pcie_pm_resume);

void exynos_pcie_pm_suspend(int ch_num)
{
	struct pci_dev *rp, *ep;
	struct gs101_pcie *p;
	unsigned int act;

	if (gs101_pcie_compat_ch(ch_num))
		return;
	guard(mutex)(&gs101_pcie_pm_lock);
	p = gs101_pcie_inst;
	if (!p)
		return;
	rp = gs101_pcie_rp(p);
	ep = gs101_pcie_ep(rp);
	act = gs101_pcie_suspend_action(READ_ONCE(p->state) == GS101_PCIE_AN, ep,
					ep && READ_ONCE(ep->dev.driver));
	if (act & GS101_PCIE_SUS_ENTFERNEN)
		pci_stop_and_remove_bus_device_locked(ep);
	if (act & GS101_PCIE_SUS_AUS) {
		if (rp) {
			pci_save_state(rp);
			kfree(p->rp_state);
			p->rp_state = pci_store_saved_state(rp);
		}
		gs101_pcie_link_off(p);
		p->pm_offs++;
	}
	pci_dev_put(ep);
	pci_dev_put(rp);
}
EXPORT_SYMBOL_GPL(exynos_pcie_pm_suspend);

/* kein ASPM/L1-Substate in C.1/C.2: nichts zu tun */
int exynos_pcie_l1_exit(int ch_num)
{
	return gs101_pcie_compat_ch(ch_num);
}
EXPORT_SYMBOL_GPL(exynos_pcie_l1_exit);

int exynos_pcie_rc_l1ss_ctrl(int enable, int id, int ch_num)
{
	return gs101_pcie_compat_ch(ch_num);
}
EXPORT_SYMBOL_GPL(exynos_pcie_rc_l1ss_ctrl);

int exynos_pcie_register_event(struct exynos_pcie_register_event *reg)
{
	struct gs101_pcie *p;

	guard(mutex)(&gs101_pcie_pm_lock);
	p = gs101_pcie_inst;
	if (!p)
		return -ENODEV;
	guard(mutex)(&p->event_mutex);
	return gs101_pcie_event_set(&p->event_sub, reg);
}
EXPORT_SYMBOL_GPL(exynos_pcie_register_event);

int exynos_pcie_deregister_event(struct exynos_pcie_register_event *reg)
{
	struct gs101_pcie *p;

	guard(mutex)(&gs101_pcie_pm_lock);
	p = gs101_pcie_inst;
	if (!p)
		return -ENODEV;
	guard(mutex)(&p->event_mutex);
	return gs101_pcie_event_clear(&p->event_sub, reg);
}
EXPORT_SYMBOL_GPL(exynos_pcie_deregister_event);

void gs101_pcie_event_raise(struct gs101_pcie *p, u32 event)
{
	unsigned long flags;

	spin_lock_irqsave(&p->event_lock, flags);
	p->event_pending |= event;
	spin_unlock_irqrestore(&p->event_lock, flags);
	schedule_work(&p->event_work);
}

/* Rückruf außerhalb des IRQ; event_mutex hält ein gleichzeitiges Abmelden auf */
static void gs101_pcie_event_work(struct work_struct *w)
{
	struct gs101_pcie *p = container_of(w, struct gs101_pcie, event_work);
	struct exynos_pcie_register_event *sub;
	unsigned long flags;
	u32 ev, bit;

	spin_lock_irqsave(&p->event_lock, flags);
	ev = p->event_pending;
	p->event_pending = 0;
	spin_unlock_irqrestore(&p->event_lock, flags);

	guard(mutex)(&p->event_mutex);
	sub = p->event_sub;
	for (bit = EXYNOS_PCIE_EVENT_LINKDOWN; bit <= EXYNOS_PCIE_EVENT_LINKDOWN_RECOVERY_FAIL;
	     bit <<= 1) {
		if (!(ev & bit) || !gs101_pcie_event_wanted(sub, bit))
			continue;
		sub->notify.event = bit;
		sub->notify.user = sub->user;
		sub->callback(&sub->notify);
	}
}

static int gs101_pcie_wlan_show(struct seq_file *s, void *data)
{
	struct gs101_pcie *p = s->private;
	struct pci_dev *rp, *ep;

	guard(mutex)(&gs101_pcie_pm_lock);
	rp = gs101_pcie_rp(p);
	ep = gs101_pcie_ep(rp);
	seq_printf(s, "Zustand    %s\n", READ_ONCE(p->state) == GS101_PCIE_AN ? "an" : "aus");
	seq_printf(s, "Endgerät   %s\n",
		   !ep ? "keins" : ep->dev.driver ? ep->dev.driver->name : "ohne Treiber");
	seq_printf(s, "An/Aus     %u/%u\n", p->pm_ons, p->pm_offs);
	scoped_guard(mutex, &p->event_mutex)
		seq_printf(s, "Abonnent   %s\n", p->event_sub ? "ja" : "nein");
	pci_dev_put(ep);
	pci_dev_put(rp);
	return 0;
}

static int gs101_pcie_wlan_open(struct inode *inode, struct file *file)
{
	return single_open(file, gs101_pcie_wlan_show, inode->i_private);
}

static ssize_t gs101_pcie_wlan_write(struct file *file, const char __user *ubuf,
				     size_t len, loff_t *ppos)
{
	char buf[8];
	int ret;

	if (len >= sizeof(buf))
		return -EINVAL;
	if (copy_from_user(buf, ubuf, len))
		return -EFAULT;
	buf[len] = '\0';
	if (sysfs_streq(buf, "aus")) {
		exynos_pcie_pm_suspend(GS101_PCIE_WLAN_CH);
	} else if (sysfs_streq(buf, "an")) {
		ret = exynos_pcie_pm_resume(GS101_PCIE_WLAN_CH);
		if (ret)
			return ret;
	} else {
		return -EINVAL;
	}
	return len;
}

static const struct file_operations gs101_pcie_wlan_fops = {
	.owner = THIS_MODULE,
	.open = gs101_pcie_wlan_open,
	.read = seq_read,
	.llseek = seq_lseek,
	.release = single_release,
	.write = gs101_pcie_wlan_write,
};

int gs101_pcie_compat_init(struct gs101_pcie *p)
{
	spin_lock_init(&p->event_lock);
	INIT_WORK(&p->event_work, gs101_pcie_event_work);
	return devm_mutex_init(p->dev, &p->event_mutex);
}

void gs101_pcie_compat_attach(struct gs101_pcie *p)
{
	p->pci.pp.bridge->bus->ops = &gs101_pcie_root_ops;
	debugfs_create_file("wlan", 0600, p->debugfs, p, &gs101_pcie_wlan_fops);
	guard(mutex)(&gs101_pcie_pm_lock);
	gs101_pcie_inst = p;
}

void gs101_pcie_compat_detach(struct gs101_pcie *p)
{
	scoped_guard(mutex, &gs101_pcie_pm_lock)
		gs101_pcie_inst = NULL;
	cancel_work_sync(&p->event_work);
	kfree(p->rp_state);
	p->rp_state = NULL;
}
```

Makefile: `pcie-gs101-y := pcie-gs101-drv.o pcie-gs101-seq.o pcie-gs101-cal.o pcie-gs101-exynos.o`. Kconfig-Hilfe von `PCIE_GS101` um einen Satz ergänzen: „Stellt außerdem die exynos_pcie_*-Funktionen für Googles bcmdhd bereit (Phase C.2).“

- [ ] **Step 4: KUnit + W=1-Bau**

KUnit-Befehl aus Task 1 Step 3. Expected: `Ran 13 tests: passed: 13`.

```bash
cd ~/Projekte/Pixel6/linux && make ARCH=arm64 LLVM=1 O=../linux-out -j24 W=1 drivers/pci/controller/dwc/ > $S/w1.log 2>&1; echo exit=$?; grep -E "pcie-gs101.*(warning|error)" $S/w1.log | head
```
Expected: `exit=0`, keine Zeile.

- [ ] **Step 5: Commit** – `git commit -qm "PCI: gs101: Kompatibilitätsschicht für bcmdhd (exynos_pcie_*), Konfigurationswächter, debugfs wlan"` (alle in Step 1–3 genannten Dateien).

---

### Task 3: DT-Knoten, Paket r45 und Gerätetest der Kompatibilitätsschicht (ohne bcmdhd)

**Files:**
- Modify: `linux/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi`, `scripts/export-gs101-display.sh` (0011 um die Header erweitern), `pmaports/device/testing/linux-postmarketos-gs101/APKBUILD` (pkgrel 45), Patches 0008/0011
- Test: Gerät per RAM-Boot

**Interfaces:**
- Consumes: Task 2 (debugfs `wlan`).
- Produces: DT-Knoten `/wlan` (`compatible = "android,bcmdhd_wlan"`, `ch-num = <1>`); Kernel r45 im lokalen Repo.

- [ ] **Step 1: DT-Knoten** – in `gs101-pixel-common.dtsi` innerhalb des Wurzelknotens `/ { … }` ergänzen:

```dts
	/* C.2: Plattformdaten für Googles bcmdhd (dhd_custom_google.c); WLAN_EN gehört pcie-gs101 */
	wlan {
		compatible = "android,bcmdhd_wlan";
		ch-num = <1>;
	};
```
Prüfen: `make ARCH=arm64 LLVM=1 O=../linux-out exynos/google/gs101-oriole.dtb 2>&1 | grep -iE "warning|error" | head` → keine neue Zeile zu `wlan`.

- [ ] **Step 2: Commit, Export, pkgrel 45, Bau**

```bash
cd ~/Projekte/Pixel6/linux && git add arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi && git commit -qm "arm64: dts: gs101: Plattformknoten für bcmdhd (Phase C.2)"
cd ~/Projekte/Pixel6 && sed -i 's#^\tdrivers/pci/controller/dwc$#\tdrivers/pci/controller/dwc include/linux/exynos-pci-ctrl.h include/linux/exynos-pci-noti.h#' scripts/export-gs101-display.sh && sh scripts/export-gs101-display.sh
cd pmaports && sed -i 's/^pkgrel=32$/pkgrel=45/' device/testing/linux-postmarketos-gs101/APKBUILD && pmbootstrap checksum linux-postmarketos-gs101 && git -c core.abbrev=9 diff --stat
tmux send-keys -t pixel6-build:0.0 "pmbootstrap build --lax --force linux-postmarketos-gs101 && echo BUILD-FERTIG-r45 || echo BUILD-FEHLER-r45" Enter
```
Expected: Export meldet 0008 und 0011 geändert; `BUILD-FERTIG-r45`.
Die sed-Zeile muss genau die `out 0011 …`-Folgezeile treffen; danach `grep -n "0011" -A1 scripts/export-gs101-display.sh` zeigt die Header im Pfad.

- [ ] **Step 3: pmaports-Commit, Patch-Export, Pixel6-Commit**

```bash
cd ~/Projekte/Pixel6/pmaports && git add device/testing/linux-postmarketos-gs101 && git commit -qm "local: linux-postmarketos-gs101: bcmdhd-Kompatibilitätsschicht in pcie-gs101, DT-Knoten wlan (C.2), pkgrel 45"
cd ~/Projekte/Pixel6 && rm -f patches/pmaports/*.patch && git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/" && ls patches/pmaports | wc -l && git add -A patches/pmaports scripts/export-gs101-display.sh && git commit -qm "C.2 Task 3: Kompatibilitätsschicht r45, Patches" && git push -q
```
Expected: 48 Patches.

- [ ] **Step 4: Gerät auf r45 bringen (RAM-Boot) und aufräumen**

Logbuch-Eintrag „Vorhaben“ vorher. Dann:

```bash
A=~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r45.apk
timeout 300 scp -q -l 48000 $A user@172.16.42.1:/tmp/ && ssh user@172.16.42.1 "echo \"$PIN\" | sudo -S -p '' sh -c 'apk add --no-network --allow-untrusted /tmp/$(basename $A) | tail -1; rm -f /etc/modprobe.d/brcmfmac-aus.conf /etc/modprobe.d/brcmfmac-spike.conf /lib/firmware/brcm/brcmfmac4389c1-pcie.*'"
mkdir -p $S/r45 && timeout 180 scp -q user@172.16.42.1:/boot/boot.img user@172.16.42.1:/boot/vendor_boot.img $S/r45/
timeout 15 ssh user@172.16.42.1 "echo \"$PIN\" | sudo -S -p '' systemctl reboot --reboot-argument=bootloader"; for i in $(seq 1 40); do fastboot devices | grep -q 19301 && break; sleep 2; done
timeout 90 fastboot stage $S/r45/vendor_boot.img && timeout 90 fastboot boot $S/r45/boot.img
```
Expected: `#46-postmarketOS` (`uname -v`), `0000:00:00.0` und `0000:01:00.0` vorhanden, `Link oben: Gen2` im Kernel-Log. Hängt `fastboot stage`: Kabel neu stecken lassen (Nutzer), dann wiederholen.

- [ ] **Step 5: Ausgangslage lesen**

```bash
ssh user@172.16.42.1 "echo \"$PIN\" | sudo -S -p '' cat /sys/kernel/debug/pcie-gs101/wlan"
```
Expected: `Zustand an`, `Endgerät ohne Treiber`, `An/Aus 0/0`, `Abonnent nein`.

- [ ] **Step 6: Aus → Wächter → An (Review Focus 1)**

```bash
ssh user@172.16.42.1 "echo \"$PIN\" | sudo -S -p '' sh -c 'echo aus > /sys/kernel/debug/pcie-gs101/wlan; cat /sys/kernel/debug/pcie-gs101/wlan; ls /sys/bus/pci/devices/; head -c 16 /sys/bus/pci/devices/0000:00:00.0/config | od -An -tx1; grep -H . /sys/class/regulator/*/name | grep -iE \"wlan|pcie\" | while IFS=: read f n; do echo \"\$n \$(cat \$(dirname \$f)/state)\"; done; echo an > /sys/kernel/debug/pcie-gs101/wlan; cat /sys/kernel/debug/pcie-gs101/wlan; ls /sys/bus/pci/devices/'"; ssh user@172.16.42.1 "echo \"$PIN\" | sudo -S -p '' python3 ~/pci-check.py --chipid 0000:01:00.0"
```
Expected: nach `aus`: `Zustand aus`, `Endgerät keins` (ohne Treiber entfernt), nur `0000:00:00.0`; `od` zeigt `ff ff …` (kein Hänger); Regler `wlan-en`/`vdd085_pcie1`/`vdd18_pcie1` `disabled`. Nach `an`: `Zustand an`, `Endgerät ohne Treiber`, `An/Aus 1/1`, beide Geräte; Chip-ID `0x10034389`.

- [ ] **Step 7: Wiederholung und Doppelaufrufe (Review Focus 2)**

10× `aus`/`an` in einer Schleife mit `pci-check.py --chipid` nach jedem `an`; danach `aus; aus; an; an`. Expected: jedes Mal Chip-ID `0x10034389`, Zähler am Ende `12/12`, keine Fehlerzeilen (`journalctl -k -b | grep -iE "gs101-pcie|pcieport" | grep -iE "err|fail|warn"` leer bis auf bekannte).

- [ ] **Step 8: Logbuch, Ledger, Commit** – Ergebnis eintragen, `Task 3: complete (…)` ins Ledger, committen, pushen.

---

### Task 4: bcmdhd für das Pixel 6 anpassen und gegen 7.3 bauen

**Files (Baum `~/Projekte/Pixel6/bcmdhd`, Zweig `oriole`):**
- Modify: `Kbuild`, `dhd_custom_google.c`, ggf. weitere Quellen für 7.3-Anpassungen
- Create: `scripts/export-bcmdhd.sh` (Pixel6-Repo)

**Interfaces:**
- Consumes: Header und Exporte aus Task 1/2.
- Produces (für Task 5): `pmaports/device/testing/linux-postmarketos-gs101/bcmdhd4389-3c27c64d.tar.gz` (deterministisch per `git archive`, Präfix `bcm4389-3c27c64d/`) und `bcmdhd-oriole.diff` (`git diff google-basis oriole`, `-p1`).

- [ ] **Step 1: Kbuild anpassen** (je ein Commit-fähiger Schritt; Anker wörtlich aus `Kbuild` des Commits `3c27c64d`)

1. Direkt vor `ifneq ($(CONFIG_SOC_GOOGLE),)` (erstes Vorkommen, Zeile 37) einfügen:
```make
# Pixel 6 / postmarketOS (Phase C.2): Google-Pfad ohne Google-Kernel
CONFIG_SOC_GOOGLE := y
DHDCFLAGS += -DCONFIG_SOC_GOOGLE
```
2. Im Block `ifeq ($(CONFIG_BCMDHD),)` die Zeilen `CONFIG_BROADCOM_WIFI_RESERVED_MEM=y`, `CONFIG_DHD_USE_STATIC_BUF=y`, `CONFIG_BCMDHD_PREALLOC_MEMDUMP=y`, `CONFIG_BCMDHD_OOB_HOST_WAKE=y`, `CONFIG_BCMDHD_GET_OOB_STATE=y` und die zugehörigen `DHDCFLAGS += -D…=$(…)`-Zeilen löschen (sonst wäre das Makro leer, aber definiert).
3. In der Zeile `DHDCFLAGS += -Wall -Werror …` das `-Werror` entfernen.
4. Zeilen mit `-DDHD_COREDUMP`, `-DDHD_SSSR_DUMP`, `-DDHD_SSSR_COREDUMP`, `-DWAKEUP_KSOFTIRQD_POST_NAPI_SCHEDULE`, `-DDHD_PCIE_RUNTIMEPM -DMAX_IDLE_COUNT=5` löschen.
Prüfen: `grep -nE "Werror|COREDUMP|SSSR|KSOFTIRQD|RUNTIMEPM|RESERVED_MEM|OOB_HOST_WAKE" Kbuild` → nur Kommentare oder nichts.

- [ ] **Step 2: Strom über pcie-gs101** – in `dhd_custom_google.c`:

In `dhd_wlan_init_gpio()` den Block
```c
	wlan_reg_on = of_get_named_gpio(root_node, WIFI_WL_REG_ON_PROPNAME, 0);
	if (!gpio_is_valid(wlan_reg_on)) {
		DHD_ERROR(("Invalid gpio pin : %d\n", wlan_reg_on));
		return -ENODEV;
	}
```
ersetzen durch
```c
	wlan_reg_on = of_get_named_gpio(root_node, WIFI_WL_REG_ON_PROPNAME, 0);
	if (!gpio_is_valid(wlan_reg_on)) {
		/* Pixel 6/pmOS (C.2): WLAN_EN gehört pcie-gs101 (pm_resume/pm_suspend) */
		DHD_ERROR(("%s: kein wl_reg_on, Strom über pcie-gs101\n", __FUNCTION__));
		return 0;
	}
```
und am Anfang von `dhd_wlan_power()` nach den `DHD_INFO`-Zeilen:
```c
	if (!gpio_is_valid(wlan_reg_on)) {
		/* Pixel 6/pmOS (C.2): an kommt mit pm_resume (carddetect/plat_pcie_resume) */
		if (!onoff)
			exynos_pcie_pm_suspend(pcie_ch_num);
		return 0;
	}
```

- [ ] **Step 3: Bauen gegen den Kernel (Host) und anpassen bis fehlerfrei**

Vorbereitung eines Kernel-Ausgabebaums mit der **pmaports-Config**:
```bash
cd ~/Projekte/Pixel6/linux && mkdir -p ../linux-c2 && cp ../pmaports/device/testing/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64 ../linux-c2/.config && make ARCH=arm64 LLVM=1 O=../linux-c2 olddefconfig && make ARCH=arm64 LLVM=1 O=../linux-c2 -j24 modules_prepare && make ARCH=arm64 LLVM=1 O=../linux-c2 -j24 M=drivers/pci/controller/dwc modules
make ARCH=arm64 LLVM=1 O=../linux-c2 -j24 M=$HOME/Projekte/Pixel6/bcmdhd KBUILD_MODPOST_WARN=1 modules > $S/bcmdhd.log 2>&1; echo exit=$?; grep -cE "error:" $S/bcmdhd.log; grep -E "error:" $S/bcmdhd.log | head -20
```
Ziel: `exit=0`, `bcmdhd4389.ko` entsteht, `modpost` meldet keine unbekannten Symbole außer den `exynos_pcie_*` (die kennt nur das pcie-gs101-Modul; ok, wenn sie in `../linux-c2/drivers/pci/controller/dwc/Module.symvers` stehen).
**Vorgehen bei Fehlern** (je Fehlerart eine Ruling-Zeile im Ledger, kleinste Änderung, Kommentar `/* Pixel 6/pmOS (C.2): … */`):
- API-Änderung 6.18 → 7.3 (Signatur, umbenannte Funktion, entfernter Header): an die 7.3-API anpassen, in einem `#if LINUX_VERSION_CODE >= KERNEL_VERSION(7, 0, 0)`-Zweig, wenn bcmdhd dort schon Versionsweichen hat; sonst direkt.
- Fehlende Google-Kernel-Header (`soc/google/…`, `linux/platform_data/sscoredump.h` …): prüfen, ob sie nur unter abgeschalteten Schaltern (Step 1) stehen; sonst den Schalter in Kbuild ausschalten statt Header nachzubauen.
- Warnungen ohne `-Werror` ignorieren, aber zählen (`grep -c warning:`) und im Ledger notieren.
Nach jedem grünen Teilstand `git -C ~/Projekte/Pixel6/bcmdhd commit -qam "…"`.

- [ ] **Step 4: Export-Skript und Artefakte**

`scripts/export-bcmdhd.sh`:
```sh
#!/bin/sh
# Exportiert bcmdhd (Phase C.2) für pmaports: deterministischer Tarball des
# Google-Commits und die eigenen Änderungen als -p1-Diff.
set -eu
R="$(cd "$(dirname "$0")/.." && pwd)"
B="$R/bcmdhd"
P="$R/pmaports/device/testing/linux-postmarketos-gs101"
C=3c27c64da28d46fdf0298e0956381cf6fac5d83d
T="$P/bcmdhd4389-${C%${C#????????}}.tar.gz"
git -C "$B" archive --format=tar.gz --prefix="bcm4389-${C%${C#????????}}/" "$C" > "$T.neu"
if [ -f "$T" ] && cmp -s "$T" "$T.neu"; then rm "$T.neu"; else mv "$T.neu" "$T"; fi
git -C "$B" diff google-basis oriole > "$P/bcmdhd-oriole.diff"
sha256sum "$T" "$P/bcmdhd-oriole.diff"
```
Ausführen zweimal: Expected: identische sha256 des Tarballs bei beiden Läufen (deterministisch); Diff nicht leer.

- [ ] **Step 5: Ledger, Commit** – `bcmdhd`-Commits stehen; Pixel6-Repo: `git add scripts/export-bcmdhd.sh && git commit && git push`.

---

### Task 5: Pakete (Kernel mit bcmdhd r46, Firmware, Gerät r9)

**Files (pmaports, `device/testing/`):**
- Modify: `linux-postmarketos-gs101/APKBUILD` (pkgrel 46, Quellen, `prepare/build/package`), `device-google-oriole/APKBUILD` (pkgrel 9)
- Create: `firmware-google-oriole-wlan/APKBUILD` + 5 Firmwaredateien; `device-google-oriole/oriole-wlan.conf`, `device-google-oriole/90-oriole-wlan.conf`

**Interfaces:**
- Consumes: Task 4 Artefakte.
- Produces: `bcmdhd4389.ko` unter `/usr/lib/modules/<ver>/extra/` im Kernelpaket; Paket `firmware-google-oriole-wlan`; Gerätepaket lädt das Modul.

- [ ] **Step 1: Kernel-APKBUILD**

Ergänzen:
```sh
_bcmdhd_commit="3c27c64da28d46fdf0298e0956381cf6fac5d83d"
_bcmdhd_dir="$srcdir/bcm4389-${_bcmdhd_commit:0:8}"
```
`makedepends` um `patch` ergänzen; `source` um `bcmdhd4389-${_bcmdhd_commit:0:8}.tar.gz` und `bcmdhd-oriole.diff` (Endung `.diff`, damit `default_prepare` es **nicht** auf den Kernel anwendet). In `prepare()` nach `default_prepare`:
```sh
	patch -d "$_bcmdhd_dir" -p1 < "$srcdir"/bcmdhd-oriole.diff
```
In `build()` nach dem Kernel-`make`:
```sh
	make -C "$builddir" ARCH="$_carch" LLVM=1 M="$_bcmdhd_dir" modules
```
In `package()` nach dem bestehenden `make modules_install dtbs_install …`, vor `rm -f …/build …/source`:
```sh
	make -C "$builddir" ARCH="$_carch" LLVM=1 M="$_bcmdhd_dir" \
		INSTALL_MOD_PATH="$pkgdir"/usr INSTALL_MOD_STRIP=1 modules_install
```
`pkgrel=46`, `pmbootstrap checksum linux-postmarketos-gs101`.

- [ ] **Step 2: Firmwarepaket**

```bash
cd ~/Projekte/Pixel6/pmaports/device/testing && mkdir -p firmware-google-oriole-wlan && cd firmware-google-oriole-wlan && F=~/Projekte/Pixel6/stock/fw-wlan-bt && cp $F/fw_bcmdhd.bin $F/bcmdhd.cal $F/bcmdhd.cal_ROW $F/bcmdhd_clm.blob $F/bcmdhd_clm.blob_ROW .
```
`APKBUILD`:
```sh
# Lokal und privat: WLAN-Firmware aus dem Stock-Image des Pixel 6
# (Android 17 CP3A.261005.002.A1). Nicht veröffentlichen.
pkgname=firmware-google-oriole-wlan
pkgver=20.101.91
pkgrel=0
pkgdesc="BCM4389-WLAN-Firmware, NVRAM und CLM des Pixel 6 (Stock, privat)"
url="https://developers.google.com/android/images"
arch="aarch64"
license="proprietary"
options="!check !strip !archcheck !tracedeps pmb:cross-native"
source="fw_bcmdhd.bin bcmdhd.cal bcmdhd.cal_ROW bcmdhd_clm.blob bcmdhd_clm.blob_ROW"

package() {
	local f
	for f in $source; do
		install -Dm644 "$srcdir/$f" "$pkgdir/usr/lib/firmware/$f"
	done
}
```
`pmbootstrap checksum firmware-google-oriole-wlan`.

- [ ] **Step 3: Gerätepaket**

`oriole-wlan.conf` (Inhalt eine Zeile): `bcmdhd4389`
`90-oriole-wlan.conf`:
```ini
# bcmdhd legt Zusatz-Schnittstellen an, die NetworkManager nicht verwalten soll
[keyfile]
unmanaged-devices=interface-name:p2p-dev-*;interface-name:aware_nmi*;interface-name:wlan1
```
APKBUILD: `depends` um `firmware-google-oriole-wlan` ergänzen; `source` um beide Dateien; in `package()`:
```sh
	install -Dm644 "$srcdir"/oriole-wlan.conf "$pkgdir"/usr/lib/modules-load.d/oriole-wlan.conf
	install -Dm644 "$srcdir"/90-oriole-wlan.conf \
		"$pkgdir"/usr/lib/NetworkManager/conf.d/90-oriole-wlan.conf
```
`pkgrel=9`, `pmbootstrap checksum device-google-oriole`.

- [ ] **Step 4: Bauen**

```bash
tmux send-keys -t pixel6-build:0.0 "pmbootstrap build --lax --force linux-postmarketos-gs101 firmware-google-oriole-wlan device-google-oriole && echo BUILD-FERTIG-r46 || echo BUILD-FEHLER-r46" Enter
```
Expected: `BUILD-FERTIG-r46`; `tar -tzf …/linux-postmarketos-gs101-7.3-r46.apk | grep -E "extra/bcmdhd4389.ko|modules.dep$"` zeigt beide; `tar -xzf … -O usr/lib/modules/*/modules.dep | grep bcmdhd4389` zeigt `extra/bcmdhd4389.ko.zst: kernel/drivers/pci/controller/dwc/pcie-gs101.ko.zst …` (Abhängigkeit zu pcie-gs101).

- [ ] **Step 5: Commits, Patch-Export** – pmaports je Paket ein `local:`-Commit; Patches neu exportieren (wie Task 3 Step 3); Pixel6 committen und pushen.

---

### Task 6: Gerät – Laden, Scan, WPA2, Datenverkehr

**Files:** keine (Gerät, Logbuch, Ledger, Logs unter `docs/wlan/2026-10-14-c2-geraet/`)

- [ ] **Step 1: Pakete installieren, mit Sperre RAM-booten**

Logbuch „Vorhaben“. Kernel-APK gedrosselt kopieren, Firmware- und Gerätepaket ebenso; `apk add` aller drei; **Sperre gegen Autoload** (systemd-modules-load lädt per Namen, `blacklist` wirkt dort nicht): `echo "install bcmdhd4389 /bin/false" > /etc/modprobe.d/bcmdhd-aus.conf`. Boot-Images holen, RAM-Boot wie Task 3 Step 4.
Expected: `#47-postmarketOS`, `lsmod | grep bcmdhd` leer, `/usr/lib/firmware/fw_bcmdhd.bin` vorhanden.

- [ ] **Step 2: Laden von Hand**

```bash
ssh user@172.16.42.1 "echo \"$PIN\" | sudo -S -p '' sh -c 'echo MARKE-BCMDHD > /dev/kmsg; modprobe --ignore-install bcmdhd4389; sleep 8; cat /sys/kernel/debug/pcie-gs101/wlan'; ip -br link | grep -vE '^(lo|usb)'; journalctl -k -b --no-pager | sed -n '/MARKE-BCMDHD/,\$p' | grep -iE 'dhd|wl_|bcmdhd|error|fail' | head -60"
```
Expected: `wlan0` vorhanden mit MAC aus `/chosen/config/wlan_mac1`; `Abonnent ja`; Zustand `aus` (Firmware wird erst bei „up“ geladen) oder `an`; keine Oops. Bei Firmware-/NVRAM-Namensfehlern: angefragte Namen aus dem Log ins Firmwarepaket (Ruling).

- [ ] **Step 3: Hochfahren, Scan**

`nmcli radio wifi on; nmcli device wifi rescan; nmcli -f SSID,CHAN,RATE,SIGNAL,SECURITY device wifi list ifname wlan0`. Expected: Firmware-Version `20.101.91` im Log, Zustand `an`, Netze auf 2,4 und 5 GHz.

- [ ] **Step 4: WPA2 verbinden** – `sudo nmcli connection up WLAN-B` (gespeichertes Profil). Expected: `connected`, IPv4 per DHCP, `ping -c5 -I wlan0 <Router>` und `9.9.9.9` ohne Verlust, `getent hosts postmarketos.org`.

- [ ] **Step 5: Datenverkehr**

100-MB-Download mit Zeitmessung (`wget -q -O /dev/null https://fsn1-speed.hetzner.com/100MB.bin`, Durchsatz berechnen), danach 10 min Dauerverkehr (Schleife aus Downloads) mit `journalctl -k -f`-Prüfung auf `TRAP|trap|Firmware|linkdown|error`. Nutzer prüft Firefox. Expected: Download vollständig, keine Firmware-Traps, Verbindung bleibt.
**Wenn Traps/PCIe-Fehler:** Ruling „DMA 32 Bit“: in `bcmdhd/Kbuild` `-DDHD_SET_PCIE_DMA_MASK_FOR_GS101` entfernen (ohne Makro bleibt die PCI-Standardmaske 32 Bit), Task 4 Step 4 + Task 5 Step 4 (pkgrel 47) und Schritt 5 wiederholen.

- [ ] **Step 6: Logs sichern, Logbuch, Ledger, Commit**

---

### Task 7: Gerät – Aus/An, rmmod, WPA3/802.1X, Strom, Rückschritte

- [ ] **Step 1: WLAN aus/an** – 10× `nmcli radio wifi off; sleep 3; cat /sys/kernel/debug/pcie-gs101/wlan; nmcli radio wifi on;` warten bis `connected`. Expected: bei „aus“ `Zustand aus`, `Endgerät bcmdhd…` (gebunden, bleibt bestehen), Regler `disabled`; bei „an“ verbunden, Ping ok.
- [ ] **Step 2: `ip link set wlan0 down/up`** – 5×, gleiche Erwartung.
- [ ] **Step 3: rmmod/modprobe (Review Focus 3)** – im verbundenen Zustand 10× `modprobe -r bcmdhd4389; cat …/wlan; modprobe --ignore-install bcmdhd4389`; Expected: nach `rmmod` `Zustand aus`, `Endgerät keins`, kein Oops; nach `modprobe` `wlan0` zurück, Verbindung wieder da.
- [ ] **Step 4: WPA3/Mischbetrieb und 802.1X** – mit Nutzer: verfügbare Netze testen (Heimnetz/Firma). Nicht verfügbare als „offen“ ins Ledger.
- [ ] **Step 5: Strom** – verbunden, Display aus, `~/stromlog5d.sh` als `systemd-run`-Unit 10 min; Vergleich mit Chip aus (`nmcli radio wifi off`). Werte ins Logbuch.
- [ ] **Step 6: Rückschritte (Review Focus 5)** – Sperre entfernen (`rm /etc/modprobe.d/bcmdhd-aus.conf`), Autoload beim nächsten Start; Display 5× aus/an; UFS 1 GB schreiben/lesen (sha256 gleich); Neustart aus pmOS (RAM-Boot r46 → normaler Neustart nur nach Flashen sinnvoll – hier `reboot` und erneuter RAM-Boot, Prüfung `uname -v`); Ausschalten mit `poweroff`.
- [ ] **Step 7: Logbuch, Ledger, Commit**

---

### Task 8: Abschluss

- [ ] **Step 1: Abschluss-Review** – `review-package` über `linux` (`master..c2-bcmdhd`) und `bcmdhd` (`google-basis..oriole`), Reviewer auf dem stärksten Modell mit Spec, Plan, Review Focus und Ledger-Rulings; Befunde nach executing-plans behandeln (ein Fix-Durchgang, je Fix RED→GREEN).
- [ ] **Step 2: Flashen nach Freigabe** – Nutzer fragen; nach „ja“: `fastboot flash boot_a`/`vendor_boot_a` mit den r46-Images (bzw. Fix-Stand), Neustart, Autoload, Verbindung.
- [ ] **Step 3: Doku** – `CLAUDE.md` (Status C.2, Fakten: bcmdhd, Kompatibilitätsschicht, debugfs `wlan`, Notschalter `install bcmdhd4389 /bin/false`, Firmwarepaket), `docs/roadmap.md` (C.2 erledigt, C.2b Hotspot als nächstes), Spec-Status, Ledger-Abschluss, Patches exportiert, alles gepusht.
- [ ] **Step 4: Aufräumen** – Spike-Zweige bleiben (`spike-brcmfmac`, `spike/brcmfmac`); `quellen/bcmdhd4389-a17` bleibt als Referenz.
