from pathlib import Path
import subprocess as sp
import tempfile,os,sys
import acm52

base=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as t:
    parser=Path(t)/'export'
    sp.run(['clang','-O1','-g','-fsanitize=address,undefined','-Wall','-Wextra','-Werror',base/'test-export52.c','-o',parser],check=True)
    for name in ('valid','geometry','primary_header','primary_array','backup_header','backup_array'):
        contents=sp.check_output([parser],input=(Path(sys.argv[1])/(name+'.console')).read_bytes(),
                                 env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0'))
        frame=b'UFS52 BEGIN\n'+contents+b'UFS52 END\n'
        result=acm52.parse(frame,True)
        if name=='valid':
            assert contents.count(b'NI050 PART ')==49 and contents.count(b'NI050 END ')==4
            for bad in [frame[:-5],frame.replace(b'NI050 END 1 10',b'NI050 END 1 9'),
                        frame.replace(b'NI050 PART 0 1 ',b'NI050 PART 0 2 ',1)]:
                try:acm52.parse(bad,True)
                except ValueError:continue
                raise ValueError('corrupt stream accepted')
        else:assert result['state']=='BLOCKED'
        print('PASS',name)
