#!/usr/bin/env python3
"""Schneidet Googles Ladealgorithmus aus google_battery.c/google_bms.c für den Vergleich auf dem Rechner aus."""
import re
import sys

Q = sys.argv[1]
bat, bms = open(Q + "/google_battery.c").read(), open(Q + "/google_bms.c").read()


def fn(t, name):
    m = re.search(r"^(?:static )?(?:int|bool|void|u32)\s+" + name + r"\([^;{]*?\)\s*\n\{", t, re.M)
    if not m:
        sys.exit("fehlt: " + name)
    return t[m.start():t.index("\n}", m.end()) + 3]


for n in ("gbms_aafv_get_offset", "gbms_msc_round_fv_uv", "gbms_msc_get_last_voltage_idx", "gbms_msc_voltage_idx_merge_tiers",
          "gbms_msc_temp_idx", "gbms_msc_voltage_idx"):
    print(fn(bms, n))
for n in ("msc_logic_soft_jeita", "msc_logic_irdrop", "msc_pm_hold", "aafv_update_float_voltage", "msc_logic"):
    print(fn(bat, n))
