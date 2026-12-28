"""Check effective DT and module ABI, signature and linkage against one build."""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import tempfile

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'oriole-safe-a2/lab/interactive/ni04'))
from layout import offsets,LLVM


def require(cond,what):
    if not cond:
        raise ValueError(what)


def check_dt(dt):
    lib=here.parents[4]/'work/ni0441/linux/scripts/dtc/libfdt'
    with tempfile.TemporaryDirectory() as tmp:
        checker=Path(tmp)/'check'
        sp.run(['gcc','-O2','-Wall','-Werror','-I',lib,here/'radios.c',
                *(lib/(x+'.c') for x in ('fdt','fdt_ro','fdt_rw','fdt_wip')),
                '-o',checker],check=True)
        sp.run([checker,dt],check=True)


def verify(out):
    cmd=(out.with_suffix('.dhd')/'.dhd_linux.o.cmd').read_text()
    require('-DDHD_MODULE_INIT_FORCE_SUCCESS' not in cmd and '-DBCMDHD_MODULAR' in cmd, 'module errno')
    for flag in ('POWERUP_MAX_RETRY=0','GET_CUSTOM_MAC_ENABLE','SUPPORT_MULTIPLE_NVRAM',
                 'SUPPORT_MULTIPLE_CLMBLOB','DHD_LINUX_STD_FW_API'):
        require('-D'+flag in cmd,flag)
    cfg=set((out/'.config').read_text().splitlines())
    for key in ('CFG80211','RFKILL','PCIE_GS101','FW_LOADER','CFG80211_REQUIRE_SIGNED_REGDB',
                'MODULE_SIG_FORCE','MODULE_SIG_SHA512','EXYNOS_IOMMU','BT','BT_LE','BT_BREDR',
                'BT_HIDP','UHID','BT_HCIUART','BT_HCIUART_BCM','BT_HCIUART_SERDEV','BT_BCM'):
        require('CONFIG_'+key+'=y' in cfg,key)
    require(not any('UFS' in k and k.endswith(('=y','=m')) for k in cfg),'UFS')
    dt=out/'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb'
    text=sp.check_output([out/'scripts/dtc/dtc','-qq','-I','dtb','-O','dts',dt],text=True)
    for node,status in [('pcie@11920000','disabled'),('pcie@14520000','okay'),
                        ('ufs@14700000','disabled'),('phy@14704000','disabled')]:
        block=text.split(node+' {',1)[1].split('};',1)[0]
        require('status = "'+status+'";' in block,node)
    require('android,bcmdhd_wlan' in text and 'wl_host_wake' in text,'wake')
    check_dt(dt)
    module,=(out/'install').rglob('bcmdhd4389.ko*')
    plain=(out.with_suffix('.dhd')/'bcmdhd4389.ko').read_bytes()
    b=sp.check_output(['zstd','-dc',module]) if module.suffix=='.zst' else module.read_bytes()
    magic=b'~Module signature appended~\n'
    require(b.startswith(plain) and b.endswith(magic),'module signing')
    trailer=b[:-len(magic)]
    n=struct.unpack('>I',trailer[-4:])[0]
    require(n>0 and len(plain)+n+12==len(trailer),'PKCS7 length')
    with tempfile.TemporaryDirectory() as tmp:
        cert=Path(tmp)/'cert'
        cert.write_bytes(sp.check_output(['openssl','x509','-inform','DER','-in',out/'certs/signing_key.x509']))
        # The leaf is the certificate linked into this kernel, no online PKI.
        sp.run(['openssl','cms','-verify','-binary','-inform','DER','-nointern','-certfile',cert,
                '-CAfile',cert,'-purpose','any','-content',out.with_suffix('.dhd')/'bcmdhd4389.ko',
                '-out','/dev/null'],input=trailer[-12-n:-12],check=True)
    release=(out/'include/config/kernel.release').read_text().strip()
    require(b'vermagic='+release.encode()+b' ' in b,'vermagic')
    refs=sp.check_output([LLVM/'llvm-nm','--undefined-only',out.with_suffix('.dhd')/'bcmdhd4389.ko'],text=True)
    required=set(re.findall(r'^\s*U (\S+)$',refs,re.M))
    exported={l.split()[1]:l.split()[2] for l in (out/'Module.symvers').read_text().splitlines()}
    require(required and not required-set(exported),'unresolved symbols '+str(required-set(exported)))
    require('pcie' in refs and 'cfg80211' in refs,'driver bindings')
    return dict(driver='bcmdhd4389',release=release,sha256=hashlib.sha256(b).hexdigest(),
                signature='PASS',symbols=len(required),providers=sorted({exported[x] for x in required}),
                panfrost=offsets(out),pcie0='disabled',pcie1='okay',pcie1_spi=509,
                bluetooth='serial16 serdev BCM4389',dtb=hashlib.sha256(dt.read_bytes()).hexdigest(),
                dhd_revision='23fc2ef99f47e7a4c0f62a7c404f9fe718f2853b',
                radio='NOT TESTED')


if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1])),indent=2))
