#!/usr/bin/python3
# Tests for oriole-wifi-recovery; the sequence runs against a mock NetworkManager on its own D-Bus
import importlib.machinery
import importlib.util
import os
import struct
import subprocess
import tempfile
import threading
import time
import unittest

from gi.repository import Gio, GLib

lader = importlib.machinery.SourceFileLoader('recovery', os.path.join(os.path.dirname(__file__), '..', 'src', 'oriole-wifi-recovery'))
h = importlib.util.module_from_spec(importlib.util.spec_from_loader('recovery', lader))
lader.exec_module(h)
A = h.make_attribute
U32 = lambda n: struct.pack('=I', n)


def vendor(oui, number, command=h.NL80211_CMD_VENDOR):
	return struct.pack('=BBH', command, 1, 0) + A(3, U32(5)) + A(195, U32(oui)) + A(196, U32(number)) + A(197, b'x' * 5)


class Netlink(unittest.TestCase):
	def test_only_hang(self):
		self.assertTrue(h.is_hang(vendor(0x001018, 33)))
		self.assertFalse(h.is_hang(vendor(0x001A11, 33)))	# Google event with the same number
		self.assertFalse(h.is_hang(vendor(0x001018, 34)))
		self.assertFalse(h.is_hang(vendor(0x001018, 33, command=46)))

	def test_garbage(self):
		for n in range(40):
			h.is_hang(vendor(0x001018, 33)[:n])
			list(h.messages(b'\xff' * n))
		self.assertFalse(h.is_hang(b''))

	def test_several_messages(self):
		one = lambda typ, d: struct.pack('=IHHII', 16 + len(d), typ, 0, 0, 0) + d + b'\0' * (-len(d) % 4)
		data = one(43, b'abcde') + one(44, vendor(0x001018, 33))
		self.assertEqual([t for t, _ in h.messages(data)], [43, 44])
		self.assertTrue(h.is_hang(list(h.messages(data))[1][1]))


class Watchdog(unittest.TestCase):
	def setUp(self):
		self.w = h.LastResortWatchdog()

	def failures(self, n, network='a', visible=('a',), ever=lambda n: True, now=0):
		return [self.w.failed(network, visible, ever, now) for _ in range(n)]

	def test_seventh_attempt_triggers_once(self):
		self.assertEqual(self.failures(9), [False] * 6 + [True] + [False] * 2)

	def test_success_resets(self):
		self.failures(6)
		self.w.connected()
		self.assertEqual(self.failures(7), [False] * 6 + [True])
		self.w.connected()
		self.assertTrue(self.failures(7)[-1])

	def test_every_network_in_range_must_fail(self):
		self.assertNotIn(True, self.failures(20, visible=('a', 'b')))
		self.assertEqual(self.failures(7, network='b', visible=('a', 'b')), [False] * 6 + [True])

	def test_never_connected_network(self):
		self.assertNotIn(True, self.failures(20, ever=lambda n: False))

	def test_empty_list(self):	# a stuck driver finds no networks either
		self.assertTrue(self.failures(7, visible=())[-1])

	def test_new_network_lifts_lock_only_after_two_hours(self):
		self.failures(7)
		self.w.networks({'a', 'b'}, 3600)
		self.assertIsNotNone(self.w.locked_since)
		self.w.networks({'a', 'b'}, 7300)		# not new
		self.assertIsNotNone(self.w.locked_since)
		self.w.networks({'a', 'b', 'c'}, 7300)
		self.assertIsNone(self.w.locked_since)

	def test_start_attempts(self):
		s = h.StartAttempts()
		self.assertEqual([s.one_more(t) for t in (0, 10, 20, 3605, 3606)], [True, True, False, True, False])


