"""Offline comparison against public Oriole measurements. No MMIO or phone I/O."""
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import tempfile

here=Path(__file__).resolve().parent
root=Path(os.environ['P'])
kernel=root/'linux-gs101'
repo=root/'port'
rev='ff523c1437d8649a3a1feb090233b46a1d229d9b'
patch=here/'0008-nd45-handoff.patch'
names=['regdump-1','regdump-2','dsim-regs-r19','dsim-regs-r20-an','dsim-regs-r20-aus',
       'vorab-5d2/dsim-regs-vor-pd','vorab-5d2/dsim-regs-nach-pd']

def measurement(name):
    ref=rev+':docs/phase5/2026-10-13-'+name+'.txt'
    data=sp.check_output(['git','show',ref],cwd=repo,text=True)
    return {int(a,16):int(b,16) for a,b in re.findall(
        r'^(?:DSIM0|DCPHY)\s+(0x\w+) \+0x\w+ = (0x\w+)',data,re.M)}

with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    for rel in re.findall('^--- a/(.+)$',patch.read_text(),re.M):
        assert rel.startswith('drivers/gpu/drm/') and '..' not in rel
        (d/rel).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(kernel/rel,d/rel)
    sp.run(['git','apply','--whitespace=error',patch],check=True,cwd=d)
    src=d/'drivers/gpu/drm/gs101'
    panel=(src.parent/'panel/panel-samsung-s6e3fc3.c').read_text()
    for forbidden in ('s6e3fc3_lhbm_gamma_','sonne_store','lhbm_store','dev_attr_fwupdate'):
        assert forbidden not in panel
    ds=(src/'gs101_dsim.c').read_text().split('static int nd45_handoff(')[1].split('static int gs101_dsim_probe(')[0]
    assert all(x not in ds for x in ('writel(', 'regmap_update_bits(', 'gs101_dsim_phy_power(', 'DSIM_RXFIFO','DSIM_INTSRC'))
    order=['nd45_supplier','DSIM_VERSION','gs101_dsim_check_boot','regmap_read(dsim->pmu',
           'gs101_phy_accessible','DPHY_PLL_CON','gs101_phy_locked','nd45_handoff(dsim)',
           'GS101_DSIM_ADOPTED','mipi_dsi_host_register']
    assert sorted(map(ds.index,order))==list(map(ds.index,order))
    h=(src/'gs101_hw.h').read_text()
    c=(src/'gs101_hw.c').read_text()
    regs=(kernel/'drivers/gpu/drm/gs101/gs101_regs.h').read_text()
    code='#include <stdint.h>\n#include <stdbool.h>\n#include <stdio.h>\n#include <errno.h>\ntypedef uint32_t u32;\n#define BIT(n) (1u<<(n))\n'
    for label in ('DSIM_CFG_VIDEO_MODE','LINK_STATUS1_CMD_MODE','MIPI_PHY_ISO_BYPASS',
                  'MIPI_PHY_CON_SEL_RESET_DPHY0','MIPI_PHY_CON_M_RESETN_M0','PLL_STAT0_LOCK'):
        code+=re.search(r'^#define\s+'+label+r'\s+BIT\(\d+\)',regs,re.M)[0]+'\n'
    code+=h[h.index('struct gs101_dsim_boot {'):h.index('int gs101_dsim_check_boot')]
    code+=c[c.index('int gs101_dsim_check_boot'):c.index('/* DSIM_PKTHDR')]
    code+='int main(void){const char *why;\n'
    for name in names:
        m=measurement(name)
        vals=[m[0x1c2c0000+k] for k in (0,4,0x64,0x4c,0x20,0x3c,0x74,0x78,0x84,0x88,8,12,24,28)]
        expected=int(name in ('regdump-2','dsim-regs-r19','dsim-regs-r20-an'))
        code+='{struct gs101_dsim_boot b={'+','.join(map(hex,vals))+'};\n'
        code+='int ok=!gs101_dsim_check_boot(&b,&why);\n'
        code+=f'printf("{name} link1=%08x %s\\n",b.link1,ok?"match":why);if(ok!={expected})return 1;\n'
        if expected:
            code+=f'if(!gs101_phy_locked({m[0x1c2e0100]}, {m[0x1c2e0140]}))return 2;\n'
        code+='}\n'
    code+='return 0;}\n'
    (d/'check.c').write_text(code)
    sp.run(['cc','-Wall','-Werror','-std=c11','check.c','-o','check'],check=True,cwd=d)
    sp.run([d/'check'],check=True)
    print('PASS 7 public captures. PMU/SYSREG not inferred from missing data. No panel gamma/HBM stores.')
