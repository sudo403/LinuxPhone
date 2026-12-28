"""Inspect private SquashFS, calibration *format* and routing without an amplifier."""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

project=Path(__file__).resolve().parents[5]
manifest=project/'oriole-android-parts/manifest/packages/firmware-google-oriole-audio.json'


def plausible(cal):
    """Check shape only. No individual phone data, write operation or permission to play."""
    if len(cal) != 48:
        return False
    for resistance,status,check,_,gain,_ in struct.iter_unpack('<6I',cal):
        if not (resistance and status==1 and resistance+status==check and gain<=17):
            return False
    return True


def check(image):
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != '4ec2b8870b3f8668c18b13c18b21ca052bfe39eb5ffa41b124fc870a163f0536':
        raise ValueError('unknown audio manifest')
    entries=json.loads(manifest.read_text())['entries']
    files={e['path']:e['sha256'] for e in entries if 'sha256' in e}
    links={e['path']:e['link'] for e in entries if 'link' in e}
    for target in links.values():
        if not target.startswith('../') or 'usr/lib/firmware/'+target[3:] not in files:
            raise ValueError('unknown DSP tuning')
    host=project/'work/live/hostdb'
    def extract(mode,*names):
        return subprocess.check_output([host/'lib/ld-musl-x86_64.so.1','--library-path',
            f'{host}/usr/lib:{host}/lib',host/'usr/bin/unsquashfs','-p','1',mode,image,*names])
    listing=extract('-ll',*files,*links).decode()
    matched=0
    for path,digest in files.items():
        if re.search(' squashfs-root/'+re.escape(path)+'$',listing,re.M):
            if hashlib.sha256(extract('-cat',path)).hexdigest()!=digest:
                raise ValueError('unqualified firmware')
            matched+=1
    aliases=sum(' squashfs-root/'+k+' -> '+v+'\n' in listing for k,v in links.items())
    return dict(expected_blobs=len(files),matched_blobs=matched,
                expected_links=len(links),matched_links=aliases)


def test():
    left=struct.pack('<6I',1,1,2,0,0,0)
    right=struct.pack('<6I',3,1,4,0,0,0)
    valid=left+right
    assert plausible(valid)
    invalid=[b'',left,valid[:-1],valid+b'\0',bytes(48)]
    for offset in (0,24):
        for i in (0,4,8,16):
            malformed=bytearray(valid)
            malformed[offset+i]=255
            invalid.append(malformed)
    assert not any(map(plausible,invalid))
    return dict(synthetic_valid=1,synthetic_rejected=len(invalid))


if __name__=='__main__':
    result=check(Path(sys.argv[1]))
    result.update(test(),speaker_playback=False,calibration_read=False)
    print(json.dumps(result))
