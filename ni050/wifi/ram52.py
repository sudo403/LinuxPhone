"""Stage only verified local radio inputs in the disposable Connectivity initramfs."""
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import os
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
from profiles import build, project
from install52 import inputs


def stage(out, ram):
    image = project / "outputs/oriole-interactive-05.1/desktop/nura.sqfs"
    if hashlib.file_digest(image.open("rb"), "sha256").hexdigest() != "7337012f8b8be8b188f8786082e1e328013c8f9240caaf07694caa384ebe2f63":
        raise ValueError("unverified radio input")
    mod, = (out / "install").rglob("bcmdhd4389.ko*")
    data = sp.check_output(["zstd", "-dc", mod]) if mod.suffix == ".zst" else mod.read_bytes()
    if (not data.endswith(b"~Module signature appended~\n") or
            not data.startswith((out.with_suffix(".dhd") / "bcmdhd4389.ko").read_bytes()) or
            b"pci:v000014E4d00004441" not in data or
            b"vermagic=" + (out / "include/config/kernel.release").read_bytes().strip() + b" " not in data):
        raise ValueError("DHD identity, signing or vermagic")
    files = {"modules/bcmdhd4389.ko": data}
    with tempfile.TemporaryDirectory(dir=ram.parent) as d:
        path = Path(d) / "profiles"
        build(image, path)
        for f in (path / "wlan/usr/lib/firmware").iterdir():
            files["firmware/" + f.name] = f.read_bytes()
    files.update({"firmware/" + k:v for k,v in inputs()})
    host = project / "work/live/hostdb"
    for name in ["regulatory.db", "regulatory.db.p7s"]:
        files["firmware/" + name] = sp.check_output([
            host / "lib/ld-musl-x86_64.so.1", "--library-path",
            f"{host}/lib:{host}/usr/lib", host / "usr/bin/unsquashfs",
            "-cat", image, "usr/lib/firmware/" + name])
    for name, contents in files.items():
        target = ram / "lib" / name
        if not target.resolve().is_relative_to(ram.resolve()) or not contents:
            raise ValueError(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as f:
            f.write(contents)
        print("RAM52", name, len(contents), hashlib.sha256(contents).hexdigest())


if __name__ == "__main__":
    os.umask(0o077)
    stage(*map(Path,sys.argv[1:]))
