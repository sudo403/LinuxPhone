#!/usr/bin/env python3
"""Rebuild the recipe of a fork from the current upstream recipe plus our changes.

  refresh-fork.py NAME            regenerate forks/NAME from upstream (Alpine aports or Nura/postmarketOS pmaports)
  refresh-fork.py NAME --check    only report whether upstream is newer and whether our changes still apply

Each fork folder has
- fork.conf: `upstream=alpine:main/mesa` or `upstream=pmaports:extra-repos/systemd/networkmanager`, and
  `ours=file1 file2` (our own files, e.g. patches, that are kept as they are);
- fork.diff: our changes to the upstream APKBUILD, without the maintainer, pkgrel and sha512sums lines.

The result: all upstream files, our files, the upstream APKBUILD with fork.diff applied, our maintainer line,
pkgrel = upstream pkgrel + 100 (so the fork always wins over the same upstream version) and recomputed checksums.
If fork.diff no longer applies, nothing is changed and the exit code is 2.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
MAINTAINER = 'maintainer="Rocho-EL-Locho <222026832+Rocho-EL-Locho@users.noreply.github.com>"'
OFFSET = 100
SOURCES = {
    "alpine": ("https://gitlab.alpinelinux.org/api/v4/projects/alpine%2Faports/repository", "master"),
    "pmaports": ("https://gitlab.nura.eco/api/v4/projects/226/repository", "main"),
}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "oriole-refresh-fork"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def fetch_upstream(spec, dest):
    kind, path = spec.split(":", 1)
    api, ref = SOURCES[kind]
    tree = json.loads(get("%s/tree?path=%s&ref=%s&per_page=100" % (api, urllib.parse.quote(path), ref)))
    for e in tree:
        if e["type"] != "blob":
            continue
        q = urllib.parse.quote("%s/%s" % (path, e["name"]), safe="")
        data = get("%s/files/%s/raw?ref=%s" % (api, q, ref))
        if e.get("mode") == "120000":   # symlink: the API returns the link target as content
            os.symlink(data.decode(), os.path.join(dest, e["name"]))
        else:
            with open(os.path.join(dest, e["name"]), "wb") as f:
                f.write(data)


def conf(folder):
    c = {}
    for line in open(os.path.join(folder, "fork.conf")):
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            c[k.strip()] = v.strip()
    c["ours"] = c.get("ours", "").split()
    return c


def normalize(text):
    """APKBUILD without the lines the tool sets itself: maintainer, pkgrel, sha512sums block"""
    text = re.sub(r"(?ms)^sha512sums=\".*?\"\n?", "", text)
    return "".join(line for line in text.splitlines(True) if not re.match(r"^(maintainer|pkgrel)=", line))


def var(text, name):
    m = re.search(r"^%s=\"?([^\"\n]*)\"?$" % name, text, re.M)
    return m.group(1) if m else None


def sources(apkbuild_dir):
    """file names of source= for aarch64, evaluated by sh like abuild does"""
    script = 'CARCH=aarch64; CTARGET_ARCH=aarch64; srcdir=/s; startdir=/st; . ./APKBUILD; for s in $source; do echo "$s"; done'
    out = subprocess.run(["sh", "-c", script], cwd=apkbuild_dir, capture_output=True, text=True, check=True).stdout
    names = []
    for s in out.split():
        name = s.split("::", 1)[0] if "::" in s else s.rsplit("/", 1)[-1]
        names.append(name)
    return names


def sums(text):
    m = re.search(r"(?ms)^sha512sums=\"\n?(.*?)\"", text)
    out = {}
    for line in (m.group(1) if m else "").splitlines():
        if line.strip():
            h, n = line.split(None, 1)
            out[n.strip()] = h
    return out


def refresh(name, check_only=False):
    folder = os.path.join(HERE, "forks", name)
    c = conf(folder)
    with tempfile.TemporaryDirectory() as tmp:
        up = os.path.join(tmp, "up")
        os.mkdir(up)
        fetch_upstream(c["upstream"], up)
        up_text = open(os.path.join(up, "APKBUILD")).read()
        up_ver, up_rel = var(up_text, "pkgver"), int(var(up_text, "pkgrel"))
        if var(up_text, "_pkgver"):
            up_ver = up_ver.replace("$_pkgver", var(up_text, "_pkgver"))
        cur_text = open(os.path.join(folder, "APKBUILD")).read()
        cur_ver = var(cur_text, "pkgver").replace("$_pkgver", var(cur_text, "_pkgver") or "")
        cur_rel = int(var(cur_text, "pkgrel"))
        new_rel = up_rel + OFFSET
        # a local change (new patch) raised pkgrel above upstream + OFFSET: never go back below it
        if up_ver == cur_ver and new_rel <= cur_rel:
            new_rel = cur_rel + 1
        print("%s: upstream %s-r%d, fork %s-r%d -> %s-r%d" % (name, up_ver, up_rel, cur_ver, cur_rel, up_ver, new_rel))

        work = os.path.join(tmp, "APKBUILD")
        open(work, "w").write(normalize(up_text))
        r = subprocess.run(["patch", "--fuzz=3", "--no-backup-if-mismatch", "-r", "-", work,
                            os.path.join(folder, "fork.diff")], capture_output=True, text=True)
        if r.returncode:
            print("fork.diff does not apply to the current upstream recipe:\n" + r.stdout + r.stderr)
            return 2
        if check_only:
            print("fork.diff applies" + (" (with fuzz)" if "fuzz" in r.stdout else ""))
            return 0

        text = open(work).read()
        # maintainer: ours; the upstream maintainer stays as a contributor
        up_maint = re.search(r'^maintainer="(.*)"$', up_text, re.M)
        lines = text.splitlines(True)
        idx = next(i for i, ln in enumerate(lines) if ln.startswith("pkgname="))
        add = [MAINTAINER + "\n"]
        if up_maint and up_maint.group(1) and "# Contributor: %s" % up_maint.group(1) not in text:
            add.insert(0, "# Contributor: %s\n" % up_maint.group(1))
        lines[idx:idx] = add
        text = "".join(lines)
        text = re.sub(r"^(pkgver=.*\n)", lambda m: m.group(1) + "pkgrel=%d\n" % new_rel, text, count=1, flags=re.M)

        out = os.path.join(tmp, "out")
        os.mkdir(out)
        for f in os.listdir(up):
            if f != "APKBUILD":
                shutil.copy(os.path.join(up, f), out, follow_symlinks=False)
        for f in c["ours"] + ["fork.conf", "fork.diff"]:
            shutil.copy(os.path.join(folder, f), out)
        open(os.path.join(out, "APKBUILD"), "w").write(text)

        up_sums = sums(up_text)
        entries = []
        for n in sources(out):
            p = os.path.join(out, n)
            if os.path.exists(p):
                entries.append((hashlib.sha512(open(p, "rb").read()).hexdigest(), n))
            elif n in up_sums:
                entries.append((up_sums[n], n))
            else:
                print("no checksum for %s (not in upstream sha512sums, not a local file)" % n)
                return 2
        text = text.rstrip("\n") + '\n\nsha512sums="\n' + "".join("%s  %s\n" % e for e in entries) + '"\n'
        open(os.path.join(out, "APKBUILD"), "w").write(text)

        shutil.rmtree(folder)
        shutil.copytree(out, folder, symlinks=True)
    return 0


def main():
    a = sys.argv[1:]
    if not a or a[0].startswith("-"):
        sys.exit(__doc__)
    sys.exit(refresh(a[0], "--check" in a))


if __name__ == "__main__":
    main()
