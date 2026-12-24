"""Copy only the ARM64 dependency closure, including GBM's dynamically loaded DRI backend."""
import hashlib
import re
from pathlib import Path
import subprocess


def readelf(flag, p):
    return subprocess.check_output(["readelf", "-W", flag, p], text=True)


def assemble():
    root = Path("runtime")
    assert not root.exists()
    allowed = {"libEGL.so.1", "libGLESv2.so.2", "libgbm.so.1", "libdrm.so.2",
               "libgallium-26.3.2.so", "libgcc_s.so.1", "libstdc++.so.6",
               "libz.so.1", "gbm/dri_gbm.so", "ld-musl-aarch64.so.1"}
    pending = ["libEGL.so.1", "libGLESv2.so.2", "libgbm.so.1", "libdrm.so.2",
               "gbm/dri_gbm.so", "ld-musl-aarch64.so.1"]
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        if name not in allowed:
            raise ValueError(f"Unexpected ELF dependency {name}")
        seen.add(name)
        rel = Path("lib" if name.startswith("ld-") else "usr/lib") / name
        src = next(d / rel for d in map(Path, ("install", "sysroot")) if (d / rel).exists())
        if not src.resolve().is_relative_to(Path.cwd()):
            raise ValueError(src)
        header = readelf("-h", src)
        assert "AArch64" in header and "ELF64" in header and "DYN" in header
        info = readelf("-d", src)
        assert not re.search(r"\b(RPATH|RUNPATH|TEXTREL)\b", info)
        assert "RWE" not in readelf("-l", src)
        deps = re.findall(r"\(NEEDED\).*?\[(.*?)\]", info)
        pending.extend(dep for dep in deps if dep != "libc.musl-aarch64.so.1")
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = src.read_bytes()
        dest.write_bytes(data)
        dest.chmod(0o755 if name.startswith("ld-") else 0o644)
        print(rel, len(data), *deps)
    assert "libgallium-26.3.2.so" in seen
    entries = []
    for p in sorted(root.rglob("*")):
        if p.is_dir():
            p.chmod(0o755)
        else:
            entries.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root)}\n")
    Path("mesa-runtime.sha256").write_text("".join(entries))


if __name__ == "__main__":
    assemble()
