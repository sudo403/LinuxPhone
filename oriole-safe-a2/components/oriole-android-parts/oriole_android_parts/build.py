# SPDX-License-Identifier: GPL-3.0-or-later
"""Assemble the file trees of the packages from manifest/packages/*.json.

Entry kinds (one key besides "path", "mode" and "sha256" says what the entry is):
  copy      "<source>:<path>"   file from the factory image
  slice     "<source>:<path>"   bytes [offset, offset + length) of a file from the factory image
  tree      "<source>:<dir>"    a whole directory from the factory image ("files" = count, "sha256" over
                                "<relative path> <sha256>" lines)
  edit      "<source>:<path>"   file from the image with regular expression replacements ("replace"); every
                                expression must match exactly once
  props     "<source>:<path>"   lines matching "keep", followed by the lines of "append"
  text      "..."               literal contents
  file      "<name>"            a file from this repository's data/ directory
  phone     "<name>"            one of our on-phone programs or units from oriole_android_parts/phone/
  prebuilt  "<name>"            one of our programs from the --prebuilt directory (manifest/prebuilt.json)
  generate  "voice" | "hdrnet" | "tuning"   produced from image files ("args" as needed)
  link      "<target>"          symbolic link
  dir       true                (empty) directory
  links     "<list>"            one link per name in data/<list>, inside "path", all pointing to "target"
"""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

from . import hdrnet
from .tuning import Tuning

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, 'data')
PHONE = os.path.join(HERE, 'oriole_android_parts', 'phone')


class BuildError(Exception):
    pass


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def tree_hash(files):
    """files: {relative path: bytes}"""
    return sha256(''.join('%s %s\n' % (p, sha256(files[p])) for p in sorted(files)).encode())


