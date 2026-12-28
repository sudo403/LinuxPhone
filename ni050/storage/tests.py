"""Generate bounded disposable regular files. Compare native and ARM runs."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

from layout import android, parse, render


def fixture(bs, case, names):
    count = 1024
    arr = bytearray(16384)
    for i, name in enumerate(names):
        lo, hi = 64 + 20*i, 79 + 20*i
        if i == 1:
            lo, hi = {"overlap": (79, 90), "inverted": (120, 100),
                      "outside": (84, 1024), "max_lba": (84, (1 << 64)-1),
                      "reserved": (2, 3)}.get(case, (lo, hi))
        uid = 1 if case == "duplicate" else i + 1
        struct.pack_into("<16s16sQQQ72s", arr, i*128, bytes([1]), bytes([uid]), lo, hi, 0,
                         name.encode("utf-16le"))
    disk = bytearray(count * bs)
    for backup in (False, True):
        h = count-1 if backup else 1
        offset = count - 1 - len(arr)//bs if backup else 2
        disk[bs*offset:bs*offset+len(arr)] = arr
        if case == "primary_array" and not backup or case == "backup_array" and backup:
            disk[bs*offset] ^= 1
        guid = b"U" if case == "mismatch" and backup else b"V"
        hdr = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 65536, 92, 0, 0,
                                    h, 1 if backup else count-1, 34, 1024-35, guid,
                                    (1 << 64)-1 if case == "wrap" else offset,
                                    0xffffffff if case == "count" else 128,
                                    0 if case == "size" else 128, zlib.crc32(arr)))
        if case == "usable":
            struct.pack_into("<Q", hdr, 40, 1)
        struct.pack_into("<I", hdr, 16, zlib.crc32(hdr))
        if case == "primary_header" and not backup or case == "backup_header" and backup:
            hdr[16] ^= 1
        if case == "signature":
            hdr[0] ^= 1
        disk[bs*h:bs*h+len(hdr)] = hdr
    if case == "truncated":
        disk.pop()
    return disk


def main():
    out, native, arm, qemu = map(Path, sys.argv[1:])
    cases = []
    for n, bs in enumerate((512, 1024, 2048, 4096)):
        cases.append((bs, "valid", None, list(android.values())[n]))
    cases.append((4096, "four", None, []))
    cases.append((4096, "gaps", None, ["boot_a", "redacted_fixture", "userdata"]))
    for case, error in {
        "primary_header": "primary_header_crc", "backup_header": "backup_header_crc",
        "primary_array": "primary_array_crc", "backup_array": "backup_array_crc",
        "mismatch": "headers_disagree", "signature": "header", "wrap": "noncanonical",
        "count": "noncanonical", "size": "noncanonical", "usable": "usable",
        "overlap": "overlap", "inverted": "range", "outside": "range", "max_lba": "range",
        "reserved": "range", "duplicate": "duplicate_id", "timeout": "header_io",
        "short": "header_io", "array_io": "array_io", "truncated": "format",
        "overflow": "STOP", "extra_lu": "STOP", "disabled": "STOP", "descriptor": "STOP",
        "wrong_last": "STOP", "wrong_bs": "STOP", "wrong_boot": "STOP", "invalid_boot": "STOP",
        "no_map": "STOP", "short_map": "STOP", "map_error": "STOP", "last_disabled": "STOP",
        "scan": "STOP", "calibration": "STOP", "init": "STOP", "link": "STOP"
    }.items():
        cases.append((4096, case, error, ["boot_a", "userdata"]))

    for mode in ("current", "descriptor", "deferred", "late", "twice", "key", "asc", "ascq", "host", "negative", "zero", "partial", "over", "stop"):
        error = None if mode in ("current", "descriptor") else "header_io"
        cases.append((4096,"ua_"+mode,error,list(android["sda"])))

    env = dict(os.environ, LD_LIBRARY_PATH=str(qemu.parent.parent / "lib"))
    proof = []
    with tempfile.TemporaryDirectory(dir=out) as temp:
        image = Path(temp) / "mock.img"
        for bs, case, error, names in cases:
            disk = (b"".join(fixture(bs, case, v) for v in android.values()) if case == "four"
                    else fixture(bs, case, names))
            budget = (4 if case == "four" else 1) * (2 + 2*16384//bs)
            if case in ("ua_current", "ua_descriptor"):
                budget += 1
            image.write_bytes(disk)
            sha = hashlib.sha256(disk).hexdigest()
            baseline = None
            for cmd in ([native], [qemu, arm]):
                r = subprocess.run([*cmd, image, str(bs), case], text=True, capture_output=True,
                                   env=env if len(cmd) > 1 else None, timeout=25)
                assert (r.returncode == (2 if error == "format" else int(bool(error))) and
                        (error is None or error == "format" or error in r.stdout)), (case, r)
                assert hashlib.sha256(image.read_bytes()).hexdigest() == sha
                assert baseline is None or baseline == (r.stdout, r.stderr), case
                assert not r.stderr or r.stderr.startswith("reads="), r.stderr
                baseline = (r.stdout, r.stderr)
            reads = int(r.stderr.strip().split("=")[-1] or 0)
            assert reads <= budget
            if case.startswith("ua_") and error:
                assert reads == (2 if case in ("ua_late", "ua_twice") else 1)
            if error:
                if error == "STOP":
                    assert reads == 0
                if case == "timeout":
                    assert reads == 2
                malformed(r.stdout)
            else:
                assert reads == budget
                data = parse(r.stdout.splitlines(), True)
                assert data["approved_bytes"] == 0 and data["bytes"] == len(disk)
                assert "redacted_fixture" not in r.stdout
                if case == "four":
                    assert [d["android_exact"] for d in data["disks"]] == [[k] for k in android]
                    (out / "four.html").write_text(render(data))
                    (out / "four.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))
                    malformed(r.stdout.replace("GEOMETRY 3 4096", "GEOMETRY 3 1024"))
                    malformed(r.stdout.replace("GEOMETRY 2", "GEOMETRY 3"))
                elif case.startswith("ua_"):
                    assert data["disks"][0]["android_exact"] == ["sda"]
                elif case == "valid":
                    assert data["disks"][0]["android_exact"] == [list(android)[(512,1024,2048,4096).index(bs)]]
                else:
                    assert "unknown" in r.stdout and not data["disks"][0]["android_exact"]
                for bad in (r.stdout + r.stdout, r.stdout.replace("COMPLETE", "STOP"),
                            r.stdout.replace("PART 0 1", "PART 0 2"), r.stdout.replace(" 64 79 ", " 64 88 "),
                            "\n".join(x for x in r.stdout.splitlines() if "PART 0 1 " not in x)):
                    malformed(bad)
                if bs == 512:
                    (out / "model.html").write_text(render(data))
                    (out / "model.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))
            proof.append(dict(test=case, block=bs, reads=reads, expected=error or "complete",
                              before=sha, after=hashlib.sha256(image.read_bytes()).hexdigest()))
        for invalid in ("513", "0", "18446744073709551616"):
            assert subprocess.run([native, image, invalid, "normal"]).returncode == 2
        symlink = Path(temp) / "link"
        symlink.symlink_to(image)
        assert subprocess.run([native, symlink, "4096", "normal"]).returncode == 2
    (out / "storage-tests.json").write_text(json.dumps(proof, indent=2))
    print(f"{len(cases)} virtual disk cases × native ASan/UBSan and ARM64 QEMU, identical outputs and SHA-256")


def malformed(text):
    try:
        parse(text.splitlines(), True)
    except ValueError:
        return
    raise AssertionError("malformed stream accepted")


if __name__ == "__main__":
    main()
