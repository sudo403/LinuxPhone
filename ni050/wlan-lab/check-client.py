"""Offline ARM64 NetworkManager profile and GNOME/Phosh integration checks."""
import configparser
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root, qemu = (Path(x).resolve() for x in sys.argv[1:])
if root == Path("/") or not (root / "opt/ni05-mesa/run").is_file():
    raise ValueError("staged ARM64 root required")
files = ["usr/bin/NetworkManager", "usr/bin/nmcli", "usr/bin/wpa_supplicant",
         "usr/bin/gnome-control-center", "usr/libexec/phosh", "usr/bin/phosh-mobile-settings",
         "usr/share/applications/gnome-wifi-panel.desktop", "opt/ni05-mesa/run",
         "usr/lib/firmware/regulatory.db", "usr/lib/firmware/regulatory.db.p7s",
         "usr/share/dbus-1/system-services/fi.w1.wpa_supplicant1.service"]
plugin, = root.glob("usr/lib/NetworkManager/*/libnm-device-plugin-wifi.so")
files.append(str(plugin.relative_to(root)))
sha = {}
for name in files:
    file = root / name
    data = file.read_bytes()
    if not file.resolve().is_relative_to(root) or not data:
        raise ValueError(name)
    sha[name] = hashlib.sha256(data).hexdigest()
    if name.endswith(("phosh", "gnome-control-center")):
        if b"libnm.so" not in data or b"nm_device_wifi_get_access_points" not in data:
            raise ValueError("libnm")
    if name.endswith("libnm-device-plugin-wifi.so") and b"nm_supplicant_interface_request_scan" not in data:
        raise ValueError("backend")
    if name.endswith(".desktop") and b"Exec=/opt/ni05-mesa/run /usr/bin/gnome-control-center wifi" not in data:
        raise ValueError("Wi-Fi panel launcher")
    if name.endswith(".service") and b"Exec=/sbin/wpa_supplicant -u" not in data:
        raise ValueError("D-Bus activation")
mask = root / "etc/systemd/system/wpa_supplicant.service"
if mask.readlink() != Path("/dev/null"):
    raise ValueError("desktop mask changed")
env = {"LC_ALL": "C", "LD_LIBRARY_PATH": str(qemu.parent.parent / "lib"), "HOME": "/nonexistent"}
cmd = [qemu, "-U", "LD_LIBRARY_PATH", "-L", root, root / "usr/bin/nmcli", "--offline", "connection"]
keyfile = subprocess.check_output([*cmd, "add", "type", "wifi", "con-name", "lab",
                                  "ifname", "wlan0", "ssid", "NI050-virtual",
                                  "wifi.mode", "infrastructure", "wifi-sec.key-mgmt", "wpa-psk",
                                  "wifi-sec.psk-flags", "2", "connection.autoconnect", "yes",
                                  "ipv4.method", "auto"], env=env)
# No keyfile is kept on disk. Exercise reload and modification by the target nmcli.
reloaded = subprocess.check_output([*cmd, "modify", "wifi.cloned-mac-address", "preserve"],
                                   input=keyfile, env=env)
cfg = configparser.ConfigParser()
cfg.read_string(reloaded.decode())
for section, field, value in [("wifi", "mode", "infrastructure"),
                              ("wifi", "cloned-mac-address", "preserve"),
                              ("wifi-security", "key-mgmt", "wpa-psk"),
                              ("wifi-security", "psk-flags", "2"),
                              ("ipv4", "method", "auto")]:
    if cfg.get(section, field) != value:
        raise ValueError(field)
if cfg.has_option("wifi-security", "psk"):
    raise ValueError("unexpected secret")
sae = subprocess.check_output([*cmd, "modify", "wifi-sec.key-mgmt", "sae",
                               "wifi-sec.pmf", "required"], input=reloaded, env=env)
profile = configparser.ConfigParser()
profile.read_string(sae.decode())
if (profile.get("wifi-security", "key-mgmt") != "sae" or
        profile.get("wifi-security", "pmf") != "3" or profile.has_option("wifi-security", "psk")):
    raise ValueError("SAE profile")
print(json.dumps(dict(sha256=sha, sae="profile only, PMF required", profile="ARM64 offline round trip", backend="wpa_supplicant",
                      desktop_service="masked", physical="BLOCKED"), indent=2))
