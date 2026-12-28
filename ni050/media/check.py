"""Compile and exercise the exact ARM64 tools, without access to a phone."""
import json
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile

HERE = Path(__file__).resolve().parent
P = HERE.parents[4]
QEMU = P/"work/ni02/mesa/host/usr/bin/qemu-aarch64"
CC = Path("/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang")


def frame(call):
    # Wide enough for 11 padding bytes, and nonzero low bits in every sample.
    w = 68
    h = 64
    for pattern in ("RGGB", "BGGR", "GRBG", "GBRG"):
        samples = [{"R": 1001, "G": 702, "B": 99}[c] for c in pattern]
        raw = b""
        for i in (0, 2):
            group = samples[i:i+2] * 2
            fifth = sum((v & 3) << (2*j) for j, v in enumerate(group))
            raw += bytes([v >> 2 for v in group] + [fifth]) * 17 + bytes(11)
        raw *= 32
        args = ["--raw10", str(w), str(h), pattern]
        expected = b"P6\n34 32\n1023\n" + struct.pack(">HHH", 1001, 702, 99) * 34 * 32
        assert call(args, raw, 0) == expected
    for fragment in (raw[:-1], raw + b"X"):
        assert call(args, fragment, 1) == b""
    call(["--raw10", "67", "64", "RGGB"], raw, 2)
    call(["--raw10", "68", "64", "XXXX"], raw, 2)
    red=struct.pack("<HH",1023,128)*1640
    blue=struct.pack("<HH",256,55)*1640
    buf=b"\xff"*6560+(red+blue)*1231+b"\xff"*6560
    args=["--imx355-gb10"]
    assert call(args,buf,0)==b"P6\n1640 1231\n959\n"+struct.pack(">HHH",959,128,0)*1640*1231
    for bad in (buf[:-1],buf+b"\0",buf[:6561]+b"\xff"+buf[6562:]):
        assert call(args,bad,1)==b""
    call(["--capture-one", "/dev/videoinvalid"], b"", 1)


def gga(call):
    def nmea(s):
        crc = 0
        for b in s:
            crc ^= b
        return b"$" + s + b"*%02X\r\n" % crc
    sample = b"GNGGA,000000.00,0000.123,N,00000.321,E,1,08,0.8,0,M,0,M,,"
    valid = nmea(sample)
    invalid = [b"no receiver\n", valid.replace(b"123", b"345"), b"z"*300 + valid,
               nmea(sample.replace(b",1,", b",0,")), nmea(sample.replace(b",1,", b",6,")),
               nmea(sample.replace(b"0000.123", b"0060.123")), nmea(sample.replace(b"N,", b"X,")),
               nmea(sample.replace(b",08,", b",00,")), nmea(sample.replace(b"0.8", b"nan")),
               nmea(sample.replace(b"000000.00", b"256060.00"))]
    for data in invalid:
        assert call([], data, 1) == b""
    data = call([], valid + b"".join(invalid) + valid, 0)
    stats = json.loads(data)
    assert stats["fixes"] == 2 and stats["satellites_used"] == 8 and stats["hdop"] == 0.8
    assert set(stats) == {"fixes", "seconds_to_first", "satellites_used", "hdop", "mean_interval_s"}


def build(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, tests in (("frame", frame), ("gga", gga)):
            flags = ["-Wall", "-Wextra", "-Werror", "-O2", HERE/(name+".c"), "-lm"]
            native = Path(tmp)/name
            arm = out/("nura-" + name)
            sp.run(["clang", *flags, "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    "-o", native], check=True)
            sp.run([CC, *flags, "-static", "-o", arm], check=True)
            def call(args, data, code):
                for cmd in ([native], [QEMU, arm]):
                    env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0")
                    if len(cmd) == 2:
                        env["LD_LIBRARY_PATH"] = str(QEMU.parent.parent/"lib")
                    run = sp.run([*cmd, *args], input=data, capture_output=True, env=env, timeout=25)
                    assert run.returncode == code, (cmd, run.returncode, run.stderr)
                    if name == "gga" and code == 0:
                        assert json.loads(run.stdout)["fixes"] == 2
                    elif len(cmd) == 1:
                        baseline = run.stdout
                    else:
                        assert run.stdout == baseline
                return run.stdout
            tests(call)
    return "PASS host ASan/UBSan and ARM64 qemu-user, packed RAW10, 3280x2464 GB10 metadata/black level and NMEA"


if __name__ == "__main__":
    print(build(sys.argv[1]))
