# SPDX-License-Identifier: GPL-3.0-or-later
"""The on-phone GN1 calibration step (oriole_android_parts/phone/oriole-gn1-calibrate), without a phone."""
import errno
import importlib.machinery
import importlib.util
import json
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from oriole_android_parts.tuning import gn1  # noqa: E402

SCRIPT = os.path.join(HERE, 'oriole_android_parts', 'phone', 'oriole-gn1-calibrate')
FIXTURE = os.path.join(HERE, 'tests', 'data', 'lc898128-read.json')


def load_script():
    loader = importlib.machinery.SourceFileLoader('oriole_gn1_calibrate', SCRIPT)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


cal = load_script()


def template_text():
    """A finished s5kgn1.yaml as the package ships it (Af block with both markers)"""
    af = dict.fromkeys(['range', 'macro_logical', 'infinity_logical', 'hyperfocal_logical', 'flat_curve_ratio',
                        'macro_distance', 'search_min', 'search_max', 'start', 'centre', 'coarse_from',
                        'coarse_step', 'fine_step'], 7)
    return '  - Agc:\n' + '\n'.join(gn1.blocks(af)) + '\n  - Ccm:\n'


def fixture():
    with open(FIXTURE) as f:
        return json.load(f)


class Replay:
    """Plays back a recorded I2C transcript; every write must be byte-identical and in the same order."""

    def __init__(self, test, transcript):
        self.test, self.transcript, self.pos = test, transcript, 0

    def xfer(self, wbuf, rlen=0):
        self.test.assertLess(self.pos, len(self.transcript), 'more transactions than recorded')
        w, n, r = self.transcript[self.pos]
        self.test.assertEqual((bytes(wbuf).hex(), rlen), (w, n), 'transaction %d' % self.pos)
        self.pos += 1
        return bytes.fromhex(r) if r is not None else None


class Insertion(unittest.TestCase):
    def test_template_is_the_data_file(self):
        with open(os.path.join(HERE, 'data', 's5kgn1-pdaf.yaml')) as f:
            self.assertEqual(cal.PDAF_TEMPLATE, f.read().rstrip('\n'))
        self.assertEqual((cal.AF_MARK, cal.PDAF_MARK), (gn1.AF_MARK, gn1.PDAF_MARK))

    def test_same_as_gn1_calibrate(self):
        text = template_text()
        e = fixture()['expected']
        cases = [
            (e['infinity'], e['macro'], e['dcc_slope'], e['dcc_offset']),
            (0, 4095, [0.25 * i for i in range(48)], [-0.75 * i for i in range(48)]),
            (416, 3443, [16383.75] * 48, [-8192.0, 8191.75] * 24),
        ]
        for args in cases:
            out = cal.calibrate(text, *args)
            self.assertEqual(out, gn1.calibrate(text, *args))
            self.assertNotIn('@CALIBRATION', out)
            self.assertIn('      infinity: %d\n      macro: %d\n' % args[:2], out)
            for mod in (cal, gn1):
                with self.assertRaises(ValueError):
                    mod.calibrate(out, *args)
        with self.assertRaises(ValueError):
            cal.calibrate(text, 1, 2, [1.0] * 47, [1.0] * 48)


