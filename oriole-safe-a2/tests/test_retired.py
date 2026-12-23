import subprocess, unittest
from pathlib import Path

class Retired(unittest.TestCase):
    def test_inhibited(self):
        d = Path('components/oriole-system')
        for p in [*Path('scripts').glob('*.sh'), *(d/'src'/n for n in
                ('oriole-upgrade','oriole-kernel-update','oriole-mark-boot-successful','oriole-test-boot'))]:
            self.assertEqual(len(p.read_text().splitlines()), 3)
            self.assertEqual(subprocess.run(['/bin/sh',p,'flash'], capture_output=True).returncode, 77)
        for p in [d/'Makefile', d/'systemd/oriole-charging.target']:
            self.assertNotRegex(p.read_text().split('check:')[0],r'mark-boot-successful|test-boot|kaltstart-rettung')

    def test_historical_files_not_executable(self):
        for p in Path('historical').rglob('*'):
            if p.is_file():
                self.assertFalse(p.stat().st_mode & 0o111,p)
