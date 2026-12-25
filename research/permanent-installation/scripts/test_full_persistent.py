"""Admission failures must occur before compilation, copying or starting QEMU."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class Admission(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.src = self.base / "scripts"
        self.src.mkdir()
        self.runner = self.src / "run-full-persistent.py"
        self.runner.write_bytes(Path(__file__).with_name(self.runner.name).read_bytes())
        self.lower = self.base / "lower"
        self.lower.write_bytes(b"test")
        self.sha = hashlib.sha256(b"test").hexdigest()
        (self.base / "download-provenance.json").write_text(json.dumps(
            {"files": [{"name": "tree-test.apk", "sha256": self.sha}]}))
        self.work = self.base / "new"
        self.old = self.base / "old"
        self.old.mkdir()
        for name in ("credential.private", "disk.img", "full-result.json"):
            (self.old / name).write_text("{}")

    def refuses(self, reason, *args):
        result = subprocess.run([sys.executable, "-B", self.runner, "--workspace", self.work,
            "--squashfs", self.lower, "--expected-sha256", self.sha,
            "--interactive-source", self.src, "--kernel", self.lower, "--tree-apk", self.lower,
            "--cc", self.base / "no-compiler", "--hostdb", self.base, "--qemu-modules", self.base,
            "--reuse-passed-workspace", self.old, *args], text=True, capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(reason, result.stderr)
        self.assertFalse((self.work / "disk.img").exists())
        self.assertEqual((self.old / "disk.img").read_text(), "{}")

    def test_changed_lower(self):
        self.refuses("source image mismatch", "--expected-sha256", "0" * 64)

    def test_missing_proof(self):
        self.refuses("not a successful full two-boot proof")

    def test_symlink(self):
        credential = self.old / "credential.private"
        credential.unlink()
        credential.symlink_to(self.lower)
        self.refuses("owned regular proof/disk/credential")

    def test_existing_workspace(self):
        self.work.mkdir()
        self.refuses("FileExistsError")

    def test_wrong_apk(self):
        apk = self.base / "other.apk"
        apk.write_bytes(b"wrong")
        self.refuses("APK provenance mismatch", "--tree-apk", apk)


if __name__ == "__main__":
    unittest.main()
