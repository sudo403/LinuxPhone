#!/usr/bin/env python3
"""Build the public apk repository: publish-repo.py --key KEY.rsa --out DIR PACKAGE.apk ...

Every package is signed again with KEY (its old signature is replaced), so users need only one public key; then
DIR/aarch64/APKINDEX.tar.gz is written and signed the way abuild-sign does it. The public key is copied to
DIR/<keyname>.rsa.pub. Needs openssl and a static apk-tools 2 (`apk index`), path in $APK (default: apk.static).

Never put packages with Google's files here (firmware-google-oriole-*, *-android): the script refuses them.

apk v2 format: a package is concatenated gzip streams - signature tar, control tar, data tar. The signature is an
RSA/SHA1 signature of the control stream, stored as `.SIGN.RSA.<keyname>.rsa.pub` in a tar without end-of-archive
blocks. The index is signed the same way over the whole index stream.
"""
import argparse
import gzip
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zlib

PRIVATE = re.compile(r"^(firmware-google-oriole-.*|.*-android)-[^-]+-r\d+\.apk$")


def gzip_streams(data):
    """split concatenated gzip members, return the raw bytes of each member"""
    out, pos = [], 0
    while pos < len(data):
        d = zlib.decompressobj(wbits=31)
        d.decompress(data[pos:])
        end = len(data) - len(d.unused_data)
        out.append(data[pos:end])
        pos = end
    return out


def sign_stream(stream, key, keyname):
    """gzip'ed tar with one member .SIGN.RSA.<keyname> = RSA/SHA1 signature of stream, without end blocks"""
    with tempfile.NamedTemporaryFile() as f:
        f.write(stream)
        f.flush()
        sig = subprocess.run(["openssl", "dgst", "-sha1", "-sign", key, f.name], capture_output=True, check=True).stdout
    info = tarfile.TarInfo(".SIGN.RSA." + keyname)
    info.size, info.mode, info.uname, info.gname, info.mtime = len(sig), 0o644, "root", "root", 0
    raw = info.tobuf(format=tarfile.USTAR_FORMAT) + sig + b"\0" * ((512 - len(sig) % 512) % 512)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=9, mtime=0) as g:
        g.write(raw)
    return buf.getvalue()


def resign(src, dst, key, keyname):
    streams = gzip_streams(open(src, "rb").read())
    if len(streams) < 3:
        sys.exit("%s: not a signed apk v2 package (%d gzip streams)" % (src, len(streams)))
    with open(dst, "wb") as f:
        f.write(sign_stream(streams[1], key, keyname))
        for s in streams[1:]:
            f.write(s)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--key", required=True, help="private RSA key; its name without .rsa is the key name")
    a.add_argument("--out", required=True)
    a.add_argument("--description", default="Pixel 6 (google-oriole) packages")
    a.add_argument("packages", nargs="+")
    o = a.parse_args()
    keyname = os.path.basename(o.key)[:-len(".rsa")] + ".rsa.pub" if o.key.endswith(".rsa") else None
    if not keyname:
        sys.exit("the key file must end in .rsa")
    apk = os.environ.get("APK", "apk.static")
    bad = [p for p in o.packages if PRIVATE.match(os.path.basename(p))]
    if bad:
        sys.exit("refusing packages with Google's files: " + " ".join(os.path.basename(p) for p in bad))

    arch = os.path.join(o.out, "aarch64")
    os.makedirs(arch, exist_ok=True)
    for f in os.listdir(arch):
        os.remove(os.path.join(arch, f))
    for p in o.packages:
        resign(p, os.path.join(arch, os.path.basename(p)), o.key, keyname)

    pub = os.path.join(o.out, keyname)
    subprocess.run(["openssl", "rsa", "-in", o.key, "-pubout", "-out", pub], capture_output=True, check=True)
    with tempfile.TemporaryDirectory() as keys:
        shutil.copy(pub, keys)
        apks = sorted(os.path.join(arch, f) for f in os.listdir(arch) if f.endswith(".apk"))
        for p in apks:   # every re-signed package must verify with the public key
            r = subprocess.run([apk, "verify", "--keys-dir", keys, p], capture_output=True, text=True)
            if r.returncode:
                sys.exit("verification failed: %s\n%s" % (p, r.stdout + r.stderr))
        unsigned = os.path.join(arch, "APKINDEX.unsigned.tar.gz")
        subprocess.run([apk, "index", "--keys-dir", keys, "-d", o.description, "-o", unsigned] + apks, check=True)
        data = open(unsigned, "rb").read()
        os.remove(unsigned)
        open(os.path.join(arch, "APKINDEX.tar.gz"), "wb").write(sign_stream(data, o.key, keyname) + data)
    print("%d packages, index signed with %s" % (len(o.packages), keyname))


if __name__ == "__main__":
    main()
