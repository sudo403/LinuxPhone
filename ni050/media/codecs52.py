"""Synthetic, silent FFmpeg fixtures; no network, no host video devices."""
from pathlib import Path
import hashlib, json, os, subprocess as sp, sys
project=Path(__file__).resolve().parents[5]
work=project/'work/ni052'
host=project/'work/ni02/mesa/host/usr'
directory=work/'video52'
directory.mkdir(exist_ok=True)
root=Path((work/'tree').read_text().strip())/'root'
assert str(root).startswith('/dev/shm/ni052-user.') and (root/'usr/bin/ffmpeg').is_file()


def arm(*opts):
    cmd=['bwrap','--unshare-all','--die-with-parent','--clearenv','--ro-bind',root,'/',
         '--ro-bind',directory,'/mnt','--tmpfs','/tmp','--proc','/proc','--dev','/dev',
         '--ro-bind','/usr/lib','/tmp/lib','--ro-bind',host/'lib','/tmp/extra',
         '--ro-bind',host/'bin/qemu-aarch64','/tmp/qemu','--setenv','LC_ALL','C',
         '/tmp/lib/ld-linux-x86-64.so.2','--library-path','/tmp/extra:/tmp/lib','/tmp/qemu',
         '/usr/bin/ffmpeg','-hide_banner','-nostdin','-loglevel','error','-threads','1',*opts]
    return sp.check_output(cmd,timeout=150)


def encode(file,settings,size,fps,count):
    if not file.exists():
        sp.run(['ffmpeg','-v','error','-nostdin','-f','lavfi','-i',
                'testsrc2=size='+size+':rate='+str(fps),'-frames:v',str(count),'-an',
                *settings.split(),'-threads','1','-pix_fmt','yuv420p',file],check=True,timeout=180)


def hashes(buf):
    return [row.split(b',')[-1].strip() for row in buf.splitlines() if row and not row.startswith(b'#')]


def verify():
    result={'source':'FFmpeg testsrc2 synthetic, no audio','hardware':False,
            'executable_sha256':hashlib.sha256((root/'usr/bin/ffmpeg').read_bytes()).hexdigest(),
            'arm64_version':arm('-version').decode().splitlines()[0],
            'arm64_hwaccels':arm('-hwaccels').decode().splitlines()[1:],'streams':[]}
    for name,settings in [('h264','-c:v libx264 -preset ultrafast'),
            ('hevc','-c:v libx265 -preset ultrafast -x265-params pools=none:log-level=error'),
            ('vp9','-c:v libvpx-vp9 -deadline realtime -cpu-used 8'),
            ('av1','-c:v libaom-av1 -cpu-used 8 -usage realtime')]:
        for size,fps in [('1280x720',30),('1920x1080',30),('1920x1080',60)]:
            file=directory/f'{name}-{size}-{fps}.mkv'
            encode(file,settings,size,fps,4)
            options=['-f','framemd5','-']
            ref=hashes(sp.check_output(['ffmpeg','-v','error','-threads','1','-i',file,*options]))
            actual=hashes(arm('-hwaccel','none','-i','/mnt/'+file.name,*options))
            assert actual==ref and len(actual)==4, file
            result['streams'].append(dict(file=file.name,frames=4,fps=fps,size=size,
                digest=hashlib.sha256(file.read_bytes()).hexdigest(),match=True))
            print(file.name,'PASS',flush=True)
    (directory/'decode.json').write_text(json.dumps(result,indent=2)+'\n')
    for size,fps in [('1280x720',30),('1920x1080',30),('1920x1080',60)]:
        encode(directory/f'test-{size}-{fps}.mp4','-c:v libx264 -preset ultrafast -crf 30 -movflags +faststart',size,fps,5*fps)


if __name__=='__main__':verify()
