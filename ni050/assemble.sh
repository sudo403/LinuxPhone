#!/bin/bash
# Run only against isolated build products. Never starts a phone client.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../..")
p=$(realpath "$w/../..")
v=$p/outputs/oriole-interactive-05.2
t=$(realpath "${2:?build directory}")
k="$t/$1"
python3 -IB "$n/qualify.py" "$k"
case "$1" in
 physical)
  NI050_BUILD="$t" bash "$n/../oriole-safe-a2/lab/interactive/ni039/repack.sh" --candidate
  python3 -IB "$n/release.py" desktop
  python3 -IB "$n/storage/audit.py" desktop "$k" "$v/desktop" > "$v/checks/desktop-storage.json"
  ;;
 rescue|storage-probe)
  d="$v/$1"
  test ! -e "$d"
  repack=$(mktemp -d "$w/$1.XXXXXXXX")
  for x in a b;do python3 -IB "$n/rescue/build.py" "$k" "$repack/$x";done
  for f in boot.img vendor_boot.img ram-overlays.img Image init generic.cpio.lz4 kernel.config;do
    cmp "$repack/a/$f" "$repack/b/$f"
  done
  mv "$repack/a/init.elf" "$w/symbols/$1/"
  mv "$repack/a/guard.c" "$w/symbols/$1/"
  mv "$repack/a" "$d"
  if [[ $1 == rescue ]];then
    cp "$n/rescue/README.md" "$d/"
    python3 -IB "$n/release.py" portable
    tar -czf "$v/recovery-kit.tar.gz" -C "$v" recovery-kit
  else
    cp "$n/storage/"{layout.py,acm52.py,STORAGE_PROBE.md,UFS_COMMAND_POLICY.md} "$d/"
    echo 'BLOCKED · Не разрешён даже старт. VCC и служебные команды непротестированы. Драйвер останавливается до инициализации host.' > "$d/BLOCKED.txt"
  fi
  python3 -IB "$n/storage/audit.py" "$1" "$k" "$d" > "$d/checks/storage.json"
  ;;
 media)
  d=$v/media
  mkdir "$d"
  cp "$k/arch/arm64/boot/"{Image,dts/exynos/google/gs101-oriole.dtb} "$d/"
  cp "$k/.config" "$d/kernel.config"
  cp "$k/Module.symvers" "$w/symbols/media/"
  python3 -IB "$n/media/pack.py" "$k" "$d" > "$d/modules.json"
  echo 'BLOCKED · Не запускать. Требуется проверить питание, DMA, CSI и транспорт GNSS. Модули не загружаются автоматически.' > "$d/BLOCKED.txt"
  ;;
 wifi-probe)
  python3 -IB "$n/wifi/verify.py" "$k" > "$v/checks/driver.json"
  cp "$k/Module.symvers" "$w/symbols/wifi-probe/"
  NI050_BUILD="$t" bash "$n/../oriole-safe-a2/lab/interactive/ni039/repack.sh" --candidate wifi-probe
  python3 -IB "$n/release.py" connectivity
  python3 -IB "$n/storage/audit.py" wifi-probe "$k" "$v/connectivity" > "$v/checks/connectivity-storage.json"
  ;;
 *) exit 2;;
esac
