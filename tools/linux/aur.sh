#!/usr/bin/env bash
# aur.sh - The AUR package for a Linux release: PKGBUILD, .SRCINFO and
# re-amped2.install in installer/dist/aur, ready to commit to
# ssh://aur@aur.archlinux.org/re-amped2.git.
#
#   tools/linux/aur.sh installer/dist/RE-Amped2-<version>-linux-source.tar.gz
#   tools/linux/aur.sh --version <version> --sha256 <hash>
#
# The PKGBUILD downloads that tarball from the GitHub release v<version>,
# so it carries the tarball's SHA-256: run this on the very file that is
# uploaded to the release (the Linux workflow does, on its own artifact),
# or give the hash of the published one (the release page lists it, as
# does its .sha256 file). .SRCINFO comes from makepkg where it exists and
# may run (Arch, not as root), else it is written here in the same format.
set -euo pipefail

usage() {
    echo "usage: tools/linux/aur.sh RE-Amped2-<version>-linux-source.tar.gz" >&2
    echo "       tools/linux/aur.sh --version <version> --sha256 <hash>" >&2
    exit 2
}
VERSION=''
SHA=''
if [ "${1:-}" = --version ]; then
    [ $# -eq 4 ] && [ "$3" = --sha256 ] || usage
    VERSION=$2
    SHA=$(echo "$4" | tr 'A-F' 'a-f')
    SHA=${SHA#sha256:}
    [[ "$SHA" =~ ^[0-9a-f]{64}$ ]] || { echo "Not a SHA-256: $4" >&2; exit 1; }
else
    TARBALL=${1:-}
    [ -n "$TARBALL" ] || usage
    [ -f "$TARBALL" ] || { echo "No tarball at $TARBALL" >&2; exit 1; }
    base=$(basename "$TARBALL")
    VERSION=${base#RE-Amped2-}
    VERSION=${VERSION%-linux-source.tar.gz}
    SHA=$(sha256sum "$TARBALL" | cut -d' ' -f1)
fi
[[ "$VERSION" =~ ^[0-9]+(\.[0-9]+)*$ ]] ||
    { echo "Not a release version: $VERSION (expected RE-Amped2-<version>-linux-source.tar.gz)" >&2; exit 1; }
PROJECT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
OUT="$PROJECT/installer/dist/aur"
mkdir -p "$OUT"

sed -e "s/@VERSION@/$VERSION/g" -e "s/@SHA256@/$SHA/g" -e 's/\r$//' \
    "$PROJECT/tools/linux/aur/PKGBUILD.in" > "$OUT/PKGBUILD"
sed -e 's/\r$//' "$PROJECT/tools/linux/aur/re-amped2.install" > "$OUT/re-amped2.install"

# makepkg refuses to run as root (the CI job's container is root here; it
# checks this file against makepkg as a user later).
if command -v makepkg >/dev/null && [ "$(id -u)" != 0 ]; then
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
