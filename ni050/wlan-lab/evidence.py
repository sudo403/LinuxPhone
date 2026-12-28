"""Keep only expected VM checkpoints and build hashes."""
import hashlib
import json
from pathlib import Path
import sys


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


log, kernel, rootfs = map(Path, sys.argv[1:])
base = Path(__file__).parent
text = log.read_text(errors="replace")
checkpoints = [line.removeprefix("NI050-WLAN ") for line in text.splitlines()
               if line.startswith("NI050-WLAN ")]
if checkpoints != ["boot", "two mac80211_hwsim devices", "simulated AP",
                   "WPA2 profile DHCP DNS HTTPS", "2 MiB via wlan0 SHA256",
                   "signed APK installed in RAM", "BlueZ tools and edge without display",
                   "untrusted certificate rejected",
                   "disassociated without IP", "profile reload and reconnect", "PASS"]:
    raise ValueError("incomplete guest evidence")
if "reboot: Power down" not in text or any(x in text for x in ("WARNING:", "BUG:", "Oops:", "Kernel panic")):
    raise ValueError("guest shutdown")
config = (kernel / ".config").read_text().splitlines()
for option in ["MAC80211_HWSIM", "CFG80211_REQUIRE_SIGNED_REGDB", "RFKILL", "NET_NS"]:
    if f"CONFIG_{option}=y" not in config:
        raise ValueError(option)
for option in ["PCIE_GS101", "SCSI_UFSHCD", "USB", "VIRTIO_NET", "WLAN_VENDOR_BROADCOM"]:
    if any(line.startswith(f"CONFIG_{option}=") for line in config):
        raise ValueError(option)
print(json.dumps({"platform": "QEMU ARM64 Linux virt, two mac80211_hwsim radios",
                  "physical": "NOT TESTED", "checks": checkpoints,
                  "sha256": {"squashfs": digest(rootfs), "Image": digest(kernel / "arch/arm64/boot/Image"),
                             "kernel.config": digest(kernel / ".config"),
                             **{p: digest(base / p) for p in ("init", "guest.sh", "https.py",
                                                               "client.conf", "build.sh", "virt.fragment",
                                                               "run.sh", "evidence.py")}}}, indent=2))
