"""Exercise unmodified functions extracted from the probe's actual overlay."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

base = Path(__file__).resolve().parent
overlay, qemu = (Path(x).resolve() for x in sys.argv[1:])
files = {
    "phy/samsung/phy-gs101-ufs.c": ["gs101_phy_wait_for_calibration"],
    "phy/samsung/phy-samsung-ufs.c": ["samsung_ufs_phy_init", "samsung_ufs_phy_calibrate",
                                     "samsung_ufs_phy_power_on"],
    "ufs/host/ufs-exynos.c": ["gs101_ufs_pre_link", "ni052_check_handoff", "exynos_ufs_phy_init", "exynos_ufs_pre_link"],
    "ufs/core/ufshcd.c": ["ufshcd_hba_execute_hce", "ufshcd_link_startup",
                           "ufshcd_device_reset", "ni_uic", "__ufshcd_send_uic_cmd",
                           "ni_query", "ni_dev_ok", "ufshcd_issue_dev_cmd"],
}
chunks = []
sources = {}
for source, names in files.items():
    src = (overlay/"drivers"/source).read_text()
    sources[source] = hashlib.sha256(src.encode()).hexdigest()
    if source.endswith("/ufshcd.c"):
        # Pin the reviewed dispatch sites. This is a change detector, not a proof of behavior.
        for call, n in [("ufshcd_send_command(hba, cmd, hwq);", 2),
                        ("ufshcd_issue_dev_cmd(hba, cmd, tag,", 3),
                        ("__ufshcd_issue_tm_cmd(hba,", 2),
                        ("ufshcd_dispatch_uic_cmd(hba, uic_cmd);", 1),
                        ('ni_stop("TM");\n\treturn -EPERM;', 1),
                        ('ni_stop("host_reset");\n\treturn -EPERM;', 1),
                        ('ni_stop("link_recovery");\n\treturn -EPERM;', 1),
                        ('ni_stop("host_restore");\n\treturn -EPERM;', 1),
                        ('xchg(&claimed, 1)', 1),
                        ('ni_stop("EH");\n\treturn;', 1)]:
            if src.count(call) != n:
                raise ValueError("review dispatch site " + call)
        chunks += [re.search(r"^#define DME_LINKSTARTUP_RETRIES +\d+$", src, re.M).group()]
    for name in names:
        pattern = rf"^static (?:int|void|bool|inline bool)\s+{name}\([^;{{]*\)\n\{{.*?^\}}"
        matches = re.findall(pattern, src, re.M | re.S)
        if len(matches) != 1:
            raise ValueError(name)
        if name == "gs101_ufs_pre_link":
            link = matches[0]
        else:
            chunks += matches
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    inc = path / "callbacks.inc"
    (path / "prelink.inc").write_text(link+"\n")
    inc.write_text("\n".join(chunks) + "\n")
    ndk = Path(os.environ.get("NDK_BIN", "/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin"))
    common = ["-std=c11", "-Wall", "-Werror", "-O1", "-I", path, base/"callbacks.c"]
    subprocess.run(["clang", *common, "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    "-o", path/"host"], check=True)
    subprocess.run([ndk/"aarch64-linux-android35-clang", *common, "-static", "-o", path/"arm"], check=True)
    host = subprocess.check_output([path/"host"], text=True)
    arm = subprocess.check_output([qemu, path/"arm"], text=True,
                                  env=dict(os.environ, LD_LIBRARY_PATH=str(qemu.parent.parent/"lib")))
    if host != arm:
        raise ValueError("cross architecture mismatch")
    print(json.dumps({"result": host.strip(), "targets": ["host ASan+UBSan", "ARM64 QEMU user"],
                      "functions": files, "link_sha256": hashlib.sha256(link.encode()).hexdigest(), "overlay_sha256": sources, "source_sha256": hashlib.sha256(inc.read_bytes()).hexdigest()}, indent=2))
