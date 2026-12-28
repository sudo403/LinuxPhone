"""Review the synthetic 720x1600 fixture only. Never reads fields or credentials."""
import hashlib
import json
from pathlib import Path
from PIL import Image

here=Path(__file__).resolve().parent
folder=here.parents[2]/'bt52/swipe'
image=here.parents[2]/'nura.sqfs'
expected='3430e9d5353727f59b465443e47f880e1563b9e6057b302e89802104a1448718'


def sha(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError('regular file expected')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def layout(frame):
    # Test the white glyphs of the clock and arrow versus the normal labels of
    # the numeric keypad. No OCR, no reading of a credential, no real session.
    if frame.size != (720,1600) or frame.mode != 'RGB':
        raise ValueError('unexpected test resolution')
    pixels=frame.load()
    def white(x0,y0,x1,y1):
        return sum(min(pixels[x,y])>246 for y in range(y0,y1) for x in range(x0,x1))
    arrow=white(280,1420,420,1488)
    clock=white(120,660,600,812)
    labels=white(120,990,600,1070)
    zero=white(330,1150,390,1240)
    if arrow>260 and clock>4800 and labels<100 and zero<100:
        return 'locked'
    if arrow<100 and labels>1400 and zero>420 and clock<3800:
        return 'keypad'
    return 'unknown'


def guest_checks(log):
    markers=['SWP52_ELF','SWP52_REQUIRED','SWP52_PHOC','SWP52_TOUCH','SWP52_READY']
    if not all(marker in log.splitlines() for marker in markers) or 'SWP52_FAIL' in log:
        raise ValueError('incomplete guest evidence')
    return {'candidate_checksums_on_guest':True,'require_unlock':True,'phoc_and_phosh_running':True,
            'virtio_multitouch':True,'logind_locked_hint_observed':'SWP52_LOCKED' in log,
            'osk_start_timeout_observed':"mobi.phosh.OSK.service: Failed with result 'timeout'" in log,
            'osk_started':'Started Squeekboard' in log}


def summary(evidence):
    release=sha(image)
    if release!=expected:
        raise ValueError('lower image changed')
    record=json.loads((folder/'summary.json').read_text())
    shell=sha(folder/'phosh')
    library=sha(folder/'libphosh-0.45.so.0')
    if shell!=record['shell']['test_sha256'] or library!=record['library']['test_sha256']:
        raise ValueError('ELF hashes')
    frames={}
    for tag in ['locked','gesture','keypad','after','idle']:
        frame=folder/(tag+'.png')
        with Image.open(frame) as im:
            frames[tag]={'sha256':sha(frame),'layout':layout(im)}
    if (frames['locked']['layout']!='locked' or frames['idle']['layout']!='locked' or
            not any(frames[key]['layout']=='keypad' for key in ('gesture','keypad','after'))):
        raise ValueError('expected a locked screen, a keypad and a locked screen')
    report=dict(scope='isolated Phoc ARM64 QEMU synthetic touch',vcpu=2,ram_mib=2200,
                shell_sha256=shell,library_sha256=library,lower_sha256=release,
                resolution=[720,1600],gesture_start=[216,560],gesture_finish=[216,406],
                updates=12,frames=frames,guest=evidence,
                credential_input=False,pam_acceptance_tested=False,pam_rejection_tested=False,
                phone_tested=False,installed_in_release=False)
    return report


def save(evidence):
    report=summary(evidence)
    (folder/'phoc.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS full Phoc, locked -> keypad -> locked, no credential input')


if __name__=='__main__':
    original=json.loads((folder/'phoc.json').read_text())
    if summary(original['guest'])!=original:
        raise ValueError('fixture mismatch')
    print('PASS saved screenshot layouts and hashes match local candidate and lower')
