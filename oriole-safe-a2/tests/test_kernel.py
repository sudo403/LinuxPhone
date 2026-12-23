import tempfile, unittest, subprocess, hashlib, shutil, os
from pathlib import Path

PKG=Path('components/pmaports-oriole/device/linux-postmarketos-gs101')
class Kernel(unittest.TestCase):
    def test_real_patch(self):
        base=Path(os.environ.get('ORIOLE_INPUTS',Path.home()/'Apps/LinuxPhone'))/'linux-gs101'
        patch=PKG/'0001-immutable-storage.patch'
        self.assertIn(hashlib.sha512(patch.read_bytes()).hexdigest()+'  '+patch.name,(PKG/'APKBUILD').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            files=[Path(l[6:]) for l in patch.read_text().splitlines() if l.startswith('--- a/')]
            self.assertEqual(len(files),5)
            for p in files:
                (tmp/p).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(base/p,tmp/p)
            subprocess.run(['git','apply','--whitespace=error',patch.resolve()],cwd=tmp,check=True)
            ufs,dt,driver,model,at24=[(tmp/p).read_text() for p in files]
            self.assertNotIn('boot_lun_enabled_store',ufs)
            self.assertIn('UFS_ATTRIBUTE(boot_lun_enabled, _BOOT_LU_EN)',ufs)
            self.assertIn('read-only;',dt.split('eeprom@50')[1].split('nvmem-layout')[0])
            self.assertNotIn('module_param(gs101_speichern',driver)
            self.assertIn('writable ? at24_write : NULL',at24)
            self.assertNotIn('nvmem_device_write(',model)
            self.assertIn('return -EROFS;',model)
            self.assertNotIn('gs101_speichern=',(PKG.parent/'device-google-oriole/kernel-cmdline.conf').read_text())
    def test_sensing(self):
        base=Path(os.environ.get('ORIOLE_INPUTS',Path.home()/'Apps/LinuxPhone'))/'linux-gs101'
        patch=PKG/'0002-touch-sensing-only.patch'
        self.assertIn(hashlib.sha512(patch.read_bytes()).hexdigest()+'  '+patch.name,(PKG/'APKBUILD').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            files=[Path(l[6:]) for l in patch.read_text().splitlines() if l.startswith('--- a/')]
            for p in files:
                (tmp/p).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(base/p,tmp/p)
            subprocess.run(['git','apply','--whitespace=error',patch.resolve()],cwd=tmp,check=True)
            header,driver=[(tmp/p).read_text() for p in files]
            self.assertNotIn('#define FTS_FW_UPDATE',header)
            probe=driver.split('static int fts_probe(')[-1].split('Probe Finished!')[0]
            self.assertIn('fts_init_sensing(info)',probe)
            for bad in ['fts_fw_update','proc_create','fts_proc_init','fts_get_lockdown_info','sysfs_create_group','fwu_work']:
                self.assertNotIn(bad,probe)

    def test_regulator_state(self):
        base=Path(os.environ.get('ORIOLE_INPUTS',Path.home()/'Apps/LinuxPhone'))/'linux-gs101'
        patch=PKG/'0003-guard-resume-state.patch'
        self.assertIn(hashlib.sha512(patch.read_bytes()).hexdigest()+'  '+patch.name,(PKG/'APKBUILD').read_text())
        with tempfile.TemporaryDirectory() as t:
            p=Path('drivers/regulator/core.c')
            (t/p).parent.mkdir(parents=True)
            shutil.copyfile(base/p,t/p)
            subprocess.run(['git','apply','--whitespace=error',patch.resolve()],cwd=t,check=True)
            s=(t/p).read_text()
            self.assertIn('regulator_late_cleanup);\n#ifdef CONFIG_SUSPEND\n\tregulator_cleanup_done = true;\n#endif',s)

    def test_no_ufs_probe(self):
        patch=PKG/'0004-oriole-lab-no-ufs.patch'
        self.assertIn(hashlib.sha512(patch.read_bytes()).hexdigest()+'  '+patch.name,(PKG/'APKBUILD').read_text())
        for node in ('ufs_0','ufs_0_phy','ufs_0_fixed_vcc_reg'):
            self.assertIn('+&'+node+' {\n+\tstatus = "disabled";',patch.read_text())

    def test_optional_pm(self):
        for number in ('0005','0006'):
            p=next(PKG.glob(number+'-*.patch'))
            self.assertIn(hashlib.sha512(p.read_bytes()).hexdigest()+'  '+p.name,(PKG/'APKBUILD').read_text())
        self.assertIn('+#ifdef CONFIG_PM_SLEEP',p.read_text())
        self.assertIn('+#endif /* CONFIG_PM_SLEEP */',p.read_text())
