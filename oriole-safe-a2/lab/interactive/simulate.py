from pathlib import Path
import os
import subprocess as sp, tempfile, sys
from PIL import Image
from prepare import prepare,src
out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    prepare(d)
    sp.run(['clang','-std=gnu11','-O1','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',src,'-I',d,src/'sim.c',src/'power.c',d/'atlas.S','-o',d/'sim'],check=True)
    sp.run([d/'sim'],cwd=d,check=True)
    if os.environ.get('NI_GL_TEST')=='1':
        flags=sp.check_output(['pkg-config','--cflags','--libs','egl','glesv2','gbm','libdrm'],text=True).split()
        sp.run(['clang','-std=gnu11','-O2','-Wall','-Werror','-Wextra','-fsanitize=address,undefined',src/'layers_test.c',*flags,'-lm','-o',d/'layers'],check=True)
        sp.run([d/'layers'],cwd=d,check=True,env={**os.environ,'LIBGL_ALWAYS_SOFTWARE':'1','GALLIUM_DRIVER':'llvmpipe','MESA_SHADER_CACHE_DISABLE':'true'})
    grid=Image.new('RGB',(5*324,4*720),'#293644')
    for i in range(21):
        img=Image.frombytes('RGB',(1080,2400),(d/f'{i:02}.raw').read_bytes(),'raw','BGRX')
        img.save(out/f'{i:02}.png')
        if i>=19:continue
        grid.paste(img.resize((320,711)),((i%5)*324,i//5*720))
    grid.save(out/'overview.png')
