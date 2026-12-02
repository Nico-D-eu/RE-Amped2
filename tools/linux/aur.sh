#!/usr/bin/env bash
# aur.sh - The AUR package for a Linux release: PKGBUILD, .SRCINFO and
# re-amped2.install in installer/dist/aur, ready to commit to
# ssh://aur@aur.archlinux.org/re-amped2.git.
#
#   tools/linux/aur.sh installer/dist/RE-Amped2-<version>-linux.tar.gz
#
# The PKGBUILD downloads that tarball from the GitHub release v<version>,
# so it carries the tarball's SHA-256: run this on the very file that is
# uploaded to the release (the Linux workflow does, on its own artifact).
# .SRCINFO comes from makepkg where it exists (Arch), else it is written
# here in the same format.
set -euo pipefail

TARBALL=${1:?usage: tools/linux/aur.sh RE-Amped2-<version>-linux.tar.gz}
[ -f "$TARBALL" ] || { echo "No tarball at $TARBALL" >&2; exit 1; }
PROJECT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
base=$(basename "$TARBALL")
VERSION=${base#RE-Amped2-}
VERSION=${VERSION%-linux.tar.gz}
[[ "$VERSION" =~ ^[0-9]+(\.[0-9]+)*$ ]] ||
    { echo "Can't read a version from $base (expected RE-Amped2-<version>-linux.tar.gz)" >&2; exit 1; }
SHA=$(sha256sum "$TARBALL" | cut -d' ' -f1)
OUT="$PROJECT/installer/dist/aur"
mkdir -p "$OUT"

sed -e "s/@VERSION@/$VERSION/g" -e "s/@SHA256@/$SHA/g" -e 's/\r$//' \
    "$PROJECT/tools/linux/aur/PKGBUILD.in" > "$OUT/PKGBUILD"
sed -e 's/\r$//' "$PROJECT/tools/linux/aur/re-amped2.install" > "$OUT/re-amped2.install"

if command -v makepkg >/dev/null; then
    (cd "$OUT" && makepkg --printsrcinfo > .SRCINFO)
else
    # The fields makepkg would print, from the PKGBUILD itself.
    (
        cd "$OUT"
        # shellcheck disable=SC1091
        source ./PKGBUILD
        {
            echo "pkgbase = $pkgname"
            printf '\tpkgdesc = %s\n' "$pkgdesc"
            printf '\tpkgver = %s\n' "$pkgver"
            printf '\tpkgrel = %s\n' "$pkgrel"
            printf '\turl = %s\n' "$url"
            printf '\tinstall = %s\n' "$install"
            for a in "${arch[@]}"; do printf '\tarch = %s\n' "$a"; done
            for l in "${license[@]}"; do printf '\tlicense = %s\n' "$l"; done
            for d in "${depends[@]}"; do printf '\tdepends = %s\n' "$d"; done
            for d in "${optdepends[@]}"; do printf '\toptdepends = %s\n' "$d"; done
            for o in "${options[@]}"; do printf '\toptions = %s\n' "$o"; done
            for s in "${source[@]}"; do printf '\tsource = %s\n' "$s"; done
            for s in "${sha256sums[@]}"; do printf '\tsha256sums = %s\n' "$s"; done
            echo
            echo "pkgname = $pkgname"
        } > .SRCINFO
    )
fi
echo "AUR package for $VERSION in $OUT (tarball SHA-256 $SHA)"
