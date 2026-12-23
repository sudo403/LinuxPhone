#!/usr/bin/env python3
"""Tests for src/oriole-boot-log with a made-up log. No device access."""
import os
import stat
import subprocess
import sys
import tempfile

S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "oriole-boot-log")
LOG = b"""[   2.670159] [I] [PMIC] S2MPG10 PWRONSRC 0x80
[   2.670208] [I] [PMIC] S2MPG10 OFFSRC 0xa0
[   2.670294] [I] [PMIC] S2MPG11 OFFSRC 0x21
[   2.694683] [I] [BMS] [MG5] SOC(99), VCELL(4324), INOW(-531), IAVG(-131)
[   2.695412] [I] [BMS] fship 0x0
Reboot Info:
  RST_STAT: 0xc0000 - PIN_RESET | PO_RESET
  GSA_RESET_STATUS: 0x10 - GSA_INTERMEDIATE_RESET
  Reboot reason: 0xcfce - UVLO
[  13.083055] [I] [AND] Starting Linux kernel ...
"""
fail = []


def check(name, ok):
    print("%s %s" % ("ok  " if ok else "FAIL", name))
    if not ok:
        fail.append(name)


def run(d, content, offset=4096):
    m = os.path.join(d, "mem")
    with open(m, "wb") as f:
        f.write((b"\xff" * offset + content).ljust(offset + 8192, b"\0"))
    r = subprocess.run([sys.executable, S, "--memory", m, "--offset", str(offset), "--dir", d + "/log"],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


with tempfile.TemporaryDirectory() as d:
    rc, out = run(d, LOG + b"\0\1older boot, Reboot reason: 0x1 - wrong")
    files = os.listdir(d + "/log")
    check("exit status 0, one file", rc == 0 and len(files) == 1)
    for part in ("reason 0xcfce - UVLO", "RST_STAT 0xc0000 - PIN_RESET | PO_RESET", "S2MPG10 OFFSRC 0xa0",
                 "S2MPG11 OFFSRC 0x21", "fship 0x0", "SOC(99), VCELL(4324)"):
        check("summary: " + part, part in out)
    t = open(d + "/log/" + files[0]).read()
    check("remains of older boots cut off", "older boot" not in t and t.endswith("Starting Linux kernel ...\n"))
    check("file for root only", stat.S_IMODE(os.stat(d + "/log/" + files[0]).st_mode) == 0o600)
    check("directory for root only", stat.S_IMODE(os.stat(d + "/log").st_mode) == 0o700)

    rc, out = run(d, b"")
    check("empty area: nothing stored", rc == 0 and "no bootloader log" in out and len(os.listdir(d + "/log")) == 1)

    rc, out = run(d, b"S2MPG10 PWRONSRC 0x80\n")
    check("missing fields shown as ?", rc == 0 and "reason ?" in out)

    for i in range(40):
        open(d + "/log/boot-20200101-0000%02d-x.log" % i, "w").close()
    open(d + "/log/other.txt", "w").close()
    run(d, LOG)
    left = sorted(os.listdir(d + "/log"))
    check("only the newest 30 kept", len([f for f in left if f.startswith("boot-")]) == 30)
    check("own new file kept, foreign file untouched", "other.txt" in left and any(not f.startswith("boot-2020") for f in left if f.startswith("boot-")))

sys.exit(1 if fail else 0)
