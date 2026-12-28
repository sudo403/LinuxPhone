#!/usr/bin/env python3
"""Сводка графики из существующего phone-kmsg или журнала виртуальной машины."""
import json
from pathlib import Path
import re
import sys

APPS = ('gnome-control-center', 'gnome-system-monitor', 'phosh-mobile-settings',
        'nautilus', 'loupe')
LIBS = ('libEGL.so.1', 'libGLESv2.so.2', 'libGL.so.1', 'libgbm.so.1', 'dri_gbm.so',
        'libepoxy.so.0', 'libgallium-26.3.2.so', 'libnura050-26.3.2.so')
RENDERERS = ('GskCairoRenderer', 'GskGLRenderer', 'GskVulkanRenderer', 'GskNglRenderer')
STEPS = ('open-render', 'gbm', 'connect-wayland', 'registry', 'initialize', 'bind',
         'gles3', 'renderer', 'fbo', 'readback', 'gtk-config', 'gtk-no-rgba8')


def classify(text):
    if 'Mali-G78' in text and 'Panfrost' in text:
        return 'Panfrost Mali-G78'
    for name in ('softpipe', 'llvmpipe'):
        if name in text:
            return name
    return 'unknown'


def extract(lines):
    result = dict(apps=[], probes=[], fallbacks=[])
    active = {}
    sent = set()
    for line in lines:
        line = re.sub(r'\x1b\[[;0-9]*m', '', line[:2048]).strip()
        m = re.search(r'NI(?:044|050) (app|probe|fallback) (.+)', line)
        if not m or m[0] in sent:
            continue
        kind, value = m.groups()
        if kind == 'probe':
            failure = re.fullmatch(r'failed step=([a-z0-9-]+) code=(0x[a-f0-9]{1,8})', value)
            if failure and failure[1] in STEPS:
                result['probes'].append(dict(step=failure[1], code=failure[2]))
                sent.add(m[0])
            rendered = re.fullmatch(r'platform=(wayland|gbm|surfaceless) render_access=([01]) dmabuf_v=(\d{1,3})(?: gtk_rgba8=(-?\d{1,4}))? EGL=.{1,48} GL=.{1,80} renderer=(.{1,96}) readback=1 match=([01])', value)
            if rendered:
                result['probes'].append(dict(platform=rendered[1], render_access=bool(int(rendered[2])),
                    dmabuf_version=int(rendered[3]), gtk_rgba8=int(rendered[4]) if rendered[4] else None,
                    renderer=classify(rendered[5]), readback=True,
                    expected_renderer=bool(int(rendered[6]))))
                sent.add(m[0])
            continue
        if kind == 'fallback':
            f = re.fullmatch(r'app=([a-z-]+) probe_rc=(\d{1,3}) renderer=cairo', value)
            if f and f[1] in APPS:
                result['fallbacks'].append(dict(name=f[1], probe_rc=int(f[2]), renderer='cairo'))
                sent.add(m[0])
            continue
        row = re.fullmatch(r'pid=(\d{1,8}) (.*)', value)
        if not row:
            continue
        pid, fields = row.groups()
        info = re.fullmatch(r'name=([a-z-]+) GSK=(\w+) display=(\w+) mapped_ms=(\d{1,8}) software_env=([01])', fields)
        if info and info[1] in APPS:
            app = dict(name=info[1], gsk=info[2] if info[2] in RENDERERS else 'unknown',
                       backend='Wayland' if info[3]=='GdkWaylandDisplay' else 'unknown',
                       mapped_ms=int(info[4]), software_env=bool(int(info[5])),
                       gl_renderer='unobserved', libraries={})
            active[pid] = app
            result['apps'].append(app)
        elif pid not in active:
            continue
        else:
            app = active[pid]
            if r := re.search(r' GL_RENDERER=(.{1,100}) GL_VERSION=(.{1,80})$', fields):
                app['gl_renderer'] = classify(r[1])
                if mesa := re.search(r'\bMesa (\d{1,2}\.\d{1,2}\.\d{1,2})\b', r[2]):
                    app['mesa'] = mesa[1]
            elif lib := re.fullmatch(r'library=([\w.-]+) origin=(client|system|phoc|other)', fields):
                if lib[1] in LIBS:
                    app['libraries'][lib[1]] = lib[2]
            else:
                for k,v in re.findall(r'\b(render_fds|dmabuf_fds|wall_ms|cpu_us|paints|preparation_us_p50|preparation_us_p95)=(-?\d{1,16})\b',fields):
                    app[k] = int(v) if int(v)>=0 else None
        sent.add(m[0])
    return result


if __name__ == '__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Нужен путь к журналу одного запуска')
    with Path(sys.argv[1]).open(errors='replace') as f:
        print(json.dumps(extract(f), indent=2, ensure_ascii=False))
