"""Bind local release evidence to the actual RAM image and tested source tree."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys


def require(ok, message):
    if not ok:
        raise SystemExit("STOP: " + message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def vm_evidence(ram, persistent, sha, boot, checks):
    """Collect bounded facts only. Screenshots are explicitly reviewed before staging."""
    serial = (ram / "serial").read_text(errors="replace")
    require(f'#define ROOT_HASH "{sha}"' in (ram / "root03.h").read_text(), "RAM VM pin")
    for marker in ("NURA VM ARM64 digest + mounts OK", "systemd[1]:", "NURA_PHOSH_UP",
                   "NURA_VM_PACKAGE_STATUS_OK"):
        require(marker in serial, marker)
    require("Kernel panic" not in serial and "Out of memory:" not in serial, "guest failure")
    outcome = json.loads((persistent / "full-result.json").read_text())
    require(outcome.get("physical_gs101") is False and outcome.get("passed") is True
            and outcome.get("compatible_lower_image_update") is True
            and outcome.get("source_disk_immutable") is True and outcome["root_sha256"] == sha
            and outcome.get("signed_root_update") is False
            and outcome["reused_passed_root_sha256"] != sha
            and len(outcome["boots"]) == 1 and outcome["boots"][0]["stage"] == 2
            and all(outcome["boots"][0][k] is True for k in
                    ("passed", "functional_marker", "qmp_screenshot", "orderly_poweroff")),
            "persistent VM proof")
    log = (persistent / "boot2.private.log").read_text(errors="replace")
    require(all(k in log for k in ("FULLPERSIST_BOOT2_READY file=PASS persisted-GSettings=PASS "
                                   "persisted-apk=PASS current-root-systemd=PASS",
                                   "FULLPERSIST_ORDERLY_POWEROFF", "Power down"))
            and "Kernel panic" not in log and "Out of memory:" not in log, "persistent VM markers")
    shots = checks / "public-screenshots"
    reviewed = {}
    for original, name in [(persistent / "boot2-network.png", "network.png"),
                           (persistent / "boot2.png", "desktop-after.png"),
                           (ram / "browser-lab.png", "browser-lab.png"),
                           (ram / "canvas-touch.png", "canvas.png"),
                           (ram / "webgl.png", "webgl.png"),
                           (ram / "osk.png", "osk.png")]:
        require(digest(original) == digest(shots / name), "reviewed screenshot " + name)
        reviewed[name] = digest(original)
    return dict(root_sha256=sha, boot_sha256=boot, physical_gs101=False,
                ram_systemd=True, package_status=True, network_tab_offline=True,
                persistent_lower_switch=True, signed_root_update=False, physical_usb=False,
                overlay_free_bytes=int(re.search(r"Overlay free bytes: (\d+)", serial)[1]),
                guest_nftables_failed="Failed to start nftables static rule set" in serial,
                guest_fuse_missing="device /dev/fuse not found" in serial,
                reviewed_screenshots=reviewed,
                persistent_guest=dict(seconds=outcome["boots"][0]["seconds"],
                    orderly_poweroff=True, source_disk_immutable=True, file=True,
                    gsettings=True, tree=True, previous_root=outcome["reused_passed_root_sha256"]))


def main(candidate, checks, ram, persistent):
    here = Path(__file__).resolve().parent
    repo = here.parents[2]
    work = repo.parent
    base = work.parents[1] / "outputs/oriole-interactive-03.5.2"
    root = candidate / "nura.sqfs"
    size, sha = (here / "root03.digest").read_text().split()
    require(root.is_file() and not root.is_symlink() and root.stat().st_size == int(size)
            and digest(root) == sha, "root pin")
    for name in ("images.json", "root03.digest"):
        require((candidate / name).read_bytes() == (here / name).read_bytes(), name)
    for name, (expected, count) in json.loads((here / "images.json").read_text()).items():
        require((candidate / name).stat().st_size == count and digest(candidate / name) == expected, name)
    cfg = (candidate / "kernel.config").read_text()
    require(not re.search(r'^CONFIG_.*UFS.*=[my]$', cfg, re.M)
            and "# CONFIG_SCSI_UFSHCD is not set" in cfg, "UFS")
    pins = {}
    for name in ("Image", "Image.lz4", "vendor_boot.img", "vendor.cpio.lz4",
                 "gs101-oriole.dtb", "ram-overlays.img", "kernel.config", "bootconfig",
                 "mesa-runtime.sha256"):
        pins[name] = digest(base / name)
        require(pins[name] == digest(candidate / name), name)
    # Compare unpacked bytes, including the actual overlay installed in the SquashFS.
    host = work.parent / "live/hostdb"
    def embedded(name):
        data = sp.check_output([host / "lib/ld-musl-x86_64.so.1", "--library-path",
                                f"{host}/usr/lib:{host}/lib", host / "usr/bin/unsquashfs",
                                "-processors", "2", "-cat", root, name])
        return hashlib.sha256(data).hexdigest()

    critical = {}
    source = (work.parent / "ni0351/root").resolve()
    for name in ("usr/lib/firefox/defaults/pref/nura.js", "usr/lib/firefox/distribution/policies.json",
                 "usr/lib/libEGL.so.1", "usr/lib/libGLESv2.so.2", "usr/local/bin/nura-session",
                 "usr/local/bin/nura-shell", "usr/bin/phoc", "usr/libexec/phosh",
                 "etc/ssl/certs/ca-certificates.crt"):
        target = (source / name).resolve()
        require(target.is_relative_to(source), name)
        critical[name] = digest(target)
        require(embedded(str(target.relative_to(source))) == critical[name], name)
    overlay = {
        "usr/local/bin/nura-monitor": "mobile/bin/nura-monitor",
        "usr/local/lib/nura/network36.py": "mobile/network36/network36.py",
        "usr/local/sbin/nura-usb": "host03/overlay/usr/local/sbin/nura-usb",
        "usr/local/sbin/nura-packages": "ni036/nura-packages",
        "usr/share/nura/index.html": "mobile/home.html",
        "usr/share/nura/browser-tests.html": "mobile/browser-tests.html",
    }
    for name, source in overlay.items():
        require(embedded(name) == digest(here / source), name)
    evidence = vm_evidence(ram, persistent, sha, digest(candidate / "boot.img"), checks)
    write(checks / "root-critical-unchanged.json", dict(reference="NI-03.5.1", all_equal=True,
          root_sha256=sha, sha256=critical))
    write(checks / "validation036.json", evidence)
    write(checks / "immutable.json", dict(reference="NI-03.5.2", all_equal=True,
          sha256=pins, new_root_bytes=int(size), new_root_sha256=sha, ufs_enabled=False,
          rootfs_changed=sha != digest(base / "nura.sqfs"), verified_overlay=overlay))
    paths = sp.check_output(["git", "ls-files", "-z", "--", "oriole-safe-a2/lab/interactive",
                             "research/permanent-installation/scripts"], cwd=repo)
    sources = {}
    for name in paths.decode().strip("\0").split("\0"):
        path = repo / name
        sources[name] = (hashlib.sha256(os.readlink(path).encode()).hexdigest()
                         if path.is_symlink() else digest(path))
    write(checks / "tested-source.json", sources)
    print("PASS: image pins, UFS off, kernel/DT/vendor, critical files, overlay and VM evidence")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
