#!/usr/bin/env python3
"""Update watcher: compare the recipes of this repository with their upstream versions.

  update-watch.py              print what is newer upstream
  update-watch.py --issues     also open one GitHub issue per finding (skips findings that already have an open issue)
  update-watch.py --issues --pull-requests
                               for a fork with a newer upstream version, also regenerate its recipe with
                               tools/refresh-fork.py on a branch `update/NAME-VERSION` and open a pull request in
                               pmaports-oriole (building and testing stay with a person: this machine may not build).
                               If that fails, every later run tries again and comments on the issue once it worked

Checks
- linux-postmarketos-gs101: a newer release in the same stable series on kernel.org, and a newer stable series;
- libcamera: a newer libcamera release tag than the one libcamera-gs101 is based on;
- forks (mesa, gst-plugins-base, networkmanager, qt6-qtsvg, powerdevil, kdeconnect, ffmpeg,
  plasma-camera): a newer version in the Alpine/postmarketOS repositories than the one
  the fork is based on (Alpine replaces the fork on the next `apk upgrade`, or the fork misses fixes);
- plasma-mobile-back-gesture: a new KWin version, because the KWin plugin has to be rebuilt for each KWin version;
- PipeWire: a newer version than the one the camera plugin in forks/libcamera is built from.

State (versions already reported, forks still waiting for their pull request, the KWin version last seen) is kept in $XDG_STATE_HOME/oriole-update-watch/state.json,
so a finding is reported once. Needs python3 with network access and, for --issues, a GitHub token with permission to
write issues: $GITHUB_TOKEN, else the file $UPDATE_WATCH_TOKEN_FILE (default ~/.config/oriole-update-watch/github-token),
else a logged-in `gh`.
"""
import base64
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
ISSUE_REPO = os.environ.get("UPDATE_WATCH_REPO", "Rocho-EL-Locho/pixel6-nura-postmarketos-unofficial")
RECIPE_REPO = os.environ.get("UPDATE_WATCH_RECIPE_REPO", "Rocho-EL-Locho/pmaports-oriole")
BOT = ("Rocho-EL-Locho", "222026832+Rocho-EL-Locho@users.noreply.github.com")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "oriole-update-watch",
                     "state.json")
TOKEN_FILE = os.environ.get("UPDATE_WATCH_TOKEN_FILE",
                            os.path.expanduser("~/.config/oriole-update-watch/github-token"))
