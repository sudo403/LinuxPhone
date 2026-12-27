import unittest
from copy import deepcopy
from .policy import CFG, header, surface, validate_dt, validate_config
import os
from pathlib import Path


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
        for mutate in [lambda p:p['desktop'].update(big=[70000,95000,96000]),
                       lambda p:p['desktop'].update(g3d=[70000,75000,78000]),
                       lambda p:p['desktop'].update(mid=[70000,75000,80000]),
                       lambda p:p['units'].update(temperature='C'),
                       lambda p:p['writers']['cpu'].append('worker'),
                       lambda p:p['writers'].update(gpu=[]),
                       lambda p:p.update(sensor_failure='ignore'),
                       lambda p:p.update(mode='qualification'),lambda p:p['a2']['big'].__setitem__(0,71000),
                       lambda p:p['target'].update(cpu_owner='legacy'),lambda p:p['qualification'].update(guard_mC=71000),
                       lambda p:p['return_mC'].update(big=103000),
                       lambda p:p['qualification']['legacy_kHz'][2].__setitem__(0,2802000)]:
            p=deepcopy(CFG)
            mutate(p)
            with self.assertRaises(ValueError):
                header(p)

    @unittest.skipUnless(os.getenv('NI041_DTS'),'requires compiled tree')
    def test_compiled_bindings(self):
        dts=Path(os.environ['NI041_DTS']).read_text()
        config=Path(os.environ['NI041_CONFIG']).read_text()
        validate_dt(dts)
        validate_config(config)
        for key in ['GS101_ACPM_TMU','CPU_FREQ_THERMAL','DEVFREQ_THERMAL','CHARGER_MAX77759']:
            with self.assertRaises(ValueError):
                validate_config(config.replace('CONFIG_'+key+'=y',''))
        for defect in ['cooling-device = <0x24','trip = <0x1e','google,chg-temp-limits','g3d-thermal','alert2']:
            with self.assertRaises(ValueError):
                validate_dt(dts.replace(defect,'absent',1))
