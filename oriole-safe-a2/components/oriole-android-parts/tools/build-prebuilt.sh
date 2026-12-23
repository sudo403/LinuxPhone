#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# build-prebuilt.sh OUTDIR: build our own helper programs that go into the Android packages, from the public sources.
#
# Needs the Android NDK r27c (NDK=/path/to/android-ndk-r27c) for the bionic programs, and a host clang with lld
# (aarch64 target) for waves, fvsam and libprop.so, which are linked without the NDK. Other compiler versions build
# working programs with other hashes; `oriole-android-parts build` then warns but uses them.
#
# Sources: SRC (default OUTDIR/src) holds checkouts of oriole-camera, oriole-fingerprint, oriole-gnss, oriole-audio
# and oriole-modem. Missing ones are cloned from GitHub at the pinned tag.
#
# Result in OUTDIR: the programs (paths as named in manifest/prebuilt.json) and SHA256SUMS. With ARCHIVE=FILE.tar.gz
# they are also packed into a reproducible archive (the release asset that `--prebuilt URL` downloads).
set -eu
O=${1:?usage: build-prebuilt.sh OUTDIR}
mkdir -p "$O"; O=$(cd "$O" && pwd)
SRC=${SRC:-$O/src}
TAG=v1.0.0
GITHUB=https://github.com/Rocho-EL-Locho
NDK=${NDK:?set NDK to the Android NDK r27c directory}
CC=$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android30-clang
[ -x "$CC" ] || { echo "no NDK compiler at $CC" >&2; exit 1; }
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "host clang and ld.lld are needed" >&2; exit 1; }
grep -q 'r27c' "$NDK/source.properties" 2>/dev/null || grep -q '27.2' "$NDK/source.properties" 2>/dev/null ||
	echo "warning: $NDK does not look like NDK r27c; the hashes will differ" >&2

mkdir -p "$SRC"
for r in oriole-camera oriole-fingerprint oriole-gnss oriole-audio oriole-modem; do
	if [ ! -d "$SRC/$r" ]; then
		git clone -q --depth 1 --branch "$TAG" "$GITHUB/$r.git" "$SRC/$r"
	fi
	echo "$r: $(git -C "$SRC/$r" describe --tags --always 2>/dev/null || echo 'not a git checkout')"
done

rm -rf "$O/pdaf-stubs"
for f in gcam-ae-service pdaf-service fp-bridge libfpprop.so gnss-bridge fake-sensorservice preload-exec \
	libgnss-shim.so waves fvsam libprop.so SHA256SUMS; do
	rm -f "$O/$f"
done

# oriole-camera: services and GL/sync stubs for libgoog_pdaf2_core.so (as in its Makefile)
(cd "$SRC/oriole-camera"
	"$CC" -O2 -Wall -Wextra -Isrc -o "$O/gcam-ae-service" src/gcam-ae-service.c
	"$CC" -O2 -Wall -Wextra -Isrc -o "$O/pdaf-service" src/pdaf-service.c
	sh tools/stubs.sh "$CC" "$O/pdaf-stubs")
# oriole-fingerprint: bridge and property library (as in tools/build-env.sh)
(cd "$SRC/oriole-fingerprint/tools"
	"$CC" -O2 -Wall -o "$O/fp-bridge" fp-bridge.c -ldl
	"$CC" -O2 -Wall -shared -fPIC -Wl,-soname,libfpprop.so -o "$O/libfpprop.so" libfpprop.c)
# oriole-gnss: helpers of the GNSS chain (as in tools/gnss-bridge/README.md)
(cd "$SRC/oriole-gnss/tools/gnss-bridge"
	for p in gnss-bridge fake-sensorservice preload-exec; do "$CC" -O2 -Wall -o "$O/$p" $p.c; done
	"$CC" -O2 -Wall -shared -fPIC -o "$O/libgnss-shim.so" gnss-shim.c)
# oriole-audio: Waves tuning and the voice tuning converter (host clang, bionic target, no NDK)
sh "$SRC/oriole-audio/tools/waves/build.sh" "$O"
sh "$SRC/oriole-audio/tools/waves/build.sh" "$O" "$SRC/oriole-audio/tools/voice/fvsam.c"
# oriole-modem: property library for cbd/rfsd (host clang, bionic target, no NDK)
sh "$SRC/oriole-modem/tools/build-libprop.sh" "$O"

(cd "$O" && sha256sum gcam-ae-service pdaf-service pdaf-stubs/libEGL.so pdaf-stubs/libGLESv2.so \
	pdaf-stubs/libnativewindow.so pdaf-stubs/libsync.so fp-bridge libfpprop.so gnss-bridge fake-sensorservice \
	preload-exec libgnss-shim.so waves fvsam libprop.so > SHA256SUMS)
cat "$O/SHA256SUMS"
if [ -n "${ARCHIVE:-}" ]; then
	tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -C "$O" -cf - \
		$(cut -d' ' -f3 "$O/SHA256SUMS") SHA256SUMS | gzip -n9 > "$ARCHIVE"
	sha256sum "$ARCHIVE"
fi
