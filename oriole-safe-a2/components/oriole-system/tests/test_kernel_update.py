#!/usr/bin/env python3
"""Tests for oriole-kernel-update with fake partitions: python3 tests/test_kernel_update.py"""
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(env):
    os.environ.update(env)
    path = os.path.join(HERE, "..", "src", "oriole-kernel-update")
    spec = importlib.util.spec_from_loader("oku", importlib.machinery.SourceFileLoader("oku", path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def devinfo(a_flags, b_flags, a_retry=2, b_retry=2):
    d = bytearray(128)
    d[0:4] = b"DEVI"
    d[4], d[6] = 3, 15
    d[48], d[49], d[52], d[53] = a_retry, a_flags, b_retry, b_flags
    return bytes(d)


class KernelUpdate(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        t = self.t.name
        for n in ("parts", "boot", "state", "modules/7.3.9", "modules/7.3.9-r325", "kernel"):
            os.makedirs(os.path.join(t, n))
        open(os.path.join(t, "devinfo"), "wb").write(devinfo(0x0a, 0x06))   # a successful, b active+successful
        for p in ("boot_a", "boot_b", "vendor_boot_a", "vendor_boot_b"):
            open(os.path.join(t, "parts", p), "wb").write(b"\0" * 4096)
        open(os.path.join(t, "boot", "boot.img"), "wb").write(b"NEWBOOT" * 100)
        open(os.path.join(t, "boot", "vendor_boot.img"), "wb").write(b"NEWVENDOR" * 100)
        open(os.path.join(t, "kernel", "kernel.release"), "w").write("7.3.9-r325\n")
        self.lun = os.path.join(t, "boot_lun_enabled")
        open(self.lun, "w").write("0x00000002\n")
        os.chmod(self.lun, 0o644)
        open(os.path.join(t, "bootconfig"), "w").write('androidboot.slot_suffix = "_b"\n')
        self.m = load({"ORIOLE_DEVINFO": os.path.join(t, "devinfo"), "ORIOLE_PARTS": os.path.join(t, "parts"),
                       "ORIOLE_BOOT": os.path.join(t, "boot"), "ORIOLE_KERNEL_STATE": os.path.join(t, "state"),
                       "ORIOLE_KERNEL_RELEASE": os.path.join(t, "kernel", "kernel.release"),
                       "ORIOLE_MODULES": os.path.join(t, "modules"), "ORIOLE_BOOT_LUN": self.lun,
                       "ORIOLE_BOOTCONFIG": os.path.join(t, "bootconfig"),
                       "ORIOLE_KEEP": os.path.join(t, "keep")})

    def tearDown(self):
        self.t.cleanup()

    def test_active_slot(self):
        self.assertEqual(self.m.active_slot(self.m.read_devinfo()), 1)

    def test_switch_flags(self):
        d = self.m.switch(bytearray(devinfo(0x0a, 0x06)), 0)
        self.assertEqual((d[48], d[49]), (3, 0x04))   # a: active, not successful, not fastboot_ok, 3 tries (Android)
        self.assertEqual((d[52], d[53]), (2, 0x02))   # b: inactive, stays successful (fallback)

    def test_two_active_slots_refused(self):
        with self.assertRaises(SystemExit):
            self.m.active_slot(bytearray(devinfo(0x06, 0x06)))

    def test_write_and_switch(self):
        self.m.os.geteuid = lambda: 0
        self.m.os.uname = lambda: os.uname_result(("Linux", "pixel6", "7.3.9", "#1", "aarch64"))
        self.assertEqual(self.m.main(), 0)
        t = self.t.name
        self.assertTrue(open(os.path.join(t, "parts", "boot_a"), "rb").read().startswith(b"NEWBOOT"))
        self.assertTrue(open(os.path.join(t, "parts", "vendor_boot_a"), "rb").read().startswith(b"NEWVENDOR"))
        self.assertEqual(open(os.path.join(t, "parts", "boot_b"), "rb").read(), b"\0" * 4096)
        d = self.m.read_devinfo()
        self.assertEqual(self.m.active_slot(d), 0)
        self.assertEqual(open(os.path.join(t, "state", "slot_a")).read().strip(), "7.3.9-r325")
        self.assertEqual(open(os.path.join(t, "state", "slot_b")).read().strip(), "7.3.9")
        self.assertEqual(open(self.lun).read().strip(), "1")       # boot LU A

    def test_read_only_boot_lun_changes_nothing(self):
        self.m.os.geteuid = lambda: 0
        self.m.os.uname = lambda: os.uname_result(("Linux", "pixel6", "7.3.9", "#1", "aarch64"))
        os.chmod(self.lun, 0o444)
        with self.assertRaises(SystemExit):
            self.m.main()
        self.assertEqual(self.m.active_slot(self.m.read_devinfo()), 1)
        self.assertEqual(open(os.path.join(self.t.name, "parts", "boot_a"), "rb").read(), b"\0" * 4096)

    def test_running_slot(self):
        self.assertEqual(self.m.running_slot(), 1)

    def test_too_large_image_changes_nothing(self):
        self.m.os.geteuid = lambda: 0
        self.m.os.uname = lambda: os.uname_result(("Linux", "pixel6", "7.3.9", "#1", "aarch64"))
        open(os.path.join(self.t.name, "boot", "boot.img"), "wb").write(b"X" * 8192)
        with self.assertRaises(SystemExit):
            self.m.main()
        self.assertEqual(self.m.active_slot(self.m.read_devinfo()), 1)

    def _fill_running_slot_b(self, vendor):
        t = self.t.name
        open(os.path.join(t, "kernel", "kernel.release"), "w").write("7.3.9\n")
        open(os.path.join(t, "parts", "boot_b"), "r+b").write(b"NEWBOOT" * 100)
        open(os.path.join(t, "parts", "vendor_boot_b"), "r+b").write(vendor)
        self.m.os.geteuid = lambda: 0
        self.m.os.uname = lambda: os.uname_result(("Linux", "pixel6", "7.3.9", "#1", "aarch64"))

    def test_same_kernel_and_initramfs_nothing_to_do(self):
        self._fill_running_slot_b(b"NEWVENDOR" * 100)
        self.assertEqual(self.m.main(), 0)
        self.assertEqual(self.m.active_slot(self.m.read_devinfo()), 1)
        self.assertEqual(open(os.path.join(self.t.name, "parts", "boot_a"), "rb").read(), b"\0" * 4096)

    def test_only_initramfs_changed_goes_to_other_slot(self):
        self._fill_running_slot_b(b"OLDVENDOR" * 100)
        self.assertEqual(self.m.main(), 0)
        t = self.t.name
        self.assertTrue(open(os.path.join(t, "parts", "boot_a"), "rb").read().startswith(b"NEWBOOT"))
        self.assertTrue(open(os.path.join(t, "parts", "vendor_boot_a"), "rb").read().startswith(b"NEWVENDOR"))
        self.assertTrue(open(os.path.join(t, "parts", "vendor_boot_b"), "rb").read().startswith(b"OLDVENDOR"))
        self.assertEqual(self.m.active_slot(self.m.read_devinfo()), 0)


if __name__ == "__main__":
    unittest.main()
