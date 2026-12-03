#!/usr/bin/env bash
# build-kit.sh - The Linux kit: the libraries RE-Amped2 links against, built
# once on an old system so the game builds and runs on any newer one with no
# development packages installed. tools/portable_tools.py fetches it (with
# zig, CMake, Ninja, Python and Java) when a PC set up from RecompLauncher
# lacks build tools; see installer/README.md, "Build tools on Linux".
#
#   docker run --rm -v "$PWD:/src" ubuntu:20.04 bash /src/tools/linux/build-kit.sh /src/installer/dist
#
# Ubuntu 20.04 has glibc 2.31 (as the Steam Runtime "sniper" and Debian 11),
# so the kit runs on every distribution since. It holds, under one prefix:
#   SDL2 (shared; loads X11, Wayland, PulseAudio, ALSA, D-Bus, udev itself
#        at run time, so it needs only libc), its headers and CMake config
#   libepoxy (shared; loads libGL/libEGL itself), headers, .pc
#   OpenSSL's libcrypto (shared), headers
#   pkgconf (static), as bin/pkg-config
#   the Khronos EGL/KHR headers epoxy's headers include
# The game is linked with an rpath of $ORIGIN/lib and install.sh copies the
# three shared libraries there. Sources are pinned by SHA-256.
set -euo pipefail
OUT=${1:-/out}
KIT_VERSION=1
PREFIX=/opt/re-amped2-kit
export DEBIAN_FRONTEND=noninteractive

SDL2_URL=https://github.com/libsdl-org/SDL/releases/download/release-2.30.12/SDL2-2.30.12.tar.gz
SDL2_SHA=ac356ea55e8b9dd0b2d1fa27da40ef7e238267ccf9324704850d5d47375b48ea
EPOXY_URL=https://download.gnome.org/sources/libepoxy/1.5/libepoxy-1.5.10.tar.xz
EPOXY_SHA=072cda4b59dd098bba8c2363a6247299db1fa89411dc221c8b81b8ee8192e623
OPENSSL_URL=https://github.com/openssl/openssl/releases/download/openssl-3.0.15/openssl-3.0.15.tar.gz
OPENSSL_SHA=23c666d0edf20f14249b3d8f0368acaee9ab585b09e1de82107c66e1f3ec9533
PKGCONF_URL=https://distfiles.ariadne.space/pkgconf/pkgconf-2.3.0.tar.xz
PKGCONF_SHA=3a9080ac51d03615e7c1910a0a2a8df08424892b5f13b0628a204d3fcce0ea8b

apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    build-essential cmake curl ca-certificates xz-utils perl python3-pip pkg-config \
    libx11-dev libxext-dev libxrandr-dev libxcursor-dev libxi-dev libxss-dev libxfixes-dev \
    libxkbcommon-dev libwayland-dev wayland-protocols libegl1-mesa-dev libgl1-mesa-dev \
    libgles2-mesa-dev libdbus-1-dev libudev-dev libpulse-dev libasound2-dev libdrm-dev libgbm-dev \
    >/dev/null
pip3 install -q 'meson==1.4.1' 'ninja==1.11.1.1'

W=$(mktemp -d)
cd "$W"
get() {   # get NAME URL SHA
    curl -fsSL -o "$1" "$2"
    local got; got=$(sha256sum "$1" | cut -d' ' -f1)
    if [ "$3" = PIN ]; then echo "PIN $1 $got"
    elif [ "$got" != "$3" ]; then echo "$1: SHA-256 $got, expected $3" >&2; exit 1; fi
    mkdir -p "${1%%.tar*}" && tar -xf "$1" -C "${1%%.tar*}" --strip-components=1
}
get sdl2.tar.gz "$SDL2_URL" "$SDL2_SHA"
get epoxy.tar.xz "$EPOXY_URL" "$EPOXY_SHA"
get openssl.tar.gz "$OPENSSL_URL" "$OPENSSL_SHA"
get pkgconf.tar.xz "$PKGCONF_URL" "$PKGCONF_SHA"

J=$(nproc)
# SDL2: every back end loaded with dlopen (SDL's default where it can).
cmake -S sdl2 -B sdl2/b -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=$PREFIX \
    -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST=OFF -DSDL_RPATH=OFF >/dev/null
ninja -C sdl2/b install >/dev/null

meson setup epoxy/b epoxy --prefix=$PREFIX --libdir=lib --buildtype=release \
    -Dtests=false -Ddocs=false -Dglx=yes -Degl=yes -Dx11=true >/dev/null
ninja -C epoxy/b install >/dev/null

(cd openssl && ./Configure linux-x86_64 shared no-tests --prefix=$PREFIX --libdir=lib >/dev/null &&
    make -j"$J" build_libs >/dev/null && make install_dev >/dev/null)
rm -f $PREFIX/lib/libssl* $PREFIX/lib/libcrypto.a $PREFIX/lib/pkgconfig/libssl.pc $PREFIX/lib/pkgconfig/openssl.pc

(cd pkgconf && ./configure --prefix=$PREFIX --disable-shared --enable-static LDFLAGS=-static >/dev/null &&
    make -j"$J" >/dev/null && make install >/dev/null)
ln -sf pkgconf $PREFIX/bin/pkg-config
rm -rf $PREFIX/lib/libpkgconf* $PREFIX/include/pkgconf $PREFIX/share/man $PREFIX/share/doc $PREFIX/share/aclocal

# epoxy's EGL header includes the Khronos ones.
cp -r /usr/include/EGL /usr/include/KHR $PREFIX/include/
mkdir -p $PREFIX/licenses
cp sdl2/LICENSE.txt $PREFIX/licenses/SDL2-LICENSE.txt
cp epoxy/COPYING $PREFIX/licenses/libepoxy-COPYING.txt
cp openssl/LICENSE.txt $PREFIX/licenses/OpenSSL-LICENSE.txt
cp pkgconf/COPYING $PREFIX/licenses/pkgconf-COPYING.txt
rm -f $PREFIX/bin/sdl2-config
strip --strip-unneeded $PREFIX/lib/*.so* 2>/dev/null || true
cat > $PREFIX/KIT.txt <<EOF
RE-Amped2 Linux kit $KIT_VERSION (glibc 2.31, x86-64)
SDL2 2.30.12, libepoxy 1.5.10, OpenSSL 3.0.15 (libcrypto), pkgconf 2.3.0
Built by tools/linux/build-kit.sh. Prefix in .pc files: $PREFIX (rewritten when unpacked).
EOF

echo "== what the shared libraries need"
for f in $PREFIX/lib/*.so.*; do [ -L "$f" ] && continue; echo "$(basename "$f"): $(readelf -d "$f" | grep NEEDED | sed 's/.*\[\(.*\)\]/\1/' | tr '\n' ' ')"; done
mkdir -p "$OUT"
NAME=re-amped2-kit-$KIT_VERSION-glibc2.31-x86_64.tar.xz
tar -C $(dirname $PREFIX) -cJf "$OUT/$NAME" $(basename $PREFIX)
(cd "$OUT" && sha256sum "$NAME" | tee "$NAME.sha256")
du -sh $PREFIX "$OUT/$NAME"
