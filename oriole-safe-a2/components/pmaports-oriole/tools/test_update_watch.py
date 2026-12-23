#!/usr/bin/env python3
"""Tests for update-watch.py, without network: python3 tools/test_update_watch.py"""
import contextlib
import importlib.util
import io
import os
import subprocess
import unittest
import unittest.mock
import urllib.error

_spec = importlib.util.spec_from_file_location("uw", os.path.join(os.path.dirname(__file__), "update-watch.py"))
uw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(uw)


class Versions(unittest.TestCase):
    def test_numbers_compare_as_numbers(self):
        self.assertTrue(uw.newer("7.3.10", "7.3.9"))
        self.assertTrue(uw.newer("26.3.2", "26.2.4"))
        self.assertTrue(uw.newer("7.4", "7.3"))
        self.assertFalse(uw.newer("7.3.9", "7.3.9"))

    def test_release_candidate_is_older(self):
        self.assertTrue(uw.newer("7.4", "7.4_rc7"))
        self.assertTrue(uw.newer("7.4_rc7", "7.4_rc6"))

    def test_postmarketos_prefix(self):
        self.assertEqual(uw.strip_prefix("99991.58.0"), "1.58.0")
        self.assertEqual(uw.strip_prefix("1.58.1"), "1.58.1")
        # apk compares the prefixed version: the postmarketOS fork wins over a newer Alpine version
        self.assertTrue(uw.newer("99991.58.0", "1.58.1"))

    def test_split_rel(self):
        self.assertEqual(uw.split_rel("26.3.2-r0"), ("26.3.2", 0))
        self.assertEqual(uw.split_rel("99991.58.0-r2"), ("99991.58.0", 2))



class FakeGitHub:
    """answers the few requests of the watcher and remembers what was created"""

    def __init__(self):
        self.issues, self.comments, self.pulls, self.branches, self.fail = [], [], [], set(), set()

    def __call__(self, method, path, data=None):
        kind = path.split("?")[0].rsplit("/", 1)[-1]
        if (method, kind) in self.fail:
            raise urllib.error.HTTPError(path, 502, "Bad Gateway", None, None)
        if method == "GET" and "/git/ref/heads/" in path:
            if path.split("/git/ref/heads/")[1] not in self.branches:
                raise urllib.error.HTTPError(path, 404, "Not Found", None, None)
            return {}
        if method == "GET":
            return {"issues": self.issues, "pulls": self.pulls}[kind]
        if kind == "comments":
            self.comments.append((int(path.split("/")[-2]), data["body"]))
            return {}
        new = dict(data, number=len(self.issues) + 40, html_url="https://github.com/x/%s/%d" % (kind, len(self.issues) + 40))
        if kind == "pulls":
            assert data["head"] in self.branches, "GitHub knows no branch " + data["head"]
            new["head"] = {"ref": data["head"], "repo": {"full_name": uw.RECIPE_REPO}}
        getattr(self, kind).append(new)
        return new


MESA = ("fork:mesa:26.3.3", "Fork mesa: upstream has 26.3.3-r0", "Text.")
KERNEL = ("kernel:7.3.11", "Kernel: Linux 7.3.11 is out", "Text.")