class RawRead(unittest.TestCase):
    def setUp(self):
        self.fx = fixture()
        h = self.fx['helper']
        self.helper = bytes((i * h['multiplier'] + h['addend']) & 0xFF for i in range(h['length']))
        sleep = mock.patch.object(cal.time, 'sleep', lambda s: None)
        sleep.start()
        self.addCleanup(sleep.stop)

    def test_parse_recorded_read(self):
        replay = Replay(self, self.fx['transcript'])
        raw = cal.read_calibration(cal.Lc898128(replay.xfer), self.helper, log=lambda m: None)
        self.assertEqual(replay.pos, len(self.fx['transcript']), 'fewer transactions than recorded')
        self.assertEqual(cal.evaluate(*raw), self.fx['expected'])

    def test_writes_only_to_allowed_targets(self):
        for w, n, r in self.fx['transcript']:
            data = bytes.fromhex(w)
            a = (data[0] << 8) | data[1]
            if n:
                self.assertEqual(len(data), 2)
            elif len(data) == 6 and a in cal.RAM_WRITES:
                if a == 0xC000:
                    self.assertNotIn(int.from_bytes(data[2:], 'big'), cal.IO_FORBIDDEN)
            else:
                self.assertIn(a, cal.CNT_WRITES)
        chip = cal.Lc898128(lambda w, n=0: self.fail('no transaction expected'))
        for call in (lambda: chip.ram_write(0x8000, 0), lambda: chip.io_write(0xE07014, 0),
                     lambda: chip.io_write(0xE07554, 0xAAAAAAAA), lambda: chip.cnt_write(0x4004, b'\0')):
            with self.assertRaises(SystemExit):
                call()

    def test_wrong_checksum_stops(self):
        t = [list(x) for x in self.fx['transcript']]
        i = next(k for k, x in enumerate(t) if x[0] == 'f00e' and x[1] == 8)
        t[i][2] = '00' * 8
        replay = Replay(self, t[:i + 3])        # checksum read, then IO 0xE0701C = 2 (two writes), then stop
        with self.assertRaisesRegex(SystemExit, 'checksum'):
            cal.read_calibration(cal.Lc898128(replay.xfer), self.helper, log=lambda m: None)
        self.assertEqual(replay.pos, i + 3)

    def test_selection_like_the_hal(self):
        e = self.fx['expected']
        fields = {k: e[k] for k in cal.LAYOUT_A}
        slope = [int(v * 4) for v in e['dcc_slope']]
        offset = [int(v * 4) & 0xFFFF for v in e['dcc_offset']]
        fields.update(infinity_fwd=-1, macro_fwd=-1)
        v = cal.evaluate(0x0901, fields, slope, offset)
        self.assertEqual((v['selected'], v['infinity'], v['macro']), ('down', 480, 3400))
        fields.update(infinity_down=-1, macro_down=-1)
        with self.assertRaises(SystemExit):
            cal.evaluate(0x0901, fields, slope, offset)
        with self.assertRaises(SystemExit):
            cal.evaluate(0x0901, {k: e[k] for k in cal.LAYOUT_A}, [0xFFFF] * 48, offset)

    def test_helper_hash(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(self.helper)
            f.flush()
            with self.assertRaisesRegex(SystemExit, 'does not match'):
                cal.check_helper(f.name)


class FakeKeeper:
    instances = []

    def __init__(self, node):
        self.node, self.error, self.started, self.stopped = node, None, False, False
        FakeKeeper.instances.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


class FakeBus:
    def __init__(self, fail_at):
        self.calls, self.fail_at, self.closed = 0, fail_at, False

    def xfer(self, wbuf, rlen=0):
        self.calls += 1
        if self.calls == self.fail_at:
            raise OSError(errno.EREMOTEIO, 'Remote I/O error')
        return b'\x09\x17\x01\x00' if rlen else None   # version 0x0901

    def close(self):
        self.closed = True


class Command(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        d = self.dir.name
        self.input = os.path.join(d, 'tuning-in.yaml')
        self.output = os.path.join(d, 'etc', 'tuning-out.yaml')
        with open(self.input, 'w') as f:
            f.write(template_text())
        self.values = cal.evaluate(0x0901, *self._raw())
        for name, value in (('check_helper', lambda p: b''), ('read_phone', self._read_phone)):
            p = mock.patch.object(cal, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.reads = 0

    def _raw(self):
        e = fixture()['expected']
        return ({k: e[k] for k in cal.LAYOUT_A}, [int(v * 4) for v in e['dcc_slope']],
                [int(v * 4) & 0xFFFF for v in e['dcc_offset']])

    def _read_phone(self, helper, bus, wait, log):
        self.reads += 1
        return self.values

    def run_main(self, *args):
        with mock.patch('sys.stdout'):
            return cal.main(['--input', self.input, '--output', self.output] + list(args))

    def test_writes_calibrated_file(self):
        self.assertEqual(self.run_main(), 0)
        with open(self.output) as f:
            out = f.read()
        v = self.values
        self.assertEqual(out, gn1.calibrate(template_text(), v['infinity'], v['macro'], v['dcc_slope'],
                                            v['dcc_offset']))
        self.assertEqual(stat.S_IMODE(os.stat(self.output).st_mode), 0o644)
        self.assertEqual(os.listdir(os.path.dirname(self.output)), ['tuning-out.yaml'])

    def test_refuses_existing_output(self):
        os.makedirs(os.path.dirname(self.output))
        with open(self.output, 'w') as f:
            f.write('mine\n')
        with self.assertRaisesRegex(SystemExit, 'exists'):
            self.run_main()
        self.assertEqual(self.reads, 0, 'the chip must not be touched')
        with open(self.output) as f:
            self.assertEqual(f.read(), 'mine\n')
        self.assertEqual(self.run_main('--force'), 0)
        self.assertEqual(self.reads, 1)

    def test_refuses_input_without_markers(self):
        self.assertEqual(self.run_main(), 0)
        self.input = self.output
        self.output = self.output + '.2'
        with self.assertRaisesRegex(SystemExit, 'markers'):
            self.run_main()
        self.assertEqual(self.reads, 1)

    def test_values_only(self):
        with mock.patch('sys.stdout') as out:
            self.assertEqual(cal.main(['--values-only', '--output', self.output]), 0)
        printed = ''.join(c.args[0] for c in out.write.call_args_list)
        self.assertEqual(json.loads(printed), json.loads(json.dumps(self.values)))
        self.assertFalse(os.path.exists(self.output))


class Discovery(unittest.TestCase):
    def test_lens_and_bus(self):
        with tempfile.TemporaryDirectory() as d:
            client = os.path.join(d, 'devices', 'soc', '10970000.i2c', 'i2c-7', '7-000c')
            os.makedirs(os.path.join(client, 'of_node'))
            with open(os.path.join(client, 'of_node', 'compatible'), 'wb') as f:
                f.write(b'asahi-kasei,ak7377\0')
            for n, name in ((2, 'imx355 2-001a'), (5, 'ak7377 7-000c')):
                sd = os.path.join(d, 'v4l', 'v4l-subdev%d' % n)
                os.makedirs(sd)
                with open(os.path.join(sd, 'name'), 'w') as f:
                    f.write(name + '\n')
            os.symlink(client, os.path.join(d, 'v4l', 'v4l-subdev5', 'device'))
            with mock.patch.object(cal, 'V4L', os.path.join(d, 'v4l')):
                node, dev = cal.find_subdev('asahi-kasei,ak7377', 'ak7377')
                self.assertEqual(node, '/dev/v4l-subdev5')
                self.assertEqual(cal.bus_of(dev), '/dev/i2c-7')
                self.assertEqual(cal.find_subdev('samsung,s5kgn1', 's5kgn1'), (None, None))
        with self.assertRaises(SystemExit):
            cal.bus_of('/sys/devices/platform/foo/bar')


class PhoneRead(unittest.TestCase):
    """read_phone around the chip: refusal when the camera is in use, clean stop on an I2C error"""

    def setUp(self):
        FakeKeeper.instances = []
        patches = [mock.patch.object(cal, 'find_devices', lambda bus, wait: ('/dev/v4l-subdev9', '/dev/i2c-0')),
                   mock.patch.object(cal, 'find_subdev', lambda c, n: (None, None)),
                   mock.patch.object(cal, 'PowerKeeper', FakeKeeper),
                   mock.patch.object(cal.time, 'sleep', lambda s: None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_camera_in_use(self):
        with mock.patch.object(cal, 'holders', lambda nodes: [(123, 'cam', '/dev/video0')]):
            with self.assertRaisesRegex(SystemExit, 'in use'):
                cal.read_phone(b'', None, 0, lambda m: None)
        self.assertEqual(FakeKeeper.instances, [])

    def test_i2c_error_no_retry(self):
        bus = FakeBus(fail_at=3)
        with mock.patch.object(cal, 'holders', lambda nodes: []), \
                mock.patch.object(cal, 'I2cBus', lambda dev: bus):
            with self.assertRaisesRegex(SystemExit, 'I2C error'):
                cal.read_phone(b'', None, 0, lambda m: None)
        self.assertEqual(bus.calls, 3)
        self.assertTrue(bus.closed)
        self.assertTrue(FakeKeeper.instances[0].stopped)


if __name__ == '__main__':
    unittest.main()
