import unittest
from safe import ram_preflight as r
from safe.installer import blockers


def fixture():
    device = dict(id='a'*64, product='oriole', bootloader=r.BL, radio=r.RADIO, slot='a')
    adb = dict(device, transport='adb', build=r.BUILD, virtual_ab='true', dynamic='true',
               boot_completed='1', ota='idle', battery=70, vbmeta_digest=r.VBMETA)
    fb = dict(device, transport='fastboot', userspace='no', slot_count=2, locked=False,
              snapshot='none', successfula='yes', successfulb='yes', unbootablea='no',
              unbootableb='yes', max_download=r.BOOT[1], **{'retry-counta':'2','retry-countb':'2'})
    return dict(id=device['id'], backup='verified', recovery='verified', usb='qualified',
                stock=dict(adb, verified='green', locked=True, vbstate='locked'),
                android=dict(adb, verified='orange', locked=False, vbstate='unlocked'),
                before=fb, now=fb.copy())


class RamReview(unittest.TestCase):
    def test_scope(self):
        d = fixture()
        self.assertEqual(r.review(d, 'ram'), [])
        self.assertIn('unbootableb', blockers(d['now'], d['id']))
        self.assertEqual(r.review(d, 'live'), ['ram_return'])
        d['ram_return'] = 'verified'
        self.assertEqual(r.review(d, 'live'), [])

    def test_stop(self):
        for key, attr, value in [('stock','verified','orange'), ('android','build','A1'),
            ('android','vbmeta_digest','b'*64), ('android','ota','pending'),
            ('android','battery',69), ('before','id','c'*64), ('now','slot','b'),
            ('now','userspace','yes'), ('now','snapshot','merging'), ('now','locked',0),
            ('now','successfula','no'), ('now','unbootablea','yes'), ('now','retry-counta','1'),
            ('now','unbootableb','no'), ('before','max_download',r.BOOT[1]-1)]:
            with self.subTest(key=key, attr=attr):
                d = fixture()
                d[key][attr] = value
                self.assertTrue(r.review(d, 'ram'))

    def test_missing(self):
        self.assertIn('id', r.review({'now':{}}, 'ram'))
        for section in ('stock','android','before','now'):
            for k in fixture()[section]:
                d = fixture()
                del d[section][k]
                self.assertTrue(r.review(d, 'ram'), (section,k))
        with self.assertRaises(ValueError):
            r.unique([('slot','b'),('slot','a')])
