#!/usr/bin/env python3
"""Tests for oriole-upgrade: python3 tests/test_oriole_upgrade.py. The way back with the real apk: tests/container/rollback.sh"""
import base64
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
import unittest.mock

_path = os.path.join(os.path.dirname(__file__), "..", "src", "oriole-upgrade")
_spec = importlib.util.spec_from_loader("ou", importlib.machinery.SourceFileLoader("ou", _path))
ou = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ou)

PLAN = """fetch https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/APKINDEX.tar.gz
( 1/6) Upgrading systemd (263_rc2-r0 -> 263-r0)
( 2/6) Upgrading postmarketos-base-mesa (82-r0 -> 83-r0)
( 3/6) Replacing firmware-google-oriole-bt@oriole (0395-r1 -> 0395-r1)
( 4/6) Purging old-thing (1.0-r0)
( 5/6) Installing slurp (1.5.0-r0)
( 6/6) Downgrading foo (2.0-r1 -> 1.9-r0)
OK: 3590.7 MiB in 1626 packages
"""


class Plan(unittest.TestCase):
    def test_parse(self):
        plan = ou.parse_plan(PLAN)
        self.assertEqual(len(plan), 6)
        self.assertEqual(plan[2], ("Replacing", "firmware-google-oriole-bt", "0395-r1 -> 0395-r1"))
        self.assertEqual(plan[3], ("Purging", "old-thing", "1.0-r0"))

    def test_classify(self):
        boot, removals, kernel = ou.classify(ou.parse_plan(PLAN))
        self.assertEqual([p[1] for p in boot], ["systemd", "postmarketos-base-mesa", "firmware-google-oriole-bt"])
        self.assertEqual([p[1] for p in removals], ["old-thing", "foo"])
        self.assertEqual(kernel, [])

    def test_kernel(self):
        _, _, kernel = ou.classify([("Upgrading", "linux-postmarketos-gs101", "7.3.9-r324 -> 7.3.9-r325")])
        self.assertEqual(len(kernel), 1)

    def test_summary(self):
        plan = ou.parse_plan(PLAN)
        boot, removals, _ = ou.classify(plan)
        self.assertTrue(ou.summary(plan, boot, removals).startswith("6 changes:"))


class Arguments(unittest.TestCase):
    def rejected(self, *args):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            ou.parse_args(list(args))
        return e.exception.code

    def test_unknown_never_upgrades(self):
        for a in ("--hepl", "-n", "--dry-run", "--chec", "check"):
            self.assertEqual(self.rejected(a), 2, a)
        self.assertEqual(self.rejected("--help"), 0)
        self.assertEqual(self.rejected("--check", "--rollback"), 2)

    def test_known(self):
        a = ou.parse_args(["--yes", "--max", "5"])
        self.assertEqual((a.yes, a.max, a.check, a.rollback), (True, 5, False, False))
        self.assertEqual(ou.parse_args([]).max, 40)



class WayBack(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d, self.calls = d.name, []
        p = unittest.mock.patch.multiple(ou, STATE=d.name + "/state", LOG=d.name + "/log", run=self.run_command)
        p.start()
        self.addCleanup(p.stop)

    def run_command(self, *cmd, check=False):
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, PLAN if "--simulate" in cmd else "", "")

    def test_no_way_back_no_upgrade(self):
        with unittest.mock.patch.object(ou, "save_state", lambda plan: ("x", ["systemd: broken"])), \
                unittest.mock.patch.object(ou.sys, "argv", ["oriole-upgrade", "--yes"]), \
                unittest.mock.patch.object(ou.os, "geteuid", lambda: 0), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ou.main(), 2)
        self.assertIn("nothing changed", out.getvalue())
        self.assertEqual([c for c in self.calls if "upgrade" in c and "--simulate" not in c], [])

    def test_which_upgrade_is_undone(self):
        names = ["20261201-1", "20261202-1", "20261203-1", "20261204-1", "20261205-1.undone", "20261206-1.stopped"]
        for n in names:
            os.makedirs(os.path.join(ou.STATE, n, "packages"))
        os.makedirs(os.path.join(ou.STATE, "20261207-1"))           # of version 1.8.0 and older: without packages
        self.assertEqual(os.path.basename(ou.states()[-1]), "20261204-1")
        ou.prune()
        self.assertEqual([os.path.basename(d) for d in ou.states()], names[1:4])
        self.assertTrue(os.path.isdir(os.path.join(ou.STATE, names[0])))        # the list of versions stays

    def test_database(self):
        with open(self.d + "/installed", "w") as f:
            f.write("C:Q1abc=\nP:foo\nV:1.0-r0\nD:so:libc.so.1 bar\nF:\nF:etc\nM:0:0:755\nR:foo.conf\na:0:0:600\nZ:Q1x=\n"
                    "F:usr/bin\nR:foo\nZ:Q1y=\n\nC:Q1def=\nP:meta\nV:2-r0\n\n")
        with unittest.mock.patch.object(ou, "DB", self.d):
            db = ou.installed()
        self.assertEqual(sorted(db), ["foo", "meta"])
        self.assertEqual((db["foo"]["files"], db["foo"]["dirs"], db["foo"]["D"]),
                         ({"etc/foo.conf": "Q1x=", "usr/bin/foo": "Q1y="}, ["etc", "usr/bin"], "so:libc.so.1 bar"))
        self.assertEqual(db["meta"]["files"], {})

    def test_changed_settings(self):
        """the checksum of the package comes back, everything else in the database stays byte for byte"""
        os.makedirs(self.d + "/etc")
        for n in ("a", "b"):
            with open(self.d + "/etc/" + n, "w") as f:
                f.write("default")
        os.symlink("a", self.d + "/etc/link")
        z = ["Q1" + base64.b64encode(hashlib.sha1(x).digest()).decode() for x in (b"default", b"default", b"a")]
        text = "C:Q1abc=\nP:foo\nV:1.0-r0\nF:etc\nR:a\na:0:0:600\nZ:%s\nR:b\nZ:%s\nR:link\na:0:0:777\nZ:%s\n\nC:Q1d=\nP:x\nV:2-r0\n\n" % tuple(z)
        with open(self.d + "/installed", "w") as f:
            f.write(text)
        with unittest.mock.patch.object(ou, "DB", self.d):
            self.assertEqual(ou.changed(ou.installed()["foo"], self.d), {})
            with open(self.d + "/etc/b", "w") as f:
                f.write("mine")
            sums = ou.changed(ou.installed()["foo"], self.d)
            self.assertEqual(sums, {"etc/b": z[1]})
            with open(self.d + "/installed", "w") as f:
                f.write(text.replace("R:b\nZ:" + z[1], "R:b\nZ:Q1mine="))
            ou.restore_checksums({"foo-1.0-r0": sums})
        with open(self.d + "/installed") as f:
            self.assertEqual(f.read(), text)


if __name__ == "__main__":
    unittest.main()
