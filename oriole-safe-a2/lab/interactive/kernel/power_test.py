"""NI-02. Exercise the compiled observer logic under simulated I/O and audit ARM objects."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile


def need(value, why):
    if not value:
        raise SystemExit(why)


def block(src, start):
    a = src.index(start)
    return src[a:src.index('\n}', a) + 2] + '\n'


def run(src, out):
    d = src / 'drivers/power/supply'
    fg = (d / 'max77759_fg_model.c').read_text()
    gauge = (d / 'max17042_battery.c').read_text()
    msc = (d / 'max77759_msc.c').read_text()
    charger = (d / 'max77759_charger.c').read_text()
    at = (src / 'drivers/nvmem/at24.c').read_text()
    maxq = (src / 'drivers/nvmem/max77759-nvmem.c').read_text()
    cfg = (out / '.config').read_text()
    for sym in ('EEPROM_AT24', 'BATTERY_MAX77759_FG_MODEL', 'NVMEM_MAX77759'):
        need('CONFIG_' + sym + '=y\n' in cfg, sym)
    need(not re.search(r'^CONFIG_(NVMEM_SYSFS|I2C_CHARDEV|KUNIT|SUSPEND|HIBERNATION|PM_SLEEP|.*UFS.*)=[ym]$', cfg, re.M), 'unsafe config')
    need('nvmem_config.reg_write = NULL;' in at and 'nvmem_config.read_only = true;' in at, 'at24')
    need('.read_only = true' in maxq and 'reg_write' not in maxq and 'USER_SPACE_WRITE' not in maxq, 'maxq')
    need('nvmem_device_write' not in fg and 'nvmem_cell_write' not in fg, 'EEPROM writer')
    need('module_param(gs101_' not in gauge and 'module_param(aafv' not in charger, 'runtime override')
    need('if (chip->chip_type == MAXIM_DEVICE_TYPE_MAX77759)\n\t\t\treturn -ENODATA;' in gauge, 'unverified cycles')
    need('if (stufe != MAX77759_FG_MODELL_LESEN || batt_id_zwang != -1)' in fg, 'writable model')
    need('max77759_msc_aafv(&m->p, INT_MAX)' in charger and
         'm->fv_uv = min_t(int, m->fv_uv, NURA_MAX_FV_UV)' in charger and
         '#define NURA_MAX_FV_UV 4360000' in charger, 'ceiling')
    for reg in ('THM2_HW_CTRL', 'WDTEN', 'FCHGTIME', 'USB_TEMP'):
        need(reg not in re.sub(r'/\*.*?\*/', '', charger, flags=re.S), reg)
    for rel in ('drivers/power/supply/max77759_fg_model.o', 'drivers/nvmem/at24.o',
                'drivers/nvmem/max77759-nvmem.o'):
        symbols = subprocess.check_output(['nm', out / rel], text=True)
        need(not re.search(r'\b(nvmem_\w+_write|regmap_\w*write|regmap_update_bits_base|at24_write|max77759_nvmem_reg_write|wakeup_source_register)\b', symbols), rel)
        if 'fg_model' in rel:
            need('nvmem_device_read' in symbols and 'nura_observe' in symbols, rel)
    print('ARM64 config, EEPROM, MaxQ, alert-only model and MSC guards OK')
    code = r'''
#include <assert.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <limits.h>
#define u16 uint16_t
#define u32 uint32_t
#define to_delayed_work(x) (x)
#define container_of(p,t,k) ((t *)(p))
#define guard(m) (void)
#define EPROBE_DEFER 517
#define dev_warn(...)
#define dev_info(...)
#define queue_delayed_work(...) (++requeues)
#define M5_STATUS 0
#define M5_STATUS_POR 2
#define M5_REPSOC 6
#define M5_FULLCAPREP 0x35
#define M5_FULLCAPNOM 0x23
#define M5_CNHS_LEER 0xffff
#define M5_CNHS_UEBERLAUF 0x8000
#define M5_CNHS_UEBERLAUF_ZYKLEN 655
#define DIV_ROUND_CLOSEST(x,b) (((x)+(b)/2)/(b))
#define M5_TALRTTH 2
#define M5_CYCLES 0x17
#define M5_TASKPERIOD 0x3c
#define M5_P_DESIGNCAP 0
#define M5_GMSR_GUELTIG 0
struct work_struct {int dummy;};
struct m5_zelle {int batt_id, version, modell_ok, params_ok, params[1];};
struct max77759_fg_model {
 int chip_status, chip_version, cycles_raw, period, pack_rc, versuche, batt_id,
     zelle, n_zellen, gmsr_valid, lock;
 struct m5_zelle zellen[2];
 int present,overflow,offset,estimate,valid,rep_soc,cap_nom,cap_rep;
 struct {int brid,gmsr;u16 cnhs;} eeprom;
};
static int requeues, ee_rc, fg_rc, gmsr_rc;
#define m5_eeprom_lesen(...) ee_rc
#define m5_gmsr_pruefen(...) gmsr_rc
static int m5_reg(struct max77759_fg_model *m, unsigned reg, u16 *v) {
 if(fg_rc) return fg_rc;
 switch(reg) {
 case 0:*v=0;break;
 case 6:*v=0x60aa;break;
 case 0x35:case 0x23:*v=1714;break;
 case 2:*v=0x0780;break;
 case 0x17:*v=65532;break;
 case 0x3c:*v=0x2d00;break;
 default:assert(0);
 }
 return 0;
}
'''
    for name in ('static int m5_zelle_waehlen(', 'static int m5_version_aus_talrt(',
                 'static const struct m5_zelle *m5_zelle(', 'static int nura_read(',
                 'static int m5_zyklen_ganz(', 'static void nura_cycles(', 'static void nura_observe('):
        code += block(fg, name)
    code += '#include "max77759_msc.h"\n'
    code += block(msc, 'int max77759_msc_aafv(')
    code += 'static int permit(unsigned off,unsigned count){\n' + at[at.index('if (!((off == 0x17'):at.index('if (off + count > at24->byte_len)')] + 'return 0;}\n'
    code += r'''
int main(void) {
 struct max77759_msc_profil p = {
  .aafv_n=16, .aafv_zyklen={200,250,300,350,400,450,500,550,600,650,700,750,800,850,900,950},
  .aafv_mv={0,10,10,20,20,30,30,40,40,50,50,60,60,70,80,90}};
 assert(max77759_msc_aafv(&p,65532)==90000 && max77759_msc_aafv(&p,INT_MAX)==90000);
 for(unsigned i=0;i<1024;i++)for(unsigned j=1;j<=1024;j++)
  assert((!permit(i,j)) == ((i==0x17&&j==1)||(i==0x42&&j==23)||(i==0x5a&&j==2)));
 for(int id=0;id<256;id++)for(int test=0;test<5;test++){
  struct max77759_fg_model m={.zelle=-1,.n_zellen=2,.batt_id=-1,.chip_version=-1,.gmsr_valid=-1,
     .zellen={{2,7,1,1,{0}},{3,7,1,1,{0}}},.eeprom={id,0,0xfffe}};
  ee_rc=test==1?-EIO:test==2?-EPROBE_DEFER:0;
  fg_rc=test==3?-EIO:0;gmsr_rc=test==4;
  requeues=0;
  do nura_observe((struct work_struct *)&m); while(m.pack_rc==0 && requeues<10);
  assert(requeues==(test==2?9:0));
  assert(m.pack_rc==(ee_rc?ee_rc:1));
  assert(m.batt_id==(ee_rc?-1:id));
  assert(m.zelle==((!ee_rc&&(id==2||id==3))?id-2:-1));
  assert(m.gmsr_valid==(m.zelle<0?-1:!gmsr_rc));
  assert(m.cycles_raw==(fg_rc?-1:0xfffc));
  assert(m.chip_version==(fg_rc?-1:7));
  assert(m.estimate==((ee_rc||fg_rc)?-1:1310));
  assert(m.valid==(test==0 && (id==2||id==3)));
  if(m.valid) {
   for(int n=0;n<=65535;n++) {
    m.eeprom.cnhs=n;
    nura_cycles(&m,7);
    assert(m.present==(n!=65535));
    assert(m.overflow==(n==65535?-1:n>>15));
    assert(m.offset==(n==65535?-1:(n>>15)*655));
    assert(m.valid==((n&32767)<=32766));
   }
   m.eeprom.cnhs=0xfffe;
   m.chip_status=2;
   nura_cycles(&m,7);
   assert(!m.valid);
   m.chip_status=0;
   m.cycles_raw=0xffff;
   nura_cycles(&m,7);
   assert(!m.valid && m.estimate==-1);
  }
 }
 return 0;
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / 'power-test'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-I', d, '-x', 'c', '-', '-o', binary],
                       input=code, text=True, check=True)
        subprocess.run([binary], check=True, timeout=10)
    print('Observer C: 1280 mocked pack/gauge cases, 1048576 address-length pairs, two AAFV checks OK')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('linux', type=Path)
    parser.add_argument('objects', type=Path)
    args = parser.parse_args()
    run(args.linux, args.objects)
