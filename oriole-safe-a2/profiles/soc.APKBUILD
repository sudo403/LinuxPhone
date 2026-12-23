pkgname=soc-google-gs101
pkgver=1
pkgrel=1
pkgdesc="GS101 initramfs without raw framebuffer register access"
url="https://postmarketos.org"
depends="postmarketos-mkinitfs devicepkg-utils"
arch="aarch64"
license="BSD-3-Clause"
options="!check !archcheck !tracedeps"

package() {
	mkdir -p "$pkgdir"/usr/share/oriole
	echo 'simpledrm only' > "$pkgdir"/usr/share/oriole/framebuffer-policy
}