class Reporting(unittest.TestCase):
    def setUp(self):
        self.hub, self.state, self.saved, self.pushed = FakeGitHub(), {}, [], []
        self.refresh = 0                    # exit code of refresh-fork.py
        for name, new in (("github", self.hub), ("token", lambda: "t"), ("git", self.git)):
            p = unittest.mock.patch.object(uw, name, new)
            p.start()
            self.addCleanup(p.stop)
        real = subprocess.run
        p = unittest.mock.patch.object(uw.subprocess, "run", lambda a, **k: subprocess.CompletedProcess(a, self.refresh, "out", "")
                                       if "refresh-fork.py" in str(a) else real(a, **k))
        p.start()
        self.addCleanup(p.stop)

    def git(self, *a, cwd=None, auth=False):
        if a[:2] == ("worktree", "add"):
            os.makedirs(a[-2] + "/tools")
            open(a[-2] + "/tools/refresh-fork.py", "w").close()
        if a[0] == "push":
            branch = a[-1].split("refs/heads/")[1]
            if branch in self.hub.branches:         # a new commit on another base: not a fast forward
                return subprocess.CompletedProcess(a, 1, "", "rejected")
            self.hub.branches.add(branch)
            self.pushed.append(branch)
        return subprocess.CompletedProcess(a, 0, "", "")

    def run_watcher(self, *found):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            uw.report(list(found), self.state, True, True, lambda: self.saved.append(dict(self.state)))
        return out.getvalue()

    def test_all_well(self):
        self.run_watcher(MESA)
        self.run_watcher(MESA)
        self.assertEqual((len(self.hub.issues), len(self.hub.pulls), self.hub.comments), (1, 1, []))
        self.assertIn(self.hub.pulls[0]["html_url"], self.hub.issues[0]["body"])

    def test_tries_again(self):
        self.refresh = 1
        self.run_watcher(MESA)
        self.run_watcher(MESA)
        self.assertEqual((len(self.hub.issues), len(self.hub.pulls), self.hub.comments), (1, 0, []))   # quiet while it fails
        self.assertIn("tries again", self.hub.issues[0]["body"])
        self.refresh = 0
        self.run_watcher(MESA)
        self.run_watcher(MESA)
        self.assertEqual((len(self.hub.issues), len(self.hub.pulls)), (1, 1))
        self.assertEqual([n for n, _ in self.hub.comments], [40])
        self.assertIn(self.hub.pulls[0]["html_url"], self.hub.comments[0][1])

    def test_connection_error_does_not_stop_the_others(self):
        self.hub.fail = {("GET", "pulls")}
        self.run_watcher(MESA, KERNEL)
        self.assertEqual([i["title"] for i in self.hub.issues], [MESA[1], KERNEL[1]])
        self.hub.fail = set()
        self.run_watcher(MESA, KERNEL)
        self.assertEqual((len(self.hub.pulls), len(self.hub.issues)), (1, 2))

    def test_branch_without_pull_request(self):
        self.hub.fail = {("POST", "pulls")}
        self.run_watcher(MESA)
        self.assertEqual((self.pushed, self.hub.pulls), (["update/mesa-26.3.3"], []))
        self.hub.fail = set()
        self.run_watcher(MESA)
        self.assertEqual((len(self.pushed), len(self.hub.pulls), len(self.hub.comments)), (1, 1, 1))

    def test_issue_fails(self):
        self.hub.fail = {("POST", "issues")}
        self.run_watcher(MESA, KERNEL)
        self.hub.fail = set()
        self.run_watcher(MESA, KERNEL)
        self.assertEqual([i["title"] for i in self.hub.issues], [MESA[1], KERNEL[1]])
        self.assertEqual(len(self.hub.pulls), 1)

    def test_newer_version_replaces_the_waiting_one(self):
        self.refresh = 2
        self.run_watcher(MESA)
        self.refresh = 0
        self.run_watcher(("fork:mesa:26.3.4", "Fork mesa: upstream has 26.3.4-r0", "Text."))
        self.assertEqual(self.state.get("waiting"), {})
        self.assertEqual([p["head"]["ref"] for p in self.hub.pulls], ["update/mesa-26.3.4"])

    def test_pull_request_of_a_stranger(self):
        """anybody can open one from a fork of their own with the same branch name; a deleted fork has no repo"""
        self.hub.pulls = [{"head": {"ref": "update/mesa-26.3.3", "repo": r}, "html_url": "https://github.com/evil/1"}
                          for r in ({"full_name": "stranger/pmaports-oriole"}, None)]
        self.run_watcher(MESA)
        self.assertEqual((len(self.hub.pulls), self.pushed), (3, ["update/mesa-26.3.3"]))
        self.assertNotIn("evil", self.hub.issues[0]["body"])

    def test_kwin_change_is_not_lost(self):
        self.state = {"kwin": "6.8.4-r3"}
        index = {"kwin": ("99996.8.5", 0, "repo")}
        with unittest.mock.patch.multiple(uw, kernel_releases=lambda: [], libcamera_tags=lambda: [],
                                          apkindex_versions=lambda names: index):
            self.hub.fail = {("POST", "issues")}
            self.run_watcher(*uw.findings(self.state))
            self.hub.fail = set()
            self.run_watcher(*uw.findings(self.state))
            self.assertEqual(len(self.hub.issues), 1)
            self.assertEqual(uw.findings(self.state), [])

    def test_state_of_older_versions(self):
        self.state = {"reported": [MESA[0]], "kwin": "6.8.4-r3"}
        self.run_watcher(MESA)
        self.assertEqual((self.hub.issues, self.hub.pulls), ([], []))


if __name__ == "__main__":
    unittest.main()
