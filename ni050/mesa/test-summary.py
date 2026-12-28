import json
from summary import extract

lines = [
    '12,10,123,-;[91919]: NI044 app pid=91919 name=nautilus GSK=GskGLRenderer display=GdkWaylandDisplay mapped_ms=13 software_env=0',
    'NI050 app pid=91919 library=libnura050-26.3.2.so origin=client',
    'NI044 app pid=91919 EGL_VENDOR=Mesa Project EGL_VERSION=1.5 GL_VENDOR=Mesa GL_RENDERER=Mali-G78 MC20 (Panfrost) GL_VERSION=OpenGL ES 3.1 Mesa 26.3.2',
    'NI050 app pid=91919 wall_ms=776 cpu_us=5300 paints=0 preparation_us_p50=-1 preparation_us_p95=-1',
    'NI050 probe failed step=initialize code=0x3001',
    'NI050 fallback app=nautilus probe_rc=2 renderer=cairo',
    'NI050 app pid=91919 library=libOther.so origin=other',
    'NI044 app pid=121 name=other GSK=unknown display=unknown mapped_ms=73 software_env=0',
    'NI050 app pid=121 library=libEGL.so.1 origin=client',
    'NI050 probe platform=wayland render_access=1 dmabuf_v=0 EGL=Mesa Project GL=OpenGL ES 3.1 Mesa 26.3.2 renderer=softpipe readback=1 match=0',
]
report = extract(lines + lines)
assert len(report['apps']) == 1 and len(report['probes']) == 2
app = report['apps'][0]
assert app['gl_renderer']=='Panfrost Mali-G78' and app['preparation_us_p95'] is None
assert '91919' not in json.dumps(report) and 'libOther' not in json.dumps(report)
assert report['probes'][1]['renderer']=='softpipe' and not report['probes'][1]['expected_renderer']
assert report['fallbacks']==[dict(name='nautilus', probe_rc=2, renderer='cairo')]
print('PASS renderer summary, numeric metrics, deduplication and allowlist')