class Builder:
    def __init__(self, factory, prebuilt, log=print, warn=print):
        """prebuilt: object with get(name) -> bytes and check(name, data) -> None or a warning text."""
        self.f, self.prebuilt, self.log, self.warn = factory, prebuilt, log, warn
        self.tuning = Tuning(factory, log)
        self._voice = None

    # --- generators -----------------------------------------------------------------------------------------------

    def voice(self, manifest, entries, device, rate):
        """Voice tuning of one device and bandwidth: our fvsam runs Google's parser under qemu-aarch64."""
        if self._voice is None:
            self._voice = self._run_voice(manifest, entries)
        try:
            return self._voice[(device, rate)]
        except KeyError:
            raise BuildError('voice tuning %d-%d not generated' % (device, rate)) from None

    def _run_voice(self, manifest, entries):
        cfg = manifest['voice']
        wanted = sorted({tuple(e['args']) for e in manifest['entries'] if e.get('generate') == 'voice'})
        qemu = shutil.which('qemu-aarch64') or shutil.which('qemu-aarch64-static')
        if not qemu:
            raise BuildError('qemu-aarch64 (user mode) is needed for the voice tuning files')
        self.log('generating %d voice tuning files with %s ...' % (len(wanted), os.path.basename(qemu)))
        prefix = cfg['root'] + '/'
        with tempfile.TemporaryDirectory(prefix='oriole-voice-') as root:
            files = {p[len(prefix):]: e[2] for p, e in entries.items() if p.startswith(prefix) and e[0] == 'file'}
            for rel, ref in cfg['add'].items():
                files[rel] = self.f.read(ref)
            files[cfg['program']] = self.prebuilt.get(cfg['program'])
            problem = self.prebuilt.check(cfg['program'], files[cfg['program']])
            if problem:
                self.warn(problem)
            for rel, data in files.items():
                dst = os.path.join(root, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, 'wb') as out:
                    out.write(data)
                os.chmod(dst, 0o755)
            out = {}
            for device, rate in wanted:
                r = subprocess.run([qemu, '-L', root, '-E', 'LD_LIBRARY_PATH=/system/lib64:/vendor/lib64',
                                    os.path.join(root, cfg['program']), str(device), str(rate)],
                                   capture_output=True)
                if r.returncode or not r.stdout:
                    raise BuildError('fvsam %d %d failed: %s' % (device, rate, r.stderr.decode(errors='replace')))
                out[(device, rate)] = r.stdout
        return out

    # --- one package ----------------------------------------------------------------------------------------------

    def package(self, manifest):
        """entries dict: path -> ('dir', mode) | ('file', mode, bytes) | ('link', target)"""
        entries = {}
        later = []      # generators that need other entries of the package first

        def put(path, value):
            if path in entries:
                raise BuildError('%s: duplicate entry %s' % (manifest['name'], path))
            entries[path] = value

        for e in manifest['entries']:
            path = e['path']
            mode = int(e.get('mode', '644'), 8)
            if 'link' in e:
                put(path, ('link', e['link']))
                continue
            if 'dir' in e:
                put(path, ('dir', 0o755))
                continue
            if 'links' in e:
                with open(os.path.join(DATA, e['links'])) as f:
                    for name in f.read().split():
                        put(path + '/' + name, ('link', e['target']))
                continue
            if 'tree' in e:
                self._tree(e, put)
                continue
            if e.get('generate') == 'voice':
                later.append(e)
                continue
            put(path, ('file', mode, self._contents(e, path)))
        for e in later:
            put(e['path'], ('file', int(e['mode'], 8), self._checked(e, self.voice(manifest, entries, *e['args']))))
        # every parent directory, like a file system
        for path in list(entries):
            parts = path.split('/')
            for k in range(1, len(parts)):
                parent = '/'.join(parts[:k])
                if parent not in entries:
                    entries[parent] = ('dir', 0o755)
                elif entries[parent][0] != 'dir':
                    raise BuildError('%s: %s is not a directory' % (manifest['name'], parent))
        return entries

    def _checked(self, e, data):
        if e.get('sha256') and sha256(data) != e['sha256']:
            raise BuildError('%s: sha256 %s, expected %s' % (e['path'], sha256(data), e['sha256']))
        return data

    def _contents(self, e, path):
        if 'copy' in e:
            return self._checked(e, self.f.read(e['copy']))
        if 'slice' in e:
            return self._checked(e, self.f.read(e['slice'])[e['offset']:e['offset'] + e['length']])
        if 'edit' in e:
            data = self.f.read(e['edit'])
            for pattern, repl in e['replace']:
                data, n = re.subn(pattern.encode(), lambda m: repl.encode(), data)
                if n != 1:
                    raise BuildError('%s: "%s" matched %d times' % (path, pattern, n))
            return self._checked(e, data)
        if 'props' in e:
            lines = self.f.read(e['props']).split(b'\n')
            if lines and lines[-1] == b'':
                lines.pop()
            keep = re.compile(e['keep'].encode())
            out = [ln for ln in lines if keep.search(ln)] + [a.encode() for a in e['append']]
            return self._checked(e, b''.join(ln + b'\n' for ln in out))
        if 'text' in e:
            return self._checked(e, e['text'].encode())
        if 'file' in e:
            with open(os.path.join(DATA, e['file']), 'rb') as f:
                return self._checked(e, f.read())
        if 'phone' in e:
            with open(os.path.join(PHONE, e['phone']), 'rb') as f:
                return self._checked(e, f.read())
        if 'prebuilt' in e:
            data = self.prebuilt.get(e['prebuilt'])
            problem = self.prebuilt.check(e['prebuilt'], data)
            if problem:
                self.warn(problem)
            return data
        if e.get('generate') == 'hdrnet':
            self.log('generating the HDRnet weights ...')
            return self._checked(e, hdrnet.hdrw(self.f.read(e.get('from', 'camera:/lib64/libgoog_catpipe.so'))))
        if e.get('generate') == 'tuning':
            return self._checked(e, self.tuning.yaml(e['args'][0]))
        raise BuildError('%s: unknown entry kind' % path)

    def _tree(self, e, put):
        files = {}
        for rel, kind, data in self.f.tree(e['tree']):
            p = e['path'] + '/' + rel
            if kind == 'dir':
                put(p, ('dir', 0o755))
            elif kind == 'link':
                put(p, ('link', data))
            else:
                files[rel] = data
                put(p, ('file', int(e.get('mode', '644'), 8), data))
        if len(files) != e['files'] or tree_hash(files) != e['sha256']:
            raise BuildError('%s: %d files, tree hash %s; expected %d, %s'
                             % (e['path'], len(files), tree_hash(files), e['files'], e['sha256']))
