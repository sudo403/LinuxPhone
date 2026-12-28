"""Select signed modules from a single fresh GS101 build. Never load a driver."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import struct
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check import build

ROOTS = ("gs101-csis", "slg51000-regulator", "imx355", "imx386", "s5kgn1",
         "ak7377", "bcm47765", "bbd_pps_gpio", "snd-usb-audio")
FLAGS = ("VIDEO_GS101_CSIS REGULATOR_SLG51000 VIDEO_IMX355 VIDEO_IMX386 "
         "VIDEO_S5KGN1 VIDEO_AK7377 BCM_GPS_SPI_DRIVER BCM_GPS_PPS_DRIVER "
         "SND_USB_AUDIO").split()
MAGIC = b"~Module signature appended~\n"


def require(value, reason):
    if not value:
        raise ValueError(reason)


def inspect_dt(k, dt):
    s = sp.check_output([k/"scripts/dtc/dtc", "-qqq", "-I", "dtb", "-O", "dts", dt], text=True)
    for node in ("pcie@11920000", "pcie@14520000", "cpif", "cs35l41@0", "cs35l41@1",
                 "flash-led@63", "ufs@14700000", "phy@14704000", "regulator-1"):
        blocks = re.findall(r"^\s*" + node + r" \{(.*?)\n\s*\};", s, re.M | re.S)
        require(len(blocks) == 1 and 'status = "disabled";' in blocks[0], node)
    for compatible in ("google,gs101-csis", "sony,imx355", "sony,imx386", "samsung,s5kgn1",
                       "dlg,slg51000", "asahi-kasei,ak7377", "ssp-spi,bcm4775"):
        require('compatible = "' + compatible + '";' in s, compatible)
    return hashlib.sha256(dt.read_bytes()).hexdigest()


def verify(module, plain, cert, release):
    blob = sp.check_output(["zstd", "-dc", module]) if module.suffix == ".zst" else module.read_bytes()
    require(blob.endswith(MAGIC) and blob.startswith(plain.read_bytes()), module.name + " payload")
    body = blob[:-len(MAGIC)]
    size = struct.unpack(">I", body[-4:])[0]
    require(size and len(body) == plain.stat().st_size + size + 12, "invalid signature length")
    sp.run(["openssl", "cms", "-verify", "-binary", "-inform", "DER", "-nointern",
            "-certfile", cert, "-CAfile", cert, "-purpose", "any", "-content", plain,
            "-out", "/dev/null"], input=body[-12-size:-12], check=True)
    require(b"vermagic=" + release.encode() + b" " in blob, "wrong kernel version")
    require(blob[18:20] == b"\xb7\x00", "wrong architecture")
    return hashlib.sha256(module.read_bytes()).hexdigest()


def package(k, dst):
    cfg = set((k/".config").read_text().splitlines())
    for key in FLAGS:
        require("CONFIG_" + key + "=m" in cfg, key)
    for key in ("MODULE_SIG_FORCE", "MODULE_SIG_SHA512", "MEDIA_CONTROLLER", "VIDEO_V4L2_SUBDEV_API"):
        require("CONFIG_" + key + "=y" in cfg, key)
    for key in ("SCSI_UFSHCD", "PHY_SAMSUNG_UFS", "PCIE_GS101", "AOC_DRIVER", "AOC_ALSA"):
        require(not any(s.startswith("CONFIG_" + key + "=") for s in cfg), key)
    dt = k/"arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb"
    digest = inspect_dt(k, dt)
    release = (k/"include/config/kernel.release").read_text().strip()
    relpath = Path("lib/modules") / release
    root = k/"install"/relpath/"kernel"
    modules = {}
    for f in root.rglob("*.ko*"):
        name = f.name.split(".ko")[0].replace("-", "_")
        require(name not in modules, name)
        modules[name] = f
    selected = {}
    pending = list(ROOTS)
    with tempfile.TemporaryDirectory() as tmp:
        cert = Path(tmp) / "cert"
        cert.write_bytes(sp.check_output(["openssl", "x509", "-inform", "DER", "-in",
                                          k/"certs/signing_key.x509"]))
        while pending:
            name = pending.pop().replace("-", "_")
            if name in selected:
                continue
            require(name in modules, "missing module " + name)
            f = modules[name]
            rel = f.relative_to(root)
            plain = k/(rel.with_suffix("") if f.suffix == ".zst" else rel)
            sha = verify(f, plain, cert, release)
            deps = sp.check_output(["modinfo", "-F", "depends", plain], text=True).strip()
            pending.extend(dep for dep in deps.split(",") if dep)
            selected[name] = dict(file=str(rel), sha256=sha, depends=deps)
    require(not any(re.search("aoc|cpif|cs35l41|goodix|ufs|wlan", n) for n in selected), "isolation")
    dst.mkdir(parents=True, exist_ok=True)
    output = dst/relpath
    output.mkdir(parents=True)
    for item in selected.values():
        target = output/"kernel"/item["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root/item["file"], target)
    for name in ("modules.builtin", "modules.builtin.modinfo"):
        shutil.copyfile(k/name, output/name)
    order = (k/"modules.order").read_text().splitlines()
    paths = {"kernel/" + x["file"].split(".ko")[0] + ".ko" for x in selected.values()}
    lines = ["kernel/" + f.removesuffix(".o") + ".ko" for f in order]
    (output/"modules.order").write_text("".join(line + "\n" for line in lines if line in paths))
    check = sp.run(["depmod", "-b", dst, "-e", "-F", k/"System.map", release],
                   capture_output=True, text=True, check=True)
    require(not check.stderr, check.stderr)
    result = build(dst/"tools")
    shutil.copyfile(HERE/"usb-audio.sh", dst/"tools/usb-audio.sh")
    shutil.copyfile(HERE/"inventory.py", dst/"tools/inventory.py")
    return dict(kernel=release, dtb_sha256=digest, modules=selected, signature="PASS",
                tools=result,
                depmod="PASS", hardware="BLOCKED", autoload=False)


if __name__ == "__main__":
    print(json.dumps(package(*map(Path, sys.argv[1:])), indent=2))
