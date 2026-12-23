"""Offline review of owner-supplied observations. No USB or execution adapter."""
import argparse
import json
from pathlib import Path
import re
from .installer import BL, RADIO, BUILD, verify_file
from .errors import Stop

VBMETA = '502a7043479019440632504b565b66fb21cddda5953f2de2e6264c1984b8eeb8'
BOOT = ('475c04860067bd16d459617a11b58ff6e5c497099693d134f8358bc756a0e56c', 13844480)
RAM = ('7707ca0f8f7b282529094272f29ee5d896e96f3cc3c32e6b1c35eb14d61eec78', 845824)
LIVE = ('275127c5122556c54b6f7952eed8eed2757ac5421b053d110a4dad1f6c41cbc5', 1153024)
ROOT = ('ff80ea8bada002d5fb9f1babba432c1e67437f2a1e694533100ad8ae099ddd3c', 446554112)
SLOTS = ('slot', 'successfula', 'unbootablea', 'retry-counta',
         'successfulb', 'unbootableb', 'retry-countb', 'snapshot')


def mismatch(d, expected):
    return [k for k, v in expected.items() if k not in d or type(d.get(k)) is not type(v) or d[k] != v]


def slot_errors(d):
    errors = mismatch(d, dict(slot='a', successfula='yes', unbootablea='no', snapshot='none'))
    for key in ('successfulb', 'unbootableb'):
        if d.get(key) not in ('yes', 'no'):
            errors.append(key)
    # A bootable but not successful B could be a pending update. Never try B.
    if d.get('unbootableb') == 'no' and d.get('successfulb') != 'yes':
        errors.append('pending-b')
    for slot in 'ab':
        key = 'retry-count' + slot
        if not isinstance(d.get(key), str) or not re.fullmatch('[0-7]', d[key]):
            errors.append(key)
    return errors


def review(report, mode):
    if mode not in ('ram', 'live') or not isinstance(report, dict):
        return ['input']
    expected = dict(backup='verified', usb='qualified', recovery='verified')
    if mode == 'live':
        expected['ram_return'] = 'verified'
    errors = mismatch(report, expected)
    identity = report.get('id')
    if not isinstance(identity, str) or not re.fullmatch('[0-9a-f]{64}', identity):
        errors.append('id')
    base = dict(id=identity, product='oriole', bootloader=BL, radio=RADIO, slot='a')
    for key, locked in [('stock', True), ('android', False)]:
        android = report.get(key)
        if not isinstance(android, dict):
            errors.append(key)
            continue
        expected = dict(base, transport='adb', build=BUILD, locked=locked,
                        vbstate='locked' if locked else 'unlocked',
                        verified='green' if locked else 'orange', vbmeta_digest=VBMETA,
                        virtual_ab='true', dynamic='true', boot_completed='1', ota='idle')
        errors.extend(key+'.'+x for x in mismatch(android, expected))
        battery = android.get('battery')
        if type(battery) is not int or not 70 <= battery <= 100:
            errors.append(key+'.battery')
    # Re-read immediately before the attempt, and after returning to bootloader.
    before = report.get('before')
    for key in ('before', 'now'):
        d = report.get(key)
        if not isinstance(d, dict):
            errors.append(key)
            continue
        expected = dict(base, transport='fastboot', locked=False, slot_count=2, userspace='no')
        errors.extend(key+'.'+x for x in mismatch(d, expected)+slot_errors(d))
        limit = d.get('max_download')
        if type(limit) is not int or not BOOT[1] <= limit <= 0xffffffff:
            errors.append(key+'.max_download')
        if key == 'now' and isinstance(before, dict):
            errors.extend('changed.'+k for k in (*SLOTS, 'max_download') if d.get(k) != before.get(k))
    return errors


def unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError('duplicate key')
    return d


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('report', type=Path)
    p.add_argument('mode', choices=('ram', 'live'))
    p.add_argument('kit', type=Path, help='oriole-a2-build for ram or oriole-live for live')
    a = p.parse_args()
    try:
        errors = review(json.loads(a.report.read_text(), object_pairs_hook=unique), a.mode)
        verify_file(a.kit/'boot.img', *BOOT)
        if a.mode == 'ram':
            verify_file(a.kit/'ram/vendor_boot.img', *RAM)
        else:
            verify_file(a.kit/'vendor_boot.img', *LIVE)
            verify_file(a.kit/'nura.sqfs', *ROOT)
    except (OSError, ValueError, Stop) as e:
        p.error(str(e))
    print(json.dumps(dict(observations=errors, files='matched', execution=False,
                          handoff='unconfirmed', hardware_rollback_floors='unknown')))
    return 2 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
