#!/usr/bin/env bash
# appimage.sh - Pack RecompLauncher's Linux tarball (package.sh's
# RE-Amped2-v<version>-Linux-x64.tar.gz) as an AppImage beside it:
#
#   tools/linux/appimage.sh installer/dist/RE-Amped2-v<version>-Linux-x64.tar.gz
#     -> installer/dist/RE-Amped2-v<version>-Linux-x64.AppImage (+ .sha256)
#
# The AppImage holds exactly the tarball's files (recomplauncher.json at
# its root, RE-Amped2-Prepare, install.sh, the sources, xdvdfs), plus what
# an AppImage needs: AppRun (tools/linux/AppRun), RE-Amped2.desktop and the
# icon. Like the tarball it holds no game code or data: the game is built
# from the player's disc.
#
# RecompLauncher never runs the AppImage itself: it unpacks it into the
# game's folder ({install}), with APPDIR set to that folder, and goes on as
# with the tarball (prepare.program, then start.program). Run by hand, the
# AppImage's AppRun starts a built game or builds one (AppRun --help).
#
# The AppImage runtime (type2-runtime, MIT; it links libfuse, LGPL-2.1, and
# squashfuse and zstd, BSD) and appimagetool (MIT) are downloaded at fixed
# releases and checked against their SHA-256; neither is in the repository.
# AMPED2_APPIMAGETOOL / AMPED2_APPIMAGE_RUNTIME: use local copies instead
# (still checked).
set -euo pipefail

[ $# -eq 1 ] || { echo "Usage: appimage.sh RE-Amped2-v<version>-Linux-x64.tar.gz" >&2; exit 2; }
TAR=$(realpath "$1")
case "$(basename "$TAR")" in
    RE-Amped2-v*-Linux-x64.tar.gz) ;;
    *) echo "appimage.sh: $TAR is not RecompLauncher's Linux tarball" >&2; exit 2 ;;
esac
PROJECT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
OUT=$(dirname "$TAR")
IMAGE="$(basename "$TAR" .tar.gz).AppImage"
VERSION=$(basename "$TAR" -Linux-x64.tar.gz); VERSION=${VERSION#RE-Amped2-v}

TOOL_URL=https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage
TOOL_SHA=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
RUNTIME_URL=https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64
RUNTIME_SHA=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
fetch() {   # fetch URL SHA FILE [LOCAL]
    if [ -n "${4:-}" ]; then cp "$4" "$3"; else curl -fsSL -o "$3" "$1"; fi
    echo "$2  $3" | sha256sum -c --quiet ||
        { echo "appimage.sh: $(basename "$3") is not the expected build" >&2; exit 1; }
}
fetch "$TOOL_URL" "$TOOL_SHA" "$STAGE/appimagetool" "${AMPED2_APPIMAGETOOL:-}"
fetch "$RUNTIME_URL" "$RUNTIME_SHA" "$STAGE/runtime" "${AMPED2_APPIMAGE_RUNTIME:-}"
chmod 755 "$STAGE/appimagetool"

# The AppDir: the tarball's files at the root, as RecompLauncher unpacks
# them into the game's folder either way.
APPDIR="$STAGE/RE-Amped2.AppDir"
mkdir -p "$APPDIR"
tar -xzf "$TAR" -C "$APPDIR"
[ -f "$APPDIR/recomplauncher.json" ] && [ -x "$APPDIR/RE-Amped2-Prepare" ] ||
    { echo "appimage.sh: no recomplauncher.json or RE-Amped2-Prepare at the top of $TAR" >&2; exit 1; }
install -m 755 "$PROJECT/tools/linux/AppRun" "$APPDIR/AppRun"
sed -i 's/\r$//' "$APPDIR/AppRun"
cat > "$APPDIR/RE-Amped2.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=RE-Amped2
Comment=Amped 2, recompiled for this PC from your own disc
Exec=AppRun
Icon=RE-Amped2
Terminal=false
Categories=Game;
X-AppImage-Version=$VERSION
EOF
if [ -f "$APPDIR/RE-Amped2.png" ]; then
    ln -s RE-Amped2.png "$APPDIR/.DirIcon"
else
    echo "appimage.sh: the tarball has no RE-Amped2.png" >&2; exit 1
fi

# Root-owned, with the files' own modes; zstd, which RecompLauncher unpacks.
# APPIMAGE_EXTRACT_AND_RUN: appimagetool is an AppImage itself, and CI
# runners have no FUSE.
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$STAGE/appimagetool" --no-appstream \
    --runtime-file "$STAGE/runtime" --comp zstd "$APPDIR" "$OUT/$IMAGE"
chmod 755 "$OUT/$IMAGE"
(cd "$OUT" && sha256sum "$IMAGE" | tee "$IMAGE.sha256")
echo "$OUT/$IMAGE: $(du -h "$OUT/$IMAGE" | cut -f1)"
