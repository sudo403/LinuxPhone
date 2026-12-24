#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
source desktop/env.sh
bash mobile/compile.sh
install -m755 mobile/bin/* "$R/usr/local/bin/"
install -m644 mobile/apps/* "$R/usr/share/applications/"
cp desktop/overlay/usr/local/bin/nura-{pin,shell} "$R/usr/local/bin/"
cat >> "$R/usr/local/bin/nura-pin" <<'PIN'
mkdir -m755 /run/nura/ux
chown lab:lab /run/nura/ux
PIN
sed -i '/^unset LD_LIBRARY/a unset WLR_RENDERER WLR_DRM_DEVICES\nif [[ $(cat /run/nura/mode) != offline ]];then export GDK_DISABLE=vulkan GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1; dbus-update-activation-environment --systemd GDK_DISABLE LIBGL_ALWAYS_SOFTWARE VK_LOADER_DRIVERS_DISABLE;fi' "$R/usr/local/bin/nura-shell"
s="$R/usr/share/glib-2.0/schemas"
sed -i "s/^favorites=.*/favorites=['org.gnome.Console.desktop','org.nura.Monitor.desktop','firefox.desktop','nura-diagnostics.desktop','org.gnome.Nautilus.desktop']/" "$s/99_nura.gschema.override"
glib-compile-schemas "$s" 2>"$W/schema.log"
cp mobile/firefox.css "$R/usr/lib/mobile-config-firefox/themes/shared/nura.css"
css="$R/usr/lib/mobile-config-firefox/themes/shared/main.css"
grep -q nura.css "$css" || echo '@import "chrome://mobileconfigfirefox/content/themes/shared/nura.css";' >>"$css"
install -Dm644 mobile/home.html "$R/usr/share/nura/index.html"
cp mobile/wide.html "$R/usr/share/nura/"
sed -i 's|"URL": "about:home"|"URL": "file:///usr/share/nura/index.html"|' "$R/usr/lib/firefox/distribution/policies.json"
cp mobile/firefox.js "$R/usr/lib/firefox/defaults/pref/nura.js"
sed -i '/^squeekboard \&/i /usr/local/bin/nura-tasks \&\nsampler=$!
s/kill "\$shell" "\$kbd" 2/kill "$shell" "$kbd" "$sampler" 2/' "$R/usr/local/bin/nura-shell"
sed -i '/^squeekboard \&/i if [[ $(cat /run/nura/mode) == safe || -e /run/nura/ux/status \&\& $(cat /run/nura/ux/status) != 0 ]];then\n for ver in 3 4; do\n  dir="$HOME/.config/gtk-$ver.0"; mkdir -p "$dir"; echo "* { box-shadow: none; text-shadow: none; transition: none; }" >> "$dir/gtk.css"\n done\nfi' "$R/usr/local/bin/nura-shell"
sed -i "/^for text,cmd in /{ /nura-monitor/!s/in \[/in [('Производительность',['nura-monitor']),/; }" "$R/usr/local/bin/nura-diagnostics"
# The session starts from a system service, so portal Requisite=graphical-session.target
# never held. Keep unrelated automount and USB helpers out of this RAM session.
install -Dm644 mobile/nura-graphical.target "$R/etc/systemd/user/nura-graphical.target"
sed -i '/^\/usr\/local\/bin\/nura-tasks/i if [[ $(cat /run/nura/mode) != offline ]];then\n systemctl --user mask --runtime udiskie.service usb-moded-notify.service fbd-alert-slider.service \&\& systemctl --user start --no-block nura-graphical.target || echo "Nura user session target unavailable"\nfi' "$R/usr/local/bin/nura-shell"
