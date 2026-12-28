"""Stock Android read-only inventory. Never store adb serials or personal content."""
import json, re, subprocess as sp, sys
from pathlib import Path

QUERIES = {
'platform': """for k in ro.product.device ro.build.id ro.boot.slot_suffix ro.virtual_ab.enabled ro.boot.dynamic_partitions gsm.version.baseband ro.boot.hardware.revision; do echo "$k $(getprop $k)"; done; uname -r""",
'storage': """for d in /sys/block/sd?; do echo ${d##*/} $(readlink -f $d/device) $(cat $d/device/vendor $d/device/model $d/device/rev $d/size $d/queue/logical_block_size); for p in "$d"/sd*; do [ -f "$p/start" ] && echo ${p##*/} $(cat $p/start $p/size) $(grep ^PARTNAME= $p/uevent); done; done; ls /dev/block/mapper | grep -E '^(system|vendor|product|odm|super)'""",
'pci': """for d in /sys/bus/pci/devices/*; do echo ${d##*/} $(cat $d/vendor $d/device $d/revision $d/power/control) $(readlink $d/driver); done; for f in /sys/kernel/irq/*/actions; do grep -Ei 'pcie|wifi|dhd|ufs' "$f" && cat ${f%/*}/hwirq; done""",
'bindings': """for d in /sys/bus/{platform,spi,i2c,serial}/devices/*; do b=$(readlink "$d/driver") && echo ${d##*/} ${b##*/}; done | grep -Ei 'battery|google|samsung|exynos|usi|serial|pcie|sac|s2mp|gpu|charger|aoc|goodix|ufs|sensor|camera|cam_|dhd|wlan|bcm|gps|cpif|modem|cs35|audio|spi|lwis|mipi|touch|drm|max77|finger|bluetooth' | sort -u""",
'firmware': """ls /vendor/firmware /vendor/etc/wifi /vendor/etc/bluetooth /vendor/etc/gnss /vendor/etc/gps /vendor/etc/camera /vendor/etc/audio | grep -Ei 'dhd|wlan|wifi|aoc|bluetooth|bt_|hcd|nvr|bcm|gnss|gps|shannon|mixer|cs35|camera|imx|s5k|calib|coex|goodix|finger|mali|modem'; grep -Ei '^(Uart|BtDevice|FwPatch|Baud)' /vendor/etc/bluetooth/bt_vendor.conf""",
'modules': """cut -d' ' -f1 /proc/modules | grep -Ei 'dhd|wl|bt|hci|bluetooth|nitrous|bcm|gps|gnss|cpif|modem|cs35|snd|aoc|audio|lwis|camera|cam_|ufs|pcie|goodix|finger|charger|battery|thermal|sensor|mali|acpm|idle|freq'""",
'services': """service list | cut -f2 | cut -d: -f1 | grep -Ei '^android.hardware.(audio|bluetooth|biometrics|gnss|camera|radio|sensors|wifi)|^vendor.google.hardware.(radio|camera|gps|gnss|finger|audio|sensors)'; ps -A -o NAME | grep -Ei '^(android.hardware.(radio|camera|gnss|wifi|audio|bluetooth|biometrics)|vendor.google.hardware.|gpsd|lhd|rild|shannon|bcmbt)'""",
'power': """for d in /sys/devices/system/cpu/cpufreq/policy*; do echo ${d##*/} $(cat $d/scaling_driver $d/scaling_governor $d/cpuinfo_max_freq); done; cat /sys/devices/system/cpu/cpu0/cpuidle/state*/name /sys/power/{state,mem_sleep} /sys/class/thermal/thermal_zone*/type /sys/class/thermal/cooling_device*/type /sys/class/power_supply/battery/{technology,charge_full_design} /sys/class/backlight/*/max_brightness; ls /sys/class/devfreq /sys/class/power_supply; cat /sys/class/wakeup/*/name | grep -Ei 'ufs|wifi|spi|dhd|power|aoc|sensor|key|wlan|bcm|touch|charger|usb'""",
'media': """cat /proc/asound/cards; ls /vendor/etc | grep -Ei 'mixer|audio|camera|gps|sensor|gnss|finger|goodix|wifi'; ls /vendor/lib64/hw | grep -Ei 'audio|camera|gps|sensor|gnss|finger|goodix|wifi'; ls /dev | grep -E '^(ttySAC|bcm|umts|sbd|gnss|gps|lwis|video|media|radio)'""",
'display': """cat /sys/class/drm/card*-DSI-*/modes; dumpsys display | grep -oE 'width=[0-9]+, height=[0-9]+, fps=[0-9.]+' | sort -u""",
}

