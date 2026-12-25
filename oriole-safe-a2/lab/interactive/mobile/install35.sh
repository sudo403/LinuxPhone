#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
source desktop/env.sh
umask 022
d=mobile/desktop35
g="$W/hud"
mkdir -p "$g" "$R/usr/share/backgrounds/nura" "$R/usr/share/gnome-background-properties"
python3 "$d/scenes.py" "$R/usr/share/backgrounds/nura"
{
 echo '<wallpapers>'
 for pair in '0 Tide' '1 Sunrise' '2 Orbit';do
  read -r n name <<<"$pair"
  echo "<wallpaper deleted=\"false\"><name>Nura $name</name><filename>/usr/share/backgrounds/nura/nura-$n.png</filename><options>zoom</options></wallpaper>"
 done
 echo '</wallpapers>'
} > "$R/usr/share/gnome-background-properties/nura.xml"
cp /usr/include/wayland-{client*,util,version}.h "$g/"
wayland-scanner client-header "$d/layer.xml" "$g/layer.h"
wayland-scanner private-code "$d/layer.xml" "$g/layer.c"
sed 's/ -lEGL -lGLESv2 -lgbm -ldrm -lm//' gpu-cc.sh > "$g/link"
bash "$g/link" -I"$g" "$d/hud.c" "$g/layer.c" "$R/usr/lib/libwayland-client.so.0" -o "$R/usr/local/bin/nura-hud"
install -m755 mobile/bin/nura-{monitor,session,tasks} mobile/desktop342/nura-shell "$R/usr/local/bin/"
for u in localsearch-3 phosh-thumbnailer evolution-calendar-factory;do
 mkdir -p "$R/etc/systemd/user/$u.service.d"
 printf '[Service]\nCPUWeight=30\nCPUAffinity=0-3\n' >"$R/etc/systemd/user/$u.service.d/90-nura.conf"
done
# Do not force GTK to enumerate every large JPEG XL on each panel opening.
# Keep the exact XML and full-resolution assets available on demand.
mkdir -p "$R/usr/share/nura/gnome-catalog"
for xml in "$R"/usr/share/gnome-background-properties/*.xml;do
 if grep -qF '.jxl</' "$xml";then
  mv "$xml" "$R/usr/share/nura/gnome-catalog/"
 fi
done
