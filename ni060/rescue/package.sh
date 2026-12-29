#!/bin/bash
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
p=$(realpath "$n/../../../../..")
o="$p/outputs/oriole-interactive-06.0/rescue"
old="$n/../../ni050/rescue"
exec 9<"$p"
flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 1 --destination "$o"
kit=$o/kit
mkdir -p "$kit"
cp "$o"/{boot.img,vendor_boot.img,ram-overlays.img,test-public.pem,images.json} "$kit/"
cp "$n"/{README.md,nura-run,stock.py} "$old/factory.py" "$kit/"
cp "$n/README.md" "$o/RECOVERY.md"
sed -i "s/'fastboot','adb','unzip','sh'/'fastboot','unzip','sh'/" "$kit/factory.py"
! grep -Fq "'adb'" "$kit/factory.py" || exit 1
cp "$p/outputs/oriole-interactive-05.2/recovery-kit/"{70-nura-pixel6.rules,client.sha256} "$kit/"
echo "a0669034e96330094dc4c36faf8a45f3227ed5db13a4cc2c04b64eb174085453  $old/owner.py" | sha256sum -c -
patch --batch --silent --fuzz=0 -o - "$old/owner.py" < "$n/owner.patch" > "$kit/owner.py"
cd "$kit"
printf '%s\n' ./70-nura-pixel6.rules ./README.md ./boot.img ./client.sha256 ./factory.py ./images.json \
 ./nura-run ./owner.py ./ram-overlays.img ./stock.py ./test-public.pem ./vendor_boot.img | xargs sha256sum > SHA256SUMS
./nura-run check
./nura-run rescue --dry-run
./nura-run stock-plan --archive "$p/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip"
python3 -IB "$n/test-kit.py" "$kit" >/dev/null
cd "$o"
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - kit | gzip -n > recovery-kit.tar.gz
sha256sum recovery-kit.tar.gz
# Check the actual transport copy in a fresh directory.
python3 -IB - "$p/work/ni060/rescue-build" <<'PY'
import subprocess,sys,tempfile
with tempfile.TemporaryDirectory(dir=sys.argv[1]) as tmp:
    subprocess.run(['tar','xzf','recovery-kit.tar.gz','-C',tmp],check=True)
    subprocess.run([tmp+'/kit/nura-run','check'],check=True)
PY
