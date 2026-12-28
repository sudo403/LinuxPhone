"""Build the inactive GS101 handoff-only variant strictly as two mock programs."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
P = HERE.parents[5]
K = P / "work/ni0441/linux"
NDK = Path(os.environ.get("NDK_BIN", "/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin"))
QEMU = P / "work/ni02/mesa/host/usr/bin/qemu-aarch64"
PATCH = HERE / "mock.patch"
DRIVER = "drivers/ufs/host/ufs-exynos.c"


def unique(source, pattern):
    items = re.findall(pattern, source, re.M | re.S)
    if len(items) != 1:
        raise ValueError(pattern)
    return items[0]


def sha(source):
    return hashlib.sha256(source.encode()).hexdigest()


def run(tmp):
    config = tmp / "kernel.config"
    overlay = tmp / "overlay"
    prepare = HERE.parent / "prepare.sh"
    if "mock.patch" in prepare.read_text() or "handoff-only" in prepare.read_text():
        raise ValueError("test must remain fully detached")
    shutil.copyfile(P / "outputs/oriole-interactive-04.4.1/kernel.config", config)
    sp.run(["bash", prepare, K, config, overlay], check=True, stdout=sp.DEVNULL)
    before = (overlay / DRIVER).read_text()
    if sha(before) != "ac7178218ede48b9d14c8e6ae8aeeed4528e42381284c775fa571ba6885c7877":
        raise ValueError("review new driver before testing")
    sp.run(["patch", "--batch", "--fuzz=0", "-p1", "-d", overlay, "-i", PATCH],
           check=True, stdout=sp.DEVNULL)
    after = (overlay / DRIVER).read_text()
    regs = (K / "include/ufs/ufshci.h").read_text()
    chunks = [unique(after, r"^#define UFS_GS101_WR_SHARABLE.*?^#define UFS_SHAREABILITY_OFFSET[^\n]*$"),
              "enum {"]
    for name in ("REG_CONTROLLER_ENABLE", "REG_UTP_TRANSFER_REQ_DOOR_BELL",
                 "REG_UTP_TASK_REQ_DOOR_BELL"):
        chunks.append(unique(regs, rf"^\s*{name}\s*=\s*0x[0-9a-fA-F]+,"))
    chunks.append("};")
    for name in ("ni052_check_handoff", "gs101_ufs_drv_init", "exynos_ufs_probe"):
        code = rf"^static int {name}\([^;{{]*\)\n\{{.*?^\}}"
        if name == "ni052_check_handoff" and unique(before, code) != unique(after, code):
            raise ValueError("do not change the actual handoff checker")
        if name == "gs101_ufs_drv_init":
            chunks.append(unique(after, r'^#ifdef __KERNEL__\n#error "NI052 [^\n]+\n#endif'))
        chunks.append(unique(after, code))
    unit = "\n".join(chunks) + "\n"
    inc = tmp / "candidate.inc"
    inc.write_text(unit)
    denied = sp.run(["clang", "-E", "-x", "c", "-D__KERNEL__", inc],
                    stdout=sp.DEVNULL, stderr=sp.PIPE)
    if not denied.returncode or b"NI052 synthetic handoff-only" not in denied.stderr:
        raise ValueError("missing build rejection")
    flags = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-O1", "-I", tmp, HERE / "test.c"]
    sp.run(["clang", *flags, "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            "-o", tmp / "host"], check=True)
    sp.run([NDK / "aarch64-linux-android35-clang", *flags, "-static", "-o", tmp / "arm64"], check=True)
    host = sp.check_output([tmp / "host"], env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0"))
    arm = sp.check_output([QEMU, tmp / "arm64"],
                          env=dict(os.environ, LD_LIBRARY_PATH=str(QEMU.parent.parent / "lib")))
    if host != arm:
        raise ValueError("host/ARM64 results differ")
    return dict(scope="Synthetic register reads only. No kernel build, MMIO, DMA or phone.",
                targets=["host ASan+UBSan", "ARM64 QEMU user"], per_target=json.loads(host),
                kernel_preprocess_rejected=True, source_sha256=sha(before),
                lab_variant_sha256=sha(after), extracted_sha256=sha(unit),
                patch_sha256=sha(PATCH.read_text()), mock_sha256=sha((HERE / "test.c").read_text()))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(run(Path(temp)), indent=2))
