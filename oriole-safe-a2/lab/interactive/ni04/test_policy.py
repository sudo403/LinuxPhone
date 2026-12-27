import unittest
from copy import deepcopy
from .policy import CFG, header, surface


class Policy(unittest.TestCase):
    def test_skin(self):
        values=dict.fromkeys(['qi','gnss_tcxo','usb_pwr2','disp','quiet','battery'],36000)
        self.assertEqual(surface(values,False)['level'],0)
        self.assertEqual(surface(values,False)['targets']['big'],[60000,80000])
        self.assertEqual(surface(values,False,1)['level'],1)
        self.assertIsNone(surface({},True))
        self.assertIsNone(surface(values,None))
        values['battery']=45000
        self.assertGreater(surface(values,True)['mC'],surface(values,False)['mC'])

    def test_locked(self):
        for mutate in [lambda p:p.update(mode='qualification'),lambda p:p['zones']['big'].__setitem__(0,71000),
                       lambda p:p['target'].update(cpu_owner='legacy'),lambda p:p['qualification'].update(guard_mC=71000),
                       lambda p:p['return_mC'].update(big=103000),
                       lambda p:p['qualification']['legacy_kHz'][2].__setitem__(0,2802000)]:
            p=deepcopy(CFG)
            mutate(p)
            with self.assertRaises(ValueError):
                header(p)
