"""Run one virtual machine at a time. No writes to input release files."""
from pathlib import Path
import argparse
import tempfile
import json
import os
import encrypted
from run import CURRENT, PLAN, FULL_PLAN, run, boot, provision, require

P=Path(__file__).resolve().parents[5]
LAB=P/'work/ni052/ufslab'


def test(suite):
    with tempfile.TemporaryDirectory(dir=LAB) as directory:
        tmp=Path(directory)
        if suite=='encrypted':
            encrypted.main(P,tmp,False)
            result=json.loads(next(tmp.glob('encrypted-vm-*/result.json')).read_text())
            require(result['base']==CURRENT,'encrypted source')
        else:
            full=suite=='full'
            result=provision(P,tmp,full=full)
            require(result['input']==CURRENT,'stale system')
            plan=FULL_PLAN if full else PLAN
            for i,scenario in enumerate(plan,1):
                record=boot(P,tmp,i,scenario,result['initramfs'])
                result['boots'].append(record)
                print(suite,i,record,flush=True)
            run('e2fsck','-fn',tmp/'disk.img')
            result.update(passed=True,e2fsck='clean')
        path=LAB/(suite+'.json')
        path.with_suffix('.tmp').write_text(json.dumps(result,indent=2)+'\n')
        path.with_suffix('.tmp').replace(path)


if __name__=='__main__':
    os.umask(0o077)
    LAB.mkdir(exist_ok=True)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('suite',choices=('full','generations','encrypted'),nargs='+')
    for suite in cli.parse_args().suite:
        test(suite)