XML = '''<node>
<interface name="org.freedesktop.NetworkManager">
 <method name="GetDeviceByIpIface"><arg type="s" direction="in"/><arg type="o" direction="out"/></method>
 <property name="WirelessEnabled" type="b" access="read"/></interface>
<interface name="org.freedesktop.NetworkManager.Device">
 <property name="Managed" type="b" access="readwrite"/>
 <property name="ActiveConnection" type="o" access="read"/>
 <property name="AvailableConnections" type="ao" access="read"/>
 <signal name="StateChanged"><arg type="u"/><arg type="u"/><arg type="u"/></signal></interface>
<interface name="org.freedesktop.NetworkManager.Connection.Active"><property name="Connection" type="o" access="read"/></interface>
<interface name="org.freedesktop.NetworkManager.Settings.Connection">
 <method name="GetSettings"><arg type="a{sa{sv}}" direction="out"/></method></interface>
</node>'''
DEVICE, ATTEMPT, PROFILE = '/org/freedesktop/NetworkManager/Devices/4', '/a/1', '/s/1'


class MockNM:
	"""NetworkManager and interface in a thread of their own with their own main loop"""
	def __init__(self, address):
		self.radio, self.up, self.starts = True, True, True
		self.history = []
		self.ready = threading.Event()
		self.address = address
		threading.Thread(target=self.run, daemon=True).start()
		self.ready.wait(5)

	def run(self):
		context = GLib.MainContext()
		context.push_thread_default()
		self.bus = Gio.DBusConnection.new_for_address_sync(
			self.address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
			None, None)
		kinds = {i.name: i for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}
		for path, kind in ((h.NM_PATH, h.NM), (DEVICE, h.NM + '.Device'), (ATTEMPT, h.NM + '.Connection.Active'),
				  (PROFILE, h.NM + '.Settings.Connection')):
			self.bus.register_object(path, kinds[kind], self.method, self.read, self.write)
		self.bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'RequestName',
				   GLib.Variant('(su)', (h.NM, 0)), None, 0, -1, None)
		self.ready.set()
		GLib.MainLoop(context).run()

	def method(self, bus, who, path, kind, name, args, call):
		if name == 'GetDeviceByIpIface':
			call.return_value(GLib.Variant('(o)', (DEVICE,)))
		else:
			call.return_value(GLib.Variant('(a{sa{sv}})', ({'connection': {'timestamp': GLib.Variant('t', 5)}},)))

	def read(self, bus, who, path, kind, name):
		return {'WirelessEnabled': GLib.Variant('b', self.radio), 'Managed': GLib.Variant('b', True),
			'ActiveConnection': GLib.Variant('o', ATTEMPT), 'Connection': GLib.Variant('o', PROFILE),
			'AvailableConnections': GLib.Variant('ao', [PROFILE])}[name]

	def write(self, bus, who, path, kind, name, value):
		self.history.append((value.unpack(), time.monotonic()))
		if value.unpack():
			self.up = self.starts
		# on releasing, a running interface stays up (the real one resets the MAC and brings it back up)
		return True

	def state(self, new, old, reason):
		self.bus.emit_signal(None, DEVICE, h.NM + '.Device', 'StateChanged', GLib.Variant('(uuu)', (new, old, reason)))


class MockNetlink:
	def __init__(self):
		self.read_end, self.write_end = os.pipe()
		self.s = self
		self.fileno = lambda: self.read_end

	def notify(self):
		os.write(self.write_end, b'h')

	def hang_read(self):
		return os.read(self.read_end, 99) != b''