QUERIES.update({
    'ufs52': """for f in /sys/block/sd[a-d]/{size,queue/logical_block_size,device/vendor,device/model,device/rev,sd*/start,sd*/size} /sys/devices/platform/14700000.ufs/device_descriptor/{manufacturer_id,specification_version}; do echo "$f $(cat "$f" 2>/dev/null || echo unavailable)"; done; grep -E ' sd[a-d][0-9]*$' /proc/partitions""",
    'battery52': """for f in /sys/class/power_supply/{battery,maxfg}/{charge_full,charge_full_design,cycle_count,capacity,charge_counter,health,voltage_now,current_now,temp,capacity_level}; do echo "$f $(cat "$f" 2>/dev/null || echo unavailable)"; done; dumpsys battery | grep -Ei '^  (health|level|scale|status|temperature|voltage|charge counter|cycle count|charging status|charge full|battery health|battery capacity|state of health):'""",
    'wireless52': r"""for d in /sys/bus/pci/devices/0001:*/ /sys/bus/platform/devices/*{pcie,bt,serial,uart,bluetooth}*/; do echo "$d $(readlink "$d/driver")"; for k in vendor device revision irq power/runtime_status; do v=$(cat "$d/$k") && echo "$k=$v"; done; done; ls /vendor/firmware /vendor/etc/bluetooth /vendor/firmware_mnt/image /vendor/etc/wifi /vendor/firmware/wifi | grep -Ei 'bcm|dhd|4389|hcd|nvram|clm|wifi|wlan|bluetooth'; getprop | grep -Ei '^\[ro\.(vendor\.)?(bluetooth|bt|wifi)\.(uart|soc|chip|firmware|vendor)'""",
    'runtime52': r"""cat /sys/class/video4linux/video*/name; grep -hoE 'name="(c2|OMX)\.[^"]+decoder[^"]*"' /vendor/etc/media_codecs*.xml | sort -u; ls /sys/class/{rtc,backlight,gnss}; ls /vendor/etc/gnss; cat /sys/class/backlight/*/{type,max_brightness}; ls /sys/class/sound | grep -E 'card|pcm'""",
})
def collect():
    matches = [line.split() for line in sp.check_output(['adb','devices','-l'],text=True).splitlines()
               if {'device','product:oriole','device:oriole','model:Pixel_6'} <= set(line.split())]
    if len(matches)!=1:
        sys.exit('Expected exactly one authorized oriole')
    tid, = [t.split(':')[1] for t in matches[0] if re.fullmatch(r'transport_id:\d+',t)]
    def shell(cmd):
        r=sp.run(['adb','-t',tid,'shell','-T',cmd],capture_output=True,text=True,timeout=30)
        if r.returncode not in (0,1,2):
            sys.exit('Transport unavailable')
        return [x.strip() for x in r.stdout.splitlines() if x.strip()]
    if shell('getprop ro.product.device') != ['oriole']:
        sys.exit('Unexpected target')
    return {key:shell(q) for key,q in QUERIES.items()}

if __name__=='__main__':
    with Path(sys.argv[1]).open('x') as output:
        json.dump(collect(),output,indent=2)
