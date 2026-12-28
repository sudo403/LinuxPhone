"""Produce disjoint private overlay trees from an offline NI-05.1 SquashFS.

These are inputs for a future recovery-controlled initramfs, never installed
on the host. No key, device address or new calibration is generated.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
project = here.parents[4]
inputs = {
    "bt": "fe023ff8b2e775abd03228ae8ceeeee969c87f01e71b73826722a76b2adc3acb",
    "wlan": "629ce495ae9e480b70bad7ea5ae44979f96d49a94e2d911f1db6114384e2487b",
}
row = {"fw_bcmdhd.bin", "bcmdhd.cal_ROW", "bcmdhd_clm.blob_ROW"}


def check_hcd(data):
    offset = writes = 0
    while offset + 3 <= len(data):
        op, n = struct.unpack_from("<HB", data, offset)
        offset += 3 + n
        if op == 0xfc4e and n == 4 and offset == len(data) and writes == 3038:
            return writes
        if op != 0xfc4c or n < 4 or offset >= len(data):
            raise ValueError("invalid HCD command or length")
        writes += 1
    raise ValueError("missing launch")


def build(squash, dest):
    if not squash.is_file() or squash.is_symlink() or dest.exists() or dest.is_symlink():
        raise ValueError("expected local image and new directory")
    host = project / "work/live/hostdb"
    cmd = [host / "lib/ld-musl-x86_64.so.1", "--library-path",
           f"{host}/lib:{host}/usr/lib", host / "usr/bin/unsquashfs", "-cat", squash]
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        staging = Path(folder) / "profiles"
        for kind, digest in inputs.items():
            manifest = project / f"oriole-android-parts/manifest/packages/firmware-google-oriole-{kind}.json"
            info = manifest.read_bytes()
            if hashlib.sha256(info).hexdigest() != digest:
                raise ValueError("manifest digest")
            root = staging / kind
            for entry in json.loads(info)["entries"]:
                target = root / entry["path"]
                data = subprocess.check_output(cmd + [entry["path"]])
                if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                    raise ValueError(target.name)
                print("PASS", kind, target.name, len(data), entry["sha256"])
                if kind == "bt":
                    print("PASS HCD", check_hcd(data), "writes and one launch")
                elif target.name not in row:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            service = "bluetooth.service" if kind == "bt" else "wpa_supplicant.service"
            unit = root / "etc/systemd/system" / service
            unit.parent.mkdir(parents=True)
            unit.symlink_to("/usr/lib/systemd/system/" + service)
        network = staging / "wlan/etc/NetworkManager/conf.d"
        network.mkdir(parents=True)
        (network / "99-nura-wlan.conf").write_bytes((here.parent / "wlan-lab/client.conf").read_bytes())
        if {x.name for x in (staging / "wlan/usr/lib/firmware").iterdir()} != row:
            raise ValueError("wrong WLAN pair")
        staging.rename(dest)


if __name__ == "__main__":
    os.umask(0o077)
    build(*map(Path, sys.argv[1:]))
