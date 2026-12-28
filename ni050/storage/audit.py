"""Fail closed on a changed Kconfig, DTB, Image or probe pairing."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def require(value, msg):
    if not value:
        raise ValueError(msg)


def inspect(profile, kernel, kit=None):
    probe = profile == "storage-probe"
    config = kernel / ".config"
    image = kernel / "arch/arm64/boot/Image"
    dtb = image.parent / "dts/exynos/google/gs101-oriole.dtb"
    cfg = dict(re.findall(r"^CONFIG_(\w+)=([ym])$", config.read_text(), re.M))
    for key in ("MODULE_SIG_FORCE", "DEBUG_FS_ALLOW_NONE", "GS101_ACPM_TMU",
                "BATTERY_MAX77759_FG_MODEL", "CHARGER_MAX77759"):
        require(cfg.get(key) == "y", key)
    for key in ("SCSI_UFSHCD", "SCSI_UFSHCD_PLATFORM", "SCSI_UFS_EXYNOS", "PHY_SAMSUNG_UFS"):
        require(cfg.get(key) == ("y" if probe else None), key)
    require(cfg.get("PCIE_GS101") == ("y" if profile == "wifi-probe" else None), "PCIE_GS101")
    if probe:
        for key in ("BLK_DEV_SD BLK_DEV_SR CHR_DEV_SG CHR_DEV_ST BLK_DEV_BSG SCSI_UFS_BSG "
                    "RPMB SCSI_UFS_CRYPTO SCSI_UFS_HWMON SCSI_UFS_FAULT_INJECTION SWAP SUSPEND "
                    "HIBERNATION KEXEC KEXEC_FILE VFIO PM_DEBUG PCI WLAN EXT4_FS F2FS_FS BTRFS_FS SQUASHFS DRM").split():
            require(key not in cfg, key)
    dts = subprocess.check_output([kernel/"scripts/dtc/dtc", "-qqq", "-I", "dtb", "-O", "dts", dtb],
                                  text=True)
    require("nura,storage-qualification-complete" not in dts, "qualification flag")
    nodes = {}
    for name in ("ufs@14700000", "phy@14704000", "regulator-1", "pcie@14520000"):
        node = re.findall(rf"^\s*{name} \{{([^{{}}]*)\}};", dts, re.M)
        require(len(node) == 1, name)
        nodes[name] = node[0]
        expected = "okay" if (probe and name in ("ufs@14700000","phy@14704000")) or (not probe and name.startswith("pcie")) else "disabled"
        require(f'status = "{expected}";' in node[0], name + " status")
    require('"ufs-vcc"' in nodes["regulator-1"], "regulator")
    require('0x214 0x04' in nodes["ufs@14700000"] and 'dma-coherent;' in nodes["ufs@14700000"], "IRQ/DMA")
    if probe:
        require("pinctrl-" not in nodes["ufs@14700000"], "default pinmux before guard")
        require("nura,verified-gpt-geometry" not in dts, "unexpected GPT grant")
    binary = image.read_bytes()
    require(binary[56:60] == b"ARM\x64", "ARM64 Image")
    for tag in (b"NI050 BLOCKED UFS qualification pending", b"NI050 STOP lane=", b"NI052 STOP handoff",
                b"NI050 GEOMETRY ", b"NI050 DENY SCSI", b"NI050 GPT ", b"NI050 COMPLETE"):
        require((tag in binary) == probe, tag)
    sm = (kernel/"System.map").read_text()
    for symbol in ("ufshcd_init", "ufshcd_queuecommand"):
        require(bool(re.search(rf"\b{symbol}$", sm, re.M)) == probe, symbol)
    if probe:
        for symbol in ("sd_probe", "sg_init", "ufs_bsg_probe", "ufshcd_async_scan"):
            require(not re.search(rf"\b{symbol}$", sm, re.M), symbol)
    release = dict(Image=image, **{"kernel.config": config, "gs101-oriole.dtb": dtb})
    if kit:
        for name, origin in release.items():
            require((kit/name).read_bytes() == origin.read_bytes(), name)
        require((kit/"vendor_boot.img").read_bytes().count(dtb.read_bytes()) == 1, "embedded DTB")
    return {name: hashlib.sha256(f.read_bytes()).hexdigest() for name, f in release.items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("profile", choices=("desktop", "rescue", "storage-probe", "wifi-probe"))
    cli.add_argument("kernel", type=Path)
    cli.add_argument("kit", type=Path, nargs="?")
    args = cli.parse_args()
    print(json.dumps({args.profile: inspect(args.profile, args.kernel, args.kit)}, indent=2))