class Sequence(unittest.TestCase):
	def setUp(self):
		self.daemon = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--print-address=1'],
					       stdout=subprocess.PIPE, text=True)
		self.addCleanup(self.daemon.stdout.close)
		self.addCleanup(self.daemon.wait)
		self.addCleanup(self.daemon.kill)
		address = self.daemon.stdout.readline().strip()
		self.nm = MockNM(address)
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		h.MARKER = folder.name + '/marker'
		h.WAIT, h.ENABLE_TIMEOUT = 0.3, 0.6
		h.is_up = lambda: self.nm.up
		self.messages, self.ssr, self.down = [], [], []
		h.report = self.messages.append
		h.schedule_chip_power_off = lambda: self.ssr.append(1)

		def bring_down():
			self.down.append(len(self.values()))
			self.nm.up = False
		h.bring_down = bring_down
		self.bus = Gio.DBusConnection.new_for_address_sync(
			address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
			None, None)
		self.bus.set_exit_on_close(False)
		self.nm.bus.set_exit_on_close(False)
		self.nl = MockNetlink()
		self.service = h.Service(Gio, GLib, self.bus, self.nl)
		self.spin(0.1)

	def spin(self, seconds):
		loop = GLib.MainLoop()
		GLib.timeout_add(int(seconds * 1000), loop.quit)
		loop.run()

	def values(self):
		return [w for w, _ in self.nm.history]

	def test_hang_restarts(self):
		self.nl.notify()
		self.spin(1.2)
		self.assertEqual(self.values(), [False, True])
		self.assertEqual(self.down, [0])
		self.assertGreaterEqual(self.nm.history[1][1] - self.nm.history[0][1], 0.3)
		self.assertIn('WiFi is running again', self.messages)
		self.assertFalse(os.path.exists(h.MARKER))
		self.assertIsNone(self.service.sequence)
		self.nl.notify()	# once more: on HANG without an upper limit, like Android
		self.spin(1.3)
		self.assertEqual(self.values(), [False, True] * 2)

	def test_hang_while_starting(self):
		def crashes_once():
			if self.values()[-1] and len(self.values()) == 2:
				self.nl.notify()
			return self.nm.up
		h.is_up = crashes_once
		self.nl.notify()
		self.spin(3)
		self.assertEqual(self.values(), [False, True] * 2)

	def test_wifi_switched_off(self):
		self.nm.radio = False
		self.nl.notify()
		self.spin(0.5)
		self.assertEqual(self.values(), [])

	def test_start_fails(self):
		self.nm.starts = False
		self.nl.notify()
		self.spin(5.5)
		self.assertEqual(self.values(), [False, True] * 3)
		self.assertEqual(len(self.ssr), 2)
		self.assertIn('giving up', self.messages[-1])
		self.assertIsNone(self.service.sequence)

	def test_switching_off_during_the_restart(self):
		self.nm.starts = False
		self.nl.notify()
		self.spin(0.2)
		self.nm.radio = False
		self.spin(1.5)
		self.assertEqual(self.values(), [False, True])
		self.assertEqual(self.messages[-1], 'WiFi switched off meanwhile')

	def test_interface_stays_up(self):
		h.is_up = lambda: True
		self.nl.notify()
		self.spin(1.5)
		self.assertEqual(self.down, [0, 1])	# before releasing and once more afterwards
		self.assertEqual(self.values(), [False, True])

	def test_error_when_bringing_down_still_returns_wifi(self):
		def fails():
			raise OSError('probe')
		h.is_up, h.bring_down = lambda: True, fails
		self.nl.notify()
		self.spin(1.5)
		self.assertEqual(self.values(), [False, True])

	def test_interrupted_restart(self):
		open(h.MARKER, 'w').close()
		h.Service(Gio, GLib, self.bus, MockNetlink())
		self.spin(1.3)
		self.assertEqual(self.values(), [False, True])
		self.assertFalse(os.path.exists(h.MARKER))

	def attempts(self, n, old, reason):
		for _ in range(n):
			self.nm.state(h.PREPARE, 30, 0)
			self.nm.state(h.FAILED, old, reason)
		self.spin(1.4)

	def test_seven_failed_connections(self):
		self.attempts(6, 50, 11)
		self.assertEqual(self.values(), [])
		self.attempts(1, 70, 5)
		self.assertEqual(self.values(), [False, True])
		self.assertEqual(len(self.ssr), 1)
		self.attempts(9, 50, 11)	# locked until the next successful connection
		self.assertEqual(len(self.values()), 2)
		self.nm.state(h.ACTIVATED, 90, 0)
		self.attempts(7, 50, 11)
		self.assertEqual(len(self.values()), 4)

	def test_does_not_count(self):
		self.attempts(8, 60, 7)		# wrong password
		self.attempts(8, 50, 53)	# network not there
		self.attempts(8, 100, 8)	# existing connection lost
		self.assertEqual(self.values(), [])


if __name__ == '__main__':
	unittest.main()