ARCH = "aarch64"
# the repositories the phone uses (/etc/apk/repositories); apk takes the highest version over all of them
INDEXES = [
    "https://dl-cdn.alpinelinux.org/alpine/edge/main",
    "https://dl-cdn.alpinelinux.org/alpine/edge/community",
    "https://dl-cdn.alpinelinux.org/alpine/edge/testing",
    "http://mirror.postmarketos.org/postmarketos/main",
    "http://mirror.postmarketos.org/postmarketos/extra-repos/systemd/main",
]
FORKS = {"mesa": "forks/mesa", "gst-plugins-base": "forks/gst-plugins-base", "networkmanager": "forks/networkmanager",
         "qt6-qtsvg": "forks/qt6-qtsvg", "powerdevil": "forks/powerdevil",
         "kdeconnect": "forks/kdeconnect", "ffmpeg": "forks/ffmpeg",
         "plasma-camera": "forks/plasma-camera"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "oriole-update-watch"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


# ---------- versions (apk-like comparison, enough for the versions we see) ----------

def strip_prefix(v):
    """postmarketOS forks put 9999 in front of the version so Alpine never wins: 99991.58.0 -> 1.58.0"""
    return v[4:] if v.startswith("9999") and len(v) > 4 else v


def split_rel(v):
    m = re.match(r"^(.*?)(?:-r(\d+))?$", v)
    return m.group(1), int(m.group(2) or 0)


def key(v):
    """Sort key for a version without -rN: numbers compare as numbers, _rc/_alpha/_beta/_pre before the release."""
    main, _, suffix = v.partition("_")
    parts = [int(x) if x.isdigit() else x for x in re.findall(r"\d+|[a-z]+", main)]
    order = {"alpha": 0, "beta": 1, "pre": 2, "rc": 3}
    if suffix:
        m = re.match(r"([a-z]+)(\d*)", suffix)
        s = (order.get(m.group(1), 5), int(m.group(2) or 0)) if m else (5, 0)
    else:
        s = (4, 0)
    return parts, s


def newer(a, b):
    """a newer than b (both without -rN)"""
    return key(a) > key(b)


# ---------- sources ----------

def apkindex_versions(names):
    """highest version of each package name over all INDEXES, as (version, rel, repo)"""
    best = {}
    for base in INDEXES:
        try:
            data = get("%s/%s/APKINDEX.tar.gz" % (base, ARCH))
        except Exception as e:  # noqa: BLE001 – one repository being down must not stop the others
            print("warning: %s: %s" % (base, e), file=sys.stderr)
            continue
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            text = t.extractfile("APKINDEX").read().decode()
        for block in text.split("\n\n"):
            f = dict(line.split(":", 1) for line in block.splitlines() if len(line) > 2 and line[1] == ":")
            if f.get("P") in names:
                ver, rel = split_rel(f["V"])   # compare like apk: the 9999 prefix of postmarketOS forks counts
                cur = best.get(f["P"])
                if cur is None or key(ver) > key(cur[0]) or (ver == cur[0] and rel > cur[1]):
                    best[f["P"]] = (ver, rel, base.split("//", 1)[1])
    return best


def kernel_releases():
    d = json.loads(get("https://www.kernel.org/releases.json"))
    return [r["version"] for r in d["releases"] if r["moniker"] == "stable"]


def libcamera_tags():
    d = json.loads(get("https://gitlab.freedesktop.org/api/v4/projects/camera%2Flibcamera/repository/tags?per_page=20"))
    return [t["name"][1:] for t in d if re.match(r"^v\d+\.\d+\.\d+$", t["name"])]


def recipe(path, var):
    text = open(os.path.join(HERE, path, "APKBUILD")).read()
    m = re.search(r"^%s=\"?([^\"\n]+)\"?$" % re.escape(var), text, re.M)
    return m.group(1) if m else None


def fork_base(path):
    """upstream version a fork is based on: _pkgver if set, else pkgver; 9999 prefix removed"""
    v = recipe(path, "_pkgver") or recipe(path, "pkgver")
    return strip_prefix(v)


def fork_version(path):
    """full pkgver of a fork as apk sees it (9999 prefix kept, $_pkgver expanded)"""
    return recipe(path, "pkgver").replace("$_pkgver", recipe(path, "_pkgver") or "")


# ---------- checks ----------

def findings(state):
    out = []   # (key, title, body)

    kver = recipe("device/linux-postmarketos-gs101", "pkgver")
    series = ".".join(kver.split(".")[:2])
    stable = kernel_releases()
    same = [v for v in stable if v.startswith(series + ".") or v == series]
    if same and newer(max(same, key=key), kver):
        v = max(same, key=key)
        out.append(("kernel:" + v, "Kernel: Linux %s is out (we run %s)" % (v, kver),
                    "A new stable release of our series is out. Rebase "
                    "[linux-gs101](https://github.com/Rocho-EL-Locho/linux-gs101) onto %s, tag it, bump the recipe in "
                    "pmaports-oriole and check it on the phone (see #19)." % v))
    newer_series = sorted({".".join(v.split(".")[:2]) for v in stable if newer(".".join(v.split(".")[:2]), series)},
                          key=key)
    if newer_series:
        s = newer_series[-1]
        out.append(("kernel-series:" + s, "Kernel: stable series %s is out (we run %s)" % (s, kver),
                    "A newer stable series than ours is out. Moving to it is a larger rebase; decide when to do it "
                    "(see #19)."))

    lc = fork_base("forks/libcamera")
    tags = libcamera_tags()
    if tags and newer(max(tags, key=key), lc):
        v = max(tags, key=key)
        out.append(("libcamera:" + v, "libcamera: release %s is out (we use %s)" % (v, lc),
                    "Rebase [libcamera-gs101](https://github.com/Rocho-EL-Locho/libcamera-gs101) onto v%s, tag it, "
                    "bump `forks/libcamera` in pmaports-oriole and check the three cameras on the phone." % v))

    idx = apkindex_versions(set(FORKS) | {"kwin", "pipewire"})
    for name, path in FORKS.items():
        if name not in idx:
            continue
        ver, rel, repo = idx[name]
        if newer(ver, fork_version(path)):
            out.append(("fork:%s:%s" % (name, ver),
                        "Fork %s: upstream has %s-r%d, our fork is based on %s" % (name, strip_prefix(ver), rel,
                                                                                fork_base(path)),
                        "`%s` (%s) is newer than the version our fork in pmaports-oriole `%s` is based on. Unless the "
                        "fork is pinned to our repository, the next `apk upgrade` replaces it and our patch is lost. "
                        "Rebuild the fork from the current upstream recipe plus our patch (see #21)." % (name, repo, path)))

    pw = recipe("forks/libcamera", "_pw_ver")
    if pw and "pipewire" in idx and newer(strip_prefix(idx["pipewire"][0]), pw):
        v = strip_prefix(idx["pipewire"][0])
        out.append(("pipewire:" + v, "PipeWire %s: rebuild the libcamera camera plugin (built for %s)" % (v, pw),
                    "The subpackage `pipewire-spa-libcamera` of `forks/libcamera` is built from PipeWire %s. Set "
                    "`_pw_ver=%s` and its checksum, bump pkgrel and check that Snapshot still finds the cameras."
                    % (pw, v)))

    if "kwin" in idx:
        ver, rel, repo = idx["kwin"]
        seen = state.get("kwin")
        now = "%s-r%d" % (strip_prefix(ver), rel)
        if seen is None:
            state["kwin"] = now
        elif seen != now:
            out.append(("kwin:" + now, "Back gesture: rebuild for KWin %s" % now,
                        "KWin changed from %s to %s (%s). `plasma-mobile-back-gesture` contains a KWin plugin that is "
                        "built for one KWin version; until it is rebuilt (pkgrel + 1), taps at the screen edge may get "
                        "lost." % (seen, now, repo)))      # report() notes the new version once the issue is there
    return out


def token():
    t = os.environ.get("GITHUB_TOKEN")
    if not t and os.path.exists(TOKEN_FILE):
        t = open(TOKEN_FILE).read().strip()
    return t


def github(method, path, data=None):
    req = urllib.request.Request("https://api.github.com" + path, method=method,
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Authorization": "Bearer " + token(), "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "oriole-update-watch"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def open_issue(title, body):
    """-> (number, address); an open issue with this title is used again"""
    body += "\n\n_Opened by the update watcher (`tools/update-watch.py` in pmaports-oriole)._"
    labels = ["area: updates", "status: next"]
    if token():
        have = github("GET", "/repos/%s/issues?state=open&labels=area:%%20updates&per_page=100" % ISSUE_REPO)
        i = next((i for i in have if i["title"] == title), None) or \
            github("POST", "/repos/%s/issues" % ISSUE_REPO, {"title": title, "body": body, "labels": labels})
        return i["number"], i["html_url"]
    have = json.loads(subprocess.run(["gh", "issue", "list", "-R", ISSUE_REPO, "--state", "open", "--search", title + " in:title",
                                      "--json", "title,url"], capture_output=True, text=True, check=True).stdout)
    url = next((i["url"] for i in have if i["title"] == title), None) or subprocess.run(
        ["gh", "issue", "create", "-R", ISSUE_REPO, "--title", title, "--body", body, "--label", labels[0], "--label", labels[1]],
        capture_output=True, text=True, check=True).stdout.strip()
    return int(url.rsplit("/", 1)[1]), url


def git(*a, cwd=HERE, auth=False):
    pre = []
    if auth:
        cred = base64.b64encode(("x-access-token:" + token()).encode()).decode()
        pre = ["-c", "http.https://github.com/.extraheader=AUTHORIZATION: basic " + cred]
    return subprocess.run(["git", *pre, *a], cwd=cwd, capture_output=True, text=True)


def on_github(branch):
    try:
        github("GET", "/repos/%s/git/ref/heads/%s" % (RECIPE_REPO, branch))
        return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise


def push_fork(name, ver, branch):
    """regenerate forks/NAME on a branch and push it; returns what went wrong, "" if nothing did"""
    f = git("fetch", "-q", "https://github.com/%s.git" % RECIPE_REPO, "main")
    if f.returncode:
        return "Could not fetch the recipes: " + f.stderr.strip()
    with tempfile.TemporaryDirectory() as tmp:
        wt = os.path.join(tmp, "wt")
        r = git("worktree", "add", "-q", "-B", branch, wt, "FETCH_HEAD")
        try:
            if r.returncode or not os.path.exists(os.path.join(wt, "tools", "refresh-fork.py")):
                return "Could not prepare a branch with tools/refresh-fork.py: " + r.stderr.strip()
            rf = subprocess.run([sys.executable, os.path.join(wt, "tools", "refresh-fork.py"), name], cwd=wt,
                                capture_output=True, text=True)
            if rf.returncode:
                return "%s:\n\n```\n%s\n```" % (
                    "Our changes no longer apply to the new upstream recipe; this needs a person" if rf.returncode == 2 else
                    "tools/refresh-fork.py failed", (rf.stdout + rf.stderr).strip()[-3000:])
            git("add", "-A", cwd=wt)
            msg = "%s: follow upstream %s\n\nRegenerated by tools/refresh-fork.py (update watcher). Not built yet." % (
                name, strip_prefix(ver))
            c = git("-c", "user.name=" + BOT[0], "-c", "user.email=" + BOT[1], "commit", "-q", "-m", msg, cwd=wt)
            if c.returncode:
                return "Nothing to commit after regenerating the recipe: " + (c.stdout + c.stderr).strip()
            p = git("push", "-q", "https://github.com/%s.git" % RECIPE_REPO, "%s:refs/heads/%s" % (branch, branch),
                    cwd=wt, auth=True)
            return "Could not push the branch: " + p.stderr.strip() if p.returncode else ""
        finally:
            git("worktree", "remove", "--force", wt)
            git("branch", "-D", branch)


def fork_pull_request(name, ver):
    """-> (worked, line for the issue). Every step can be repeated: an earlier run may have stopped after any of them"""
    branch = "update/%s-%s" % (name, strip_prefix(ver))
    try:
        for pr in github("GET", "/repos/%s/pulls?state=open&per_page=100" % RECIPE_REPO):
            # only our own branch: anybody can open a pull request from a fork with the same branch name
            if pr["head"]["ref"] == branch and ((pr["head"].get("repo") or {}).get("full_name") or "").lower() == RECIPE_REPO.lower():
                return True, "Pull request: %s" % pr["html_url"]
        problem = "" if on_github(branch) else push_fork(name, ver, branch)
        if problem:
            return False, problem
        pr = github("POST", "/repos/%s/pulls" % RECIPE_REPO, {
            "title": "%s: follow upstream %s" % (name, strip_prefix(ver)), "head": branch, "base": "main",
            "body": "Regenerated with `tools/refresh-fork.py %s`: current upstream recipe, our `fork.diff` and our "
                    "files, pkgrel = upstream + %d.\n\n**Not built or tested yet.** Build it, check it on the phone, "
                    "then merge and release." % (name, 100)})
        return True, "Pull request with the regenerated recipe: %s" % pr["html_url"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:     # OSError: also every error of urllib
        return False, "No pull request yet: %s" % e


def report(found, state, issues, prs, save):
    """open issues and pull requests. One finding that fails must not stop the others; it comes again on the next run"""
    reported, waiting = state.setdefault("reported", []), state.setdefault("waiting", {})     # waiting: finding -> issue
    for k, title, body in found:
        fork = k.split(":", 2)[1:] if k.startswith("fork:") else None
        if fork:            # a newer version replaces the one that still waits
            for old in [o for o in waiting if o.split(":", 2)[1] == fork[0] and o != k]:
                del waiting[old]
        known = k in reported
        print(("known: " if known else "new:   ") + title)
        if not issues or (known and k not in waiting):
            continue
        try:
            worked, line = fork_pull_request(*fork) if prs and fork else (True, "")
            if line:
                print("       " + line.splitlines()[0])
            if not known:
                if line:
                    body += "\n\n" + line + ("" if worked else "\n\nThe watcher tries again on its next run and comments here once it worked.")
                number, url = open_issue(title, body)
                print("       " + url)
                reported.append(k)
                if k.startswith("kwin:"):
                    state["kwin"] = k[5:]
                if not worked:
                    waiting[k] = number
            elif worked:
                github("POST", "/repos/%s/issues/%d/comments" % (ISSUE_REPO, waiting[k]), {"body": line})
                del waiting[k]
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
            print("       failed, again on the next run: %s" % e)
        save()


def main():
    issues = "--issues" in sys.argv[1:]
    prs = "--pull-requests" in sys.argv[1:]
    try:
        state = json.load(open(STATE))
    except (FileNotFoundError, ValueError):
        state = {}

    def save():
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE + ".new", "w") as f:
            json.dump(state, f, indent=1)
        os.replace(STATE + ".new", STATE)

    found = findings(state)
    report(found, state, issues, prs and bool(token()), save)
    if not found:
        print("nothing newer upstream")
    save()


if __name__ == "__main__":
    main()
