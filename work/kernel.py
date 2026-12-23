import difflib,re,os,hashlib
from pathlib import Path
src=Path(os.environ['P'])/'linux-gs101'
pkg=Path('components/pmaports-oriole/device/linux-postmarketos-gs101')
patch=pkg/'0001-immutable-storage.patch'
chunks=[]
def change(name,start,end,edit):
 s=(src/name).read_text()
 i=s.index(start); j=s.index(end,i)
 t=s[:i]+edit+s[j:]
 chunks.extend(difflib.unified_diff(s.splitlines(True),t.splitlines(True),'a/'+name,'b/'+name))
change('drivers/ufs/core/ufs-sysfs.c','/*\n * bBootLunEn is writable','UFS_ATTRIBUTE(current_power_mode','/* Never switch the boot LU via sysfs. */\nUFS_ATTRIBUTE(boot_lun_enabled, _BOOT_LU_EN);\n\n')
change('arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi','\t\t/*\n\t\t * Pack EEPROM (local','\t\t/*\n\t\t * Cells as in Android','\t\tread-only;\n\n')
change('drivers/power/supply/max17042_battery.c','static int gs101_speichern =','/*\n * Local (Pixel 6): on the MAX77759','/* No module parameter: neither bootargs nor runtime can opt in. */\nstatic int gs101_speichern = MAX77759_FG_SPEICHERN_NIE;\n\n')
change('drivers/power/supply/max77759_fg_model.c','/*\n * The only write path to the pack EEPROM:', 'static int m5_speichern_stufe', '''/* The in-memory test double remains usable. No physical writer. */
static int m5_eeprom_schreiben(struct max77759_fg_model *m, u32 adr,
                               const u8 *buf, size_t len)
{
	if (!m->ee_test || !m5_eeprom_schreibbar(adr, len))
		return -EROFS;
	memcpy(m->ee_test + adr, buf, len);
	m->ee_test_n++;
	return 0;
}

''')
patch.write_text(''.join(chunks))
a=pkg/'APKBUILD'
a.write_text(a.read_text().replace('pkgrel=336','pkgrel=337').replace('\t$_config\n','\t$_config\n\t'+patch.name+'\n').replace('sha512sums="\n','sha512sums="\n'+hashlib.sha512(patch.read_bytes()).hexdigest()+'  '+patch.name+'\n'))
dev=pkg.parent/'device-google-oriole'
cmd=dev/'kernel-cmdline.conf'
orig=cmd.read_bytes()
cmd.write_text(cmd.read_text().split('# Battery model')[0].rstrip()+'\n# Battery pack is read-only in DT and the fuel-gauge driver.\n')
a=dev/'APKBUILD'
a.write_text(a.read_text().replace('pkgrel=74','pkgrel=75').replace(hashlib.sha512(orig).hexdigest(),hashlib.sha512(cmd.read_bytes()).hexdigest()))
