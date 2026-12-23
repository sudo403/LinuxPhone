#!/usr/bin/python3
# Tests for the pure parts of oriole-suspend: settings file and sleep balance
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest

loader = importlib.machinery.SourceFileLoader('suspend', os.path.join(os.path.dirname(__file__), '..', 'src', 'oriole-suspend'))
s = importlib.util.module_from_spec(importlib.util.spec_from_loader('suspend', loader))
loader.exec_module(s)


class Settings(unittest.TestCase):
	def setUp(self):
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		self.folder = folder.name
		s.CONF = self.folder + '/conf'

	def test_defaults_without_file(self):
		v = s.settings()
		self.assertEqual((v['SUSPEND_AFTER_WAKEUP'], v['SUSPEND_AFTER_SCREEN_OFF']), (2, 5))
		self.assertEqual((v['SUSPEND_LATEST_AFTER_WAKEUP'], v['SUSPEND_LATEST_AFTER_SCREEN_OFF']), (20, 60))
		self.assertEqual((v['ACTIVITY_THRESHOLD'], v['SUSPEND_ON_CABLE'], v['WIFI_IN_SLEEP']), (10, 'no', 'on'))

	def test_file_with_comments_and_quotes(self):
		with open(s.CONF, 'w') as f:
			f.write('# comment\nSUSPEND_AFTER_WAKEUP=7  # trailing\nSUSPEND_ON_CABLE="yes"\nWIFI_IN_SLEEP=off\n'
				'ACTIVITY_THRESHOLD=abc\nUNKNOWN=1\n')
		v = s.settings()
		self.assertEqual(v['SUSPEND_AFTER_WAKEUP'], 7)
		self.assertEqual(v['SUSPEND_ON_CABLE'], 'yes')
		self.assertEqual(v['WIFI_IN_SLEEP'], 'off')
		self.assertEqual(v['ACTIVITY_THRESHOLD'], 10)	# not a number: default stays
		self.assertNotIn('UNKNOWN', v)

	def test_shipped_file_matches_defaults(self):
		s.CONF = os.path.join(os.path.dirname(__file__), '..', 'config', 'oriole-suspend.conf')
		v = s.settings()
		self.assertEqual(v['SUSPEND_AFTER_WAKEUP'], 2)
		self.assertEqual(v['SUSPEND_LATEST_AFTER_SCREEN_OFF'], 60)
		self.assertEqual(v['SUSPEND_ON_CABLE'], 'no')


class Balance(unittest.TestCase):
	def balance(self, text):
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		s.BALANCE = folder.name + '/balance'
		if text is not None:
			with open(s.BALANCE, 'w') as f:
				f.write(text)
		return s.sleep_balance()

	def test_long_phase(self):
		self.assertEqual(self.balance('100.0 5000000 0 7300.0 4900000 0\n'),
				 ', 2.00 h, 100 mAh, avg 50.0 mA [balance 100 5000 0 7300 4900 0]')

	def test_short_phase_without_current(self):
		self.assertEqual(self.balance('100.0 5000000 0 160.0 4999000 0'),
				 ', 60 s, 1 mAh [balance 100 5000 0 160 4999 0]')

	def test_on_cable(self):
		self.assertIn(', on cable', self.balance('0.0 5000000 1 7200.0 5001000 1'))

	def test_incomplete(self):
		self.assertEqual(self.balance(None), '')
		self.assertEqual(self.balance('100.0 - 0 200.0 5000 0'), '')


if __name__ == '__main__':
	unittest.main()
