"""Read-only checks of the specific Oriole RAM-only build. No device commands."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess as sp
import sys
import tempfile

from elftools.elf.elffile import ELFFile

F = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(F))
from safe.installer import require, digest
from safe.lab_dt import fdt, validate_dts, IDS
from safe.lab_images import cpio
from safe.prepare import audit_config

P = Path(os.environ.get("ORIOLE_INPUTS", Path.home() / "Apps/LinuxPhone"))
L = P / "linux-gs101"
X = P / "work/display-fix"
K = Path(os.environ.get("K", X / "kbuild"))
V = Path(os.environ.get("V", P / "outputs/oriole-display-fix"))
T = P / "outputs/oriole-pid1-timer7"
PKG = F / "components/pmaports-oriole/device/linux-postmarketos-gs101"
REL = "7.3.10-gs101-a2-diagnostic"


def run(*args, data=None, cwd=None):
    return sp.check_output(args, input=data, cwd=cwd)


def blob(p):
    require(p.is_file() and not p.is_symlink(), str(p))
    return p.read_bytes()


def tree(data):
    fdt(data)
    s = run(K / "scripts/dtc/dtc", "-qqq", "-I", "dtb", "-O", "dts", data=data).decode()
    validate_dts(s)
    require("mode-normal" not in s, "unexpected restart mode")
    return s


def graph(s):
    # Parse the canonical output of our own pinned dtc, with no includes or labels.
    nodes = {}
    path = []
    for line in s.splitlines():
        line = line.strip()
        if line.endswith(" {"):
            path.append(line[:-2].strip('/'))
            node = '/'.join(path)
            require(node not in nodes, "duplicate node")
            nodes[node] = {}
        elif line == "};":
            path.pop()
        elif path and line.endswith(';'):
            key, _, value = line[:-1].partition(' = ')
            nodes['/'.join(path)][key] = value
    require(not path, "tree")
    refs = {v['phandle']: p for p, v in nodes.items() if 'phandle' in v}
    def find(suffix):
        found = [p for p in nodes if p.endswith('/' + suffix)]
        require(len(found) == 1, suffix)
        return found[0]
    def active(n):
        while n:
            require(nodes[n].get('status', '"okay"') in ('"okay"', '"ok"'), 'disabled '+n)
            n = n.rsplit('/', 1)[0]
    def ref(n, key, target):
        require(refs[nodes[n][key]] == target, key+' '+n)
        active(target)
    for name in ('ufs@14700000', 'phy@14704000', 'regulator-1'):
        require(nodes[find(name)]['status'] == '"disabled"', name)
    fb = '/chosen/framebuffer-0'
    splash = find('splash@fac00000')
    panel = find('dsi@1c2c0000/panel@0')
    decon = find('display-controller@1c300000')
    ref(fb, 'memory-region', splash)
    ref(decon, 'memory-region', splash)
    for p in [fb, panel]:
        ref(p, 'vci-supply', find('ldo22m'))
        ref(p, 'vddi-supply', find('bucka'))
    require(nodes[fb]['format'] == '"a8r8g8b8"' and 'no-map' in nodes[splash], 'display')
    w,h,stride = (int(nodes[fb][k][1:-1], 0) for k in ('width','height','stride'))
    require((w,h,stride) == (1080,2400,4320) and int(nodes[splash]['reg'].split()[-1][:-1],0) == h*stride, 'splash')
    ref(find('firmware/power-management'), 'mboxes', find('mailbox@17610000'))
    for key, idx in zip(('vdd-hsi', 'vdd085', 'vdd18', 'vdd30'), range(7,11)):
        ref('/pd-hsi0-supplies', key+'-supply', find(f'ldo{idx}m'))
    wrapper = find('usb@11110000')
    phy = find('phy@11100000')
    core = wrapper+'/usb@0'
    tcpc = find('usb-typec@25')
    require(nodes[core]['dr_mode']=='"otg"' and 'usb-role-switch' in nodes[core]
            and nodes[core]['role-switch-default-mode']=='"peripheral"', 'USB role')
    require(nodes[tcpc+'/connector']['try-power-role']=='"sink"', 'Type-C')
    for p in (phy, core):
        endpoint = p+'/port/endpoint'
        other = refs[nodes[endpoint]['remote-endpoint']]
        require(other.startswith(tcpc+'/connector/'), 'typec peer')
        ref(other, 'remote-endpoint', endpoint)
    selected = [find(n) for n in (
        'clock-controller@17400000','mailbox@17610000','firmware/power-management','pmic-1','pmic-2',
        'clock-controller@1c000000','sysmmu@1c100000','sysmmu@1c110000','sysmmu@1c120000',
        'ldo22m','bucka','buckd','ldo8s','pd-hsi0-supplies','clock-controller@11000000',
        'power-domain@2080','phy@11100000','usb@11110000','usb@11110000/usb@0',
        'usi@10d500c0','i2c@10d50000','usb-typec@25','usb-typec@25/connector','regulator@35',
        'pmic@66','dpp@1c0b0000','dsi@1c2c0000')]
    for p in selected+[panel, decon, splash, fb]:
        active(p)
        v = nodes[p]
        print('node',p,v.get('compatible',v.get('regulator-name','')),v.get('status','enabled by default'))
        for key, value in v.items():
            cells = {'clocks':'#clock-cells','power-domains':'#power-domain-cells',
                     'phys':'#phy-cells','iommus':'#iommu-cells','mboxes':'#mbox-cells',
                     'interrupts-extended':'#interrupt-cells','resets':'#reset-cells'}
            if key in cells or key.endswith(('-supply','-gpios')) or key in ('memory-region','pinctrl-0','pinctrl-1'):
                values = value.strip('<>').split()
                deps = []
                while values:
                    target = refs['<'+values.pop(0)+'>']
                    active(target)
                    k = '#gpio-cells' if key.endswith('-gpios') else cells.get(key)
                    num = int(nodes[target][k][1:-1],0) if k else 0
                    require(len(values) >= num, 'truncated cells')
                    deps.append(target + ('['+','.join(values[:num])+']' if num else ''))
                    del values[:num]
                print(' ',key,*deps)
            elif key in ('interrupts','clock-names','phy-names','dr_mode','role-switch-default-mode','samsung,dtzpc',
                         'data-role','power-role','try-power-role','maximum-speed'):
                print(' ',key,value)
    require(all(not {'resets','iommus'} & nodes[n].keys() for n in (wrapper,core,phy)), 'USB integration changed')
    print('No resets or iommus on DWC3/PHY. Type-C role and orientation links bidirectional.')


def overlays(out):
    dtb = out / "gs101-oriole.dtb"
    dt = blob(dtb)
    require(digest(dt) == '52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8', 'tree pin')
    base = tree(dt)
    graph(base)
    data = blob(out / "ram-overlays.img")
    require(digest(data) == "e13eb549ecc7fabb45853dbcfeeeee121837cd1919a1cd06110032c031439c46", 'overlay pin')
    require(struct.unpack_from('>8I',data)==(0xd7b7ab1e,len(data),32,32,6,32,4096,0),'DT table')
    end = 224
    for i in range(6):
        size, offset, *ids = struct.unpack_from('>8I',data,32+32*i)
        require(ids == IDS[i] and offset == end, 'id')
        end += size
        payload = data[offset:end]
        fdt(payload)
        merged = tree(run(K/'scripts/dtc/fdtoverlay', '-i', dtb, '-o','-','-', data=payload))
        marker = f'oriole-{ids[0]:x}-{ids[1]:x}'
        line = f'\t\toriole,first-boot = "{marker}";\n'
        require(merged.count(line)==1 and merged.replace(line,'')==base, 'unexpected hardware delta')
        print('overlay', i, marker, 'only chosen marker added; hardware graph invariant')
    require(end==len(data), 'trailing data')


def config():
    text = blob(K/'.config').decode()
    audit_config(text, json.loads((F/('profiles/ni02.json' if os.environ.get('NI02')=='1' else 'profiles/diagnostic.json')).read_text())['config'])
    changes = set('EXYNOS_MBOX DRM_GEM_DMA_HELPER DRM_GS101 DRM_PANEL_SAMSUNG_S6E3FC3'.split())
    old = blob(T/'kernel.config').decode()
    require(digest(old.encode())=='a1a6beac2eee979ba6ded6e3a63e2a70747ff45bfda1a57f738d5632788465f9','old config')
    for name in sorted(changes):
        key = f'CONFIG_{name}='
        require(key+'m\n' in old and key+'y\n' in text, name)
        old = old.replace(key+'m\n',key+'y\n')
        print(name,'m -> y')
    if os.environ.get('NI02')=='1':
        require(digest(text.encode())=='cadc92c65f2eec19379a6b1f57ac61a18cf28c99db2075d63868bb458cb83b9e','NI-02 resolved config')
        old=old.replace('CONFIG_NVMEM_SYSFS=y','# CONFIG_NVMEM_SYSFS is not set').replace('# CONFIG_EEPROM_AT24 is not set','CONFIG_EEPROM_AT24=y')
        for opt in ('# CONFIG_GP_PCI1XXXX is not set','CONFIG_EEPROM_AT25=m','# CONFIG_EEPROM_93XX46 is not set','# CONFIG_EEPROM_EE1004 is not set','# CONFIG_EEPROM_M24LR is not set'):
            old=old.replace(opt+'\n','')
    require(old==text, 'other Kconfig difference from timer7')
    require(not re.search(r'^CONFIG_\w*UFS\w*=[ym]$',text,re.M), 'UFS')
    for opt in """MAILBOX EXYNOS_MBOX EXYNOS_ACPM_PROTOCOL EXYNOS_ACPM_CLK MFD_SEC_ACPM
        GPIO_S2MPG11 REGULATOR_S2MPS11 EXYNOS_PMU EXYNOS_PM_DOMAINS EXYNOS_ARM64_COMMON_CLK
        PINCTRL_SAMSUNG EXYNOS_USI I2C_EXYNOS5 MFD_MAX77759 GPIO_MAX77759 CHARGER_MAX77759
        REGULATOR_MAX20339_OTG TYPEC TYPEC_TCPM TYPEC_TCPCI TYPEC_TCPCI_MAXIM USB_ROLE_SWITCH
        PHY_EXYNOS5_USBDRD USB_DWC3 USB_DWC3_DUAL_ROLE USB_DWC3_EXYNOS USB_GADGET CONFIGFS_FS
        USB_CONFIGFS USB_LIBCOMPOSITE USB_CONFIGFS_ACM USB_F_ACM USB_U_SERIAL
        DRM DRM_SIMPLEDRM DRM_FBDEV_EMULATION DRM_CLIENT_DEFAULT_FBDEV DRM_GEM_DMA_HELPER
        FB FB_DEVICE FRAMEBUFFER_CONSOLE VT VT_CONSOLE DEVTMPFS EXYNOS_IOMMU SAMSUNG_IOMMU
        RTC_DRV_S5M GS101_ACPM_TMU DEBUG_FS_ALLOW_NONE MODULE_SIG_FORCE""".split():
        require(f'CONFIG_{opt}=y\n' in text,opt)
    print('Resolved Kconfig OK',digest(text.encode()))


def reproduce_rails():
    """Rebuild the actual regulator object independently with and without 0007."""
    rel = Path('drivers/regulator/s2mps11.c')
    obj = rel.with_suffix('.o')
    cmd = (K/obj.parent/'.s2mps11.o.cmd').read_text().splitlines()[0]
    argv = shlex.split(cmd.split(' := ',1)[1])
    require(argv[0]=='clang' and argv[-3:]==['-o',str(obj),'/linux/'+str(rel)], 'compiler arguments')
    argv[1]='-Wp,-MMD,/tmp/deps'
    argv[-2]='/tmp/test.o'
    patch = PKG/'0007-preserve-ufs-rails.patch'
    require(hashlib.sha512(blob(patch)).hexdigest()+'  '+patch.name in (PKG/'APKBUILD').read_text(), 'APK checksum')
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        (d/rel.parent).mkdir(parents=True)
        shutil.copyfile(L/rel,d/rel)
        def compile_obj():
            run('bwrap','--unshare-all','--die-with-parent','--new-session','--clearenv',
                '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
                '--symlink','usr/lib','/lib64','--dev','/dev','--proc','/proc','--bind',d,'/tmp',
                '--ro-bind',L,'/linux','--ro-bind',d/rel,'/linux/'+str(rel),'--ro-bind',K,'/out',
                '--chdir','/out','--setenv','PATH','/usr/bin','--setenv','LC_ALL','C',*argv)
            return digest(blob(d/'test.o'))
        old=compile_obj()
        run('git','apply','--whitespace=error',patch,cwd=d)
        new=compile_obj()
        print('Regulator reference',old,'patched',new)
        require(new!=old and new==digest(blob(K/obj)), 'regulator guard missing from actual object')


def kernel():
    config()
    require((K/'include/config/kernel.release').read_text().strip()==REL,'release')
    syms = """exynos_mbox_probe acpm_probe acpm_clk_probe sec_pmic_acpm_probe s2mps11_pmic_probe
        s2mpg11_gpio_probe gs101_tmu_probe gs101_pd_hsi0_schienen_probe max20339_otg_probe
        exynos5_usbdrd_phy_probe dwc3_exynos_probe dwc3_probe max_tcpci_probe acm_alloc_func
        simpledrm_probe gs101_drm_bind s6e3fc3_probe s5m_rtc_restart_s2mpg10
        syscon_restart_handle psci_sys_reset s3c2410wdt_restart""".split()
    symbols=run('nm','--defined-only',K/'vmlinux').decode()
    listing=(K/'System.map').read_text()
    for sym in syms:
        for source in (symbols,listing):
            require(re.search(r' [tT] '+sym+r'$',source,re.M), 'symbol '+sym)
        print('vmlinux + System.map T/t',sym)
    forbidden=re.compile(r'(?i)drivers/ufs/|ufs[-_](exynos|samsung|phy|core)|(?:samsung|exynos|gs101)[_-]ufs|ufshcd|ufsbsg|ufshci|jedec,ufs')
    md=K/'modules-root/lib/modules'/REL
    for p in (K/'modules.builtin',K/'modules.order',K/'modules.builtin.modinfo',K/'Module.symvers',
              md/'modules.alias',md/'modules.dep',md/'modules.builtin',md/'modules.builtin.modinfo'):
        require(not forbidden.search(blob(p).decode('latin1')), 'unexpected UFS '+str(p))
    require(not forbidden.search(symbols+listing),'UFS symbol')
    require(not list((K/'drivers/ufs').rglob('*.o')) and not list((K/'drivers/phy').rglob('*ufs*.o')),'UFS object')
    for p in [K/'vmlinux',K/'arch/arm64/boot/Image']:
        data=blob(p)
        for tag in [b'google,gs101-ufs',b'jedec,ufs',b'ufshcd_probe_hba',b'samsung_ufs_phy_probe']:
            require(tag not in data,'storage '+str(tag))
        for tag in [b'google,gs101-mbox',b'google,gs101-acpm-ipc',b'google,gs101-usb31drd-phy',
                    b'google,gs101-dwusb3',b'google,gs101-decon',b'samsung,s6e3fc3']:
            require(tag in data,'missing '+str(tag))
        print(p.name,len(data),digest(data))
    order = (K/'modules.order').read_text().splitlines()
    mods=sorted(md.rglob('*.ko*'))
    require(len(mods)==len(order)>0 and all(f.name.endswith('.ko.zst') for f in mods),'module tree')
    for p in mods:
        require(not forbidden.search(p.name),p.name)
        data=run('zstd','-qdc',p)
        tags=ELFFile(io.BytesIO(data)).get_section_by_name('.modinfo').data().decode('latin1')
        require(not forbidden.search(tags),'module alias '+p.name)
        require('vermagic='+REL+' ' in tags and data.endswith(b'~Module signature appended~\n'),str(p.name))
    print(len(mods),'external modules with ARM kernel release and signature markers, no UFS aliases')
    objs="""mailbox/exynos-mailbox firmware/samsung/exynos-acpm mfd/sec-acpm regulator/s2mps11
        thermal/samsung/gs101-acpm-tmu power/supply/max77759_fg_model power/supply/max1720x_battery
        power/supply/max17042_battery usb/dwc3/core usb/dwc3/dwc3-exynos phy/samsung/phy-exynos5-usbdrd
        usb/typec/tcpm/tcpci_maxim_core usb/gadget/function/f_acm gpu/drm/sysfb/simpledrm
        gpu/drm/gs101/gs101_drm_drv gpu/drm/panel/panel-samsung-s6e3fc3""".split()
    for obj in objs:
        refs=run('nm','-u',K/'drivers'/f'{obj}.o').decode()
        require(not re.search(r'nvmem_(?:device|cell)_write|request_firmware|firmware_request',refs),obj)
    print(len(objs),'objects without direct NVMEM-write or firmware-request imports')
    patched = digest(blob(K/'drivers/regulator/s2mps11.o'))
    require(patched=='a141fec6dd3755da9e4b28f7872eb48421752acbee7412abc3aa7079d5a671e7', 'regulator object pin')
    print('Verified 0007 object',patched)


def images(out, marker=b'ND45-A2'):
    boot = blob(out/'boot.img')
    old = blob(T/'boot.img')
    require(digest(old)=='281ec658ed27358968b132a457de8950d5242c13b0803886e2599d05a3014bcc','timer7')
    cmd = old[44:1580].rstrip(b'\0') + b' gs101_drm.nur_60hz=1 gs101_drm.hibernation=0'
    require(len(boot)==67108864 and boot[:8]==old[:8] and boot[16:44]==old[16:44] and
            boot[44:1580]==cmd.ljust(1536,b'\0') and boot[1580:4096]==old[1580:4096], 'header')
    print('cmdline',cmd.decode())

    ks,rs=struct.unpack_from('<II',boot,8)
    pos=4096+((ks+4095)//4096)*4096
    end=pos+((rs+4095)//4096)*4096
    kernel=blob(out/'Image.lz4')
    require(boot[4096:4096+ks]==kernel and not any(boot[4096+ks:pos]),'compressed kernel')
    require(run('lz4','-qdc',data=kernel)==blob(K/'arch/arm64/boot/Image'),'kernel input')
    require(blob(out/'kernel.config')==blob(K/'.config'),'kernel config')
    require(blob(out/'gs101-oriole.dtb')==blob(K/'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb'),'built DT')
    require(boot[pos:pos+rs]==blob(out/'generic.cpio.lz4')==blob(out/'initramfs'),'ramdisk copies')
    ram=run('lz4','-qdc',data=boot[pos:pos+rs])
    init=run('cpio','--quiet','-i','--to-stdout','init',data=ram)
    expected=gzip.decompress(cpio({'init':init}))
    if marker==b'NI-02':
        from lab.interactive.runtime02 import archive,runtime
        app=blob(out/'runtime/bin/nura-graphics')
        for name,data in runtime(app).items():
            require(blob(out/'runtime'/name)==data,name)
        expected=archive(init,app)
    require(ram==expected and not any(boot[pos+rs:end]), 'initramfs allowlist')
    require(init==blob(out/'init'),'ELF copy')
    elf=ELFFile(io.BytesIO(init))
    require(elf['e_machine']=='EM_AARCH64' and elf['e_type']=='ET_EXEC' and
            not any(h['p_type'] in ('PT_INTERP','PT_DYNAMIC') for h in elf.iter_segments()),'static ELF')
    for tag in (marker,b'oriole-20304-10000',b'/proc/sys/kernel/modules_disabled',b'first.vendor'):
        require(tag in init,'missing PID1 marker '+str(tag))
    print('init',len(init),digest(init),'static ARM64; exact generic initramfs allowlist')
    require(struct.unpack_from('>4sIIQQQ',boot,-64)==(b'AVBf',1,0,end,end,2112),'AVBf')
    meta=boot[end:end+2112]
    require(meta[:4]==b'AVB0' and struct.unpack_from('>QII',meta,112)==(1791158400,0,0),'flags / rollback')
    require(meta[964:968]==b'boot' and hashlib.sha256(meta[968:1000]+boot[:end]).digest()==meta[1000:1032],'boot digest')
    require(hashlib.sha256(meta[:256]+meta[832:]).digest()==meta[256:288],'metadata digest')
    require(digest(blob(out/'test-public.pem'))=='5f0a86a2ef84a0a7c9b2ae110a9ea8167545007551e535069e93f8541c0cc7b7','test key')
    print(run('avbtool','verify_image','--image',out/'boot.img','--key',out/'test-public.pem').decode())
    vendor=blob(out/'vendor_boot.img')
    require(digest(vendor)=='6beee79a743db8b111983265b0a2163ed34f4bdc4d6073c46a60009801be837f','vendor')
    require(vendor[6144:].startswith(blob(out/'gs101-oriole.dtb')),'vendor DTB')
    vram=run('lz4','-qdc',data=vendor[4096:4096+292])
    proof=run('cpio','--quiet','-i','--to-stdout','first.vendor',data=vram)
    require(re.fullmatch(rb'[0-9a-f]{64}\n',proof) and proof in init and
            gzip.decompress(cpio({'first.vendor':proof}))==vram,'vendor proof')
    overlays(out)
    for name in ('boot.img','vendor_boot.img','ram-overlays.img'):
        data=blob(out/name)
        require(len(data)<261095424,name)
        print(name,len(data),digest(data),'margin',261095424-len(data))


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--only',choices=('kernel','images','preflight','rails'))
    args=p.parse_args()
    if args.only=='rails':
        reproduce_rails()
        print('PASS regulator rebuild')
    elif args.only=='preflight':
        config()
        overlays(T)
        print('Preflight only. Input tree timer7, not acceptance.')
    else:
        if args.only!='images':
            kernel()
        if args.only!='kernel':
            images(V)
        print('PASS',args.only or 'kernel and images')
