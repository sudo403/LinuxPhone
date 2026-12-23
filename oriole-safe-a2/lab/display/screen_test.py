"""Run on laptop, with the destination kit directory as argument."""
from pathlib import Path
import subprocess as sp, tempfile, sys, os
from PIL import Image
kit = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as t:
    binary = Path(t)/'test'
    sp.run(['clang','-std=gnu11','-D_GNU_SOURCE','-Wall','-Wextra','-Werror','-O2',
            '-fno-omit-frame-pointer','-fsanitize=address,undefined','-fno-sanitize-recover=all',
            str(Path(__file__).with_name('screen_test.c')),'-o',str(binary)],check=True)
    with (kit/'checks/screen-test.log').open('wb') as log:
        raw=sp.check_output([str(binary)],stderr=log,env=dict(os.environ,ASAN_OPTIONS="detect_leaks=0"))
    assert len(raw)==1080*2400*4
    Image.frombytes('RGBA',(1080,2400),raw,'raw','BGRA').convert('RGB').save(kit/'PREVIEW.png')
    sp.run(['clang','-std=gnu11','-D_GNU_SOURCE','-Wall','-Wextra','-Werror','-O2',
            '-fno-omit-frame-pointer','-fsanitize=address,undefined','-fno-sanitize-recover=all',
            str(Path(__file__).with_name('screen_handoff.c')),'-o',str(binary)],check=True)
    with (kit/'checks/screen-test.log').open('ab') as log:
        sp.run([str(binary)],stdout=log,stderr=log,check=True,env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0'))
