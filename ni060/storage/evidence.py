"""Summarize only known test names, counts and outcomes. No guest logs."""
from pathlib import Path
import json
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1]/'ni050/generations'))
from run import require, PLAN, KERNEL, CURRENT

lab, newer, units = map(Path, sys.argv[1:])
baseline, = lab.glob('private-vm-*/summary.json')
encrypted, = lab.glob('encrypted-vm-*/result.json')
old = json.loads(baseline.read_bytes())
luks = json.loads(encrypted.read_bytes())
new = json.loads((newer/'virtual.json').read_bytes())
host = json.loads(units.read_bytes())
require(old['passed'] and not old['full'] and old['input'] == luks['base'] == CURRENT, 'baseline')
require(old['machine']==new['machine']=='virt' and old['arch']=='aarch64', 'machine')
require(old['kernel']==luks['kernel']==new['kernel']==KERNEL, 'virt kernel')
require(old['e2fsck']==luks['e2fsck']=='clean', 'filesystem')
require(tuple(x['scenario'] for x in old['boots'])==PLAN, 'all scenarios')
cuts = []
for index, row in enumerate(old['boots'],1):
    name = row['scenario']
    cut = name.startswith('cut-')
    expected = 'NI051 CUT '+name[4:] if cut else 'NI051 PASS '+name
    require(row['power_cut']==cut and expected in row['signals'], name)
    if cut:
        cuts.append(index)
require(luks['boot']['signals'][-2:] == ['NI051 LUKS2 file read after reopen', 'NI051 PASS encrypted'], 'LUKS')
boots=['install-A','trial-B','stable-B','rollback-A','retry-B','cancel-A']
require([x['testcase'] for x in new['boots']] == boots, 'boot sequence')
require(all(x['filesystem']=='clean' and x['slot']==x['testcase'][-1] for x in new['boots']), 'slot')
require('QEMU panic before /init, spent copy pair, verified A selected' in new['early'], 'early')
require(len(set(host['scenarios']))>=50 and len(host['scenarios'])==host['passed'], 'unit')
print(json.dumps({
    'virtual_kernel_sha256': KERNEL,
    'platform': 'QEMU virt aarch64',
    'baseline': {'input_ni052_sha256': CURRENT, 'mini': True, 'boots': len(PLAN),
                 'cut_boot_numbers': cuts, 'e2fsck': 'clean', 'luks2_reopen': True},
    'installer': {'volume': 'NI060 ext4 + NI052 mini', 'boots': boots,
                  'e2fsck': 'clean', 'separate_pre_init_panic': True, 'host_checks': host['passed']},
    'hardware_tested': False
}, indent=2))
