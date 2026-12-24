import io
import json
from pathlib import Path
import tempfile
import zlib
from contextlib import redirect_stdout
from unittest import TestCase
from lab.display import usb_summary as u
from safe.first_probe import files, ROOT, Stop

class Handoff(TestCase):
    def test_pins(self):
        a,b=[json.loads((ROOT/'lab/display'/f).read_text()) for f in ('images.json','images-a2.json')]
        self.assertEqual(set(a),set(b))
        self.assertEqual([k for k in a if a[k]!=b[k]],['boot.img'])
        self.assertEqual(b['boot.img'][1],67108864)
        for other in ('second','display_usb','avb_probe','timer'):
            with self.assertRaisesRegex(Stop,'ambiguous kit'):
                files(ROOT,display_fix=True,**{other:7 if other=='timer' else True})

    def test_preview(self):
        data=b'f0'*9000
        crc=zlib.crc32(data)
        rows=[f'ORIOLE PREVIEW seq=11 part={i} crc32={crc:08x} data='.encode()+data[1800*i:1800*(i+1)]+b'\n' for i in reversed(range(10))]
        good=b''.join(rows)
        seq,pgm=u.preview_image(good+rows[0])
        self.assertEqual(seq,11)
        self.assertEqual(pgm,b'P5\n180 400\n255\n'+(b'\xff'*4+b'\0'*4)*9000)
        for bad in (good[:-9],good.replace(b'f0',b'ff',1),good+rows[0].replace(b'f0',b'ff',1),good.replace(b'11 ',b'12 ',1)):
            self.assertIsNone(u.preview_image(bad))

    def test_display_stages(self):
        heartbeat=('ORIOLE HEARTBEAT 01234567-1234-4567-89ab-001122334455 1\n'
                   'NURA ND45-A2 PID=1 beat=1 uptime_ms=3 remaining_ms=44999 screen=2 usb=2222222220 dead=000 kmsg=0\n')
        with tempfile.TemporaryDirectory() as d:
            log=Path(d)/'events.jsonl'
            log.write_text(json.dumps({'source':'phone','text':heartbeat+'ORIOLE RENDER seq=3 driver=1 minor=0 crc32=1234abcd\n'}))
            summary=io.StringIO()
            with redirect_stdout(summary):
                u.display(log,b'NURA-DISPLAY DSIM_PROBE\nNURA-DISPLAY FIRST_COMMIT rc=-5\n',Path(d))
            for stage in ('SIMPLEDRM_ACTIVE observed','DSIM_PROBE observed','FIRST_COMMIT unknown',
                          'FIRST_FRAME_DONE unknown','GS101_DRM_ACTIVE unknown'):
                self.assertIn(stage,summary.getvalue())
