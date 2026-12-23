"""Verify only inert payloads, no QEMU, helper executables, key creation or APKs."""
import sys
from .compare import Factory,PARTS,profile
from oriole_android_parts.cli import load,packages
from oriole_android_parts.build import Builder

def check(factory):
    builder=Builder(factory,None)
    for name,m in sorted(packages().items()):
        entries=[e for e in m['entries'] if 'prebuilt' not in e and 'generate' not in e]
        builder.package(dict(m,entries=entries))
        print(name,len(entries),'verified entries',len(m['entries'])-len(entries),'excluded')
if __name__=='__main__':
    f=Factory(sys.argv[1],load('factory.json'))
    try:
        check(f)
    finally:
        f.close()
