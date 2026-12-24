"""Apply the pinned diagnostic series plus the NI-02 deltas in bwrap."""
from pathlib import Path
import argparse,os,json,shutil
from safe.build_kernel import check,ROOT
from safe.prepare import configure
from safe.installer import require
parser=argparse.ArgumentParser()
parser.add_argument('--reference-cert',action='store_true',help='use local module signing inputs read-only in a fresh directory')
args=parser.parse_args()
k=Path(os.environ['K'])
profile=ROOT/'profiles/ni02.json'
base=k.parent/'ni02-profile'
config=base/'linux-postmarketos-gs101/config-postmarketos-gs101.aarch64'
config.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
shutil.copyfile(profile,base/'profile.json')
config.write_text(configure(json.loads(profile.read_text())['config']))
check(config,True,k,nd45=True,ni02=True,reference_cert=args.reference_cert)
