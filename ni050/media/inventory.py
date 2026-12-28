"""Read only a prefiltered Android inventory or names already exposed by sysfs."""
import argparse
import json
from pathlib import Path


def android(path):
    data = json.loads(path.read_text())
    if "ro.product.device oriole" not in data["platform"]:
        raise ValueError("wrong platform")
    names = {v for a in data.values() if isinstance(a, list) for v in a}
    expected = {
        "modem": ["cpif cp_interface", "cpif", "umts_boot0", "umts_ipc0", "umts_rfs0", "rild_exynos"],
        "gps": ["spi5.0 brcm gps spi", "bcm47765", "lhd", "gpsd", "gps.default.so"],
        "cameras": ["lwis-sensor-imx355", "lwis-sensor-imx386", "lwis-sensor-gn1"],
        "audio": ["aoc_core", "aoc_alsa_dev", "snd_soc_cs35l41_spi"],
        "sensors": ["android.hardware.sensors.ISensors/default", "aoc_channel_dev"],
        "fingerprint": ["odm:goodixfp goodix_fp", "android.hardware.biometrics.fingerprint.IFingerprint/default"]
    }
    checks = {k: {x: x in names for x in wanted} for k, wanted in expected.items()}
    checks["modem"]["pcie0_s51xx"] = any(
        v.startswith("0000:01:00.0 ") and v.endswith("/s51xx") for v in data["pci"])
    checks["modem"]["g5123b"] = any(v.startswith("gsm.version.baseband g5123b-") for v in data["platform"])
    return checks


def linux(root):
    # Never open control nodes or the packet interfaces. Presence does not prove operation.
    paths = ("sys/bus/platform/drivers/cp_interface", "sys/bus/pci/drivers/s51xx",
             "dev/umts_boot0", "dev/umts_ipc0", "dev/umts_rfs0", "sys/class/net/rmnet0",
             "sys/module/bcm47765", "sys/module/bbd_pps_gpio", "sys/module/gs101_csis",
             "sys/module/imx355", "sys/module/imx386", "sys/module/s5kgn1",
             "sys/module/snd_usb_audio", "sys/module/aoc_core")
    return {key: (root/key).exists() for key in paths}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    src = cli.add_mutually_exclusive_group(required=True)
    src.add_argument("--android-json", type=Path)
    src.add_argument("--linux-root", type=Path)
    a = cli.parse_args()
    checks = android(a.android_json) if a.android_json else linux(a.linux_root)
    print(json.dumps(checks, indent=2, sort_keys=True))
