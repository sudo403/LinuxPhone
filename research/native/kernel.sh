#!/bin/bash
set -euo pipefail
umask 077
P=$HOME/Apps/LinuxPhone
W=$P/work/ni03
X=$P/work/ni037n
K=$X/kernel
NDK=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64
mkdir -p "$K"
test -f "$K/.config" || cp "$W/virtual/.config" "$K/.config"
net=(NF_CONNTRACK NF_NAT NF_TABLES NF_TABLES_INET NFT_CT NFT_NAT NFT_MASQ NFT_REJECT NFT_REJECT_INET NFT_REJECT_IPV4 NFT_REJECT_IPV6)
vm=(USB_DUMMY_HCD USB_USBNET USB_NET_CDCETHER USB_NET_CDC_NCM USB_ACM VETH SCHEDSTATS CONFIGFS_FS)
for key in "${net[@]}" "${vm[@]}";do "$W/linux/scripts/config" --file "$K/.config" -e "$key";done
run(){
 bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$NDK" /llvm --ro-bind "$W/linux" /linux --bind "$K" /out --chdir /linux --setenv PATH /usr/bin:/llvm/bin:/tools --setenv LC_ALL C --setenv HOME /tmp --setenv KBUILD_BUILD_TIMESTAMP @0 --ro-bind "$P/work/bc" /tools/bc --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf make -s -j8 O=/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=pmos KBUILD_BUILD_HOST=oriole "$@"
}
run olddefconfig
for key in "${net[@]}" "${vm[@]}" USB_CONFIGFS_NCM USB_CONFIGFS_ACM;do grep -qx "CONFIG_$key=y" "$K/.config" || { echo "missing $key";exit 1; };done
if grep -E '^CONFIG_.*UFS.*=[ym]' "$K/.config";then exit 1;fi
run Image
sha256sum "$K/arch/arm64/boot/Image"
