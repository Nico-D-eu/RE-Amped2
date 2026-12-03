#!/usr/bin/env bash
# RE-Amped2-Prepare for Linux: RecompLauncher's "prepare" step, the
# counterpart of RE-Amped2-Prepare.exe on Windows (installer/src/Headless.cs).
# package.sh puts it at the top of RE-Amped2-v<version>-Linux-x64.tar.gz as
# RE-Amped2-Prepare, beside recomplauncher.json, install.sh and the sources.
#
#   ./RE-Amped2-Prepare --prepare [--game=<disc image>] --dir <folder>
#                       [--menus] [--look] [--accept-tools]
#
# It runs install.sh into <folder> (the launcher's {install}, the folder the
# tarball was unpacked to), without asking anything and without the
# applications-menu entry: the game is started from the launcher. Without
# --game it builds again from <folder>/game (keeps_copy: an update).
#
# stdout carries only RecompLauncher's lines ("progress 0.42 Compiling",
# "wrong-input game <reason>"), and on a failure the reason, last.
# install.log in <folder> has everything.
#
# Build tools are never installed on the system from here: that needs the
# administrator (sudo), and a game set up from RecompLauncher must not.
# When some are missing:
# - with --accept-tools (the launcher's build-tools tick) portable ones are
#   downloaded into the launcher's data folder ({data}/tools, about 300 MB,
#   1 GB unpacked): a Python (python-build-standalone), then, with it,
#   tools/portable_tools.py: zig as the compiler, CMake, Ninja, a Java
#   runtime and the kit of SDL2, libepoxy and libcrypto. install.sh
#   --tools then builds with them, and later setups (updates) reuse them.
#   No development packages, nothing outside the game's folder: it works on
#   a Steam Deck or an image-based system as on any other;
# - without it, the step stops with code 3 and names the command that
#   installs them.
#
# Exit codes (recomplauncher.json explains them): 0 built or already built,
# 1 bad arguments, 2 not the retail Amped 2, 3 build tools missing,
# 4 the build failed, 10 no game files to build again from.
set -uo pipefail

HERE=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)
GAME='' DIR='' MENUS=0 LOOK=0 ACCEPT_TOOLS=0
while [ $# -gt 0 ]; do
    case "$1" in
        --prepare) ;;
        --accept-tools) ACCEPT_TOOLS=1 ;;
        --game=*) GAME=${1#--game=} ;;
        --game) GAME=${2:-}; shift ;;
        --dir=*) DIR=${1#--dir=} ;;
        --dir) DIR=${2:-}; shift ;;
        --menus) MENUS=1 ;;
        --look) LOOK=1 ;;
        *) echo "Unknown argument: $1" >&2
           echo "Usage: RE-Amped2-Prepare --prepare [--game=<disc image>] --dir <folder> [--menus] [--look] [--accept-tools]" >&2
           exit 1 ;;
    esac
    shift
done
[ -n "$DIR" ] || { echo "No --dir given." >&2; exit 1; }
DIR=$(realpath -m "$DIR")

progress() { printf 'progress %s %s\n' "$1" "$2"; }

# The build marker, as on Windows: the sources (manifest.txt) and options of
# the finished build, in the launcher's data folder. The same again means
# this release is already built here.
DATA=${RECOMPLAUNCHER_DATA:-$DIR/recompdata}
MARKER="$DATA/re-amped2-build.txt"
STAMP="$(cat "$HERE/manifest.txt" 2>/dev/null)
menus=$MENUS
look=$LOOK"
if [ -x "$DIR/RE-Amped2" ] && [ -f "$MARKER" ] && [ "$(cat "$MARKER")" = "$STAMP" ]; then
    progress 1 "Already built"
    exit 0
fi
rm -f "$MARKER"

args=(--no-menu-entry)
[ "$MENUS" = 1 ] || args+=(--no-menus)
[ "$LOOK" = 1 ] || args+=(--no-look)
if [ -n "$GAME" ]; then
    progress 0 "Checking the disc image"
    args+=("$GAME" "$DIR")
else
    progress 0 "Checking the game files in the folder"
    if [ ! -f "$DIR/game/default.xbe" ]; then
        echo "No game files in $DIR/game to build again from. Set up again with your disc image."
        exit 10
    fi
    args+=(--rebuild "$DIR")
fi

# install.sh's stages, by their share of the time.
stage_progress() {
    case "$1" in
        "Build tools") echo "0.01 Looking for the build tools" ;;
        "Disc") if [ -n "$GAME" ]; then echo "0.03 Unpacking the disc image"
                else echo "0.03 Checking the game files"; fi ;;
        "Recompiler") echo "0.06 Setting up the recompiler" ;;
        "Translate"*) echo "0.10 Translating the game's code" ;;
        "Compile"*) echo "0.30 Compiling the game (10 to 30 minutes)" ;;
        "RE-Amped2 menus") echo "0.88 Building the RE-Amped2 menus" ;;
        "Developer challenges") echo "0.94 Adding the developer challenges" ;;
        "Finish") echo "0.97 Finishing" ;;
    esac
}

# RecompLauncher stops a step that prints nothing for an hour: the stage
# line again every five minutes while a long one runs.
STATE=$(mktemp)
trap 'rm -f "$STATE"; kill "$beat" 2>/dev/null' EXIT
echo "0.01 Looking for the build tools" > "$STATE"
( while sleep 300; do read -r f t < "$STATE" && progress "$f" "$t"; done ) &
beat=$!

# The portable tools (see the top). Python 3.13 from python-build-standalone,
# pinned; the rest is pinned in portable_tools.py.
TOOLS="$DATA/tools"
PY_URL=https://github.com/astral-sh/python-build-standalone/releases/download/20261020/cpython-3.13.16%2B20261020-x86_64-unknown-linux-gnu-install_only.tar.gz
PY_SHA=0ad293ecda8ea93a28e4a6b5e9cc20ae74be15aafed75be04418b8f82bd0d0da
download() {   # download URL FILE
    if command -v curl >/dev/null; then curl -fsSL -o "$2" "$1"
    elif command -v wget >/dev/null; then wget -q -O "$2" "$1"
    else return 1; fi
}
fetch_tools() {
    mkdir -p "$TOOLS" || return 1
    progress 0.01 "Downloading the build tools into the game's folder (about 300 MB)"
    echo "0.01 Downloading the build tools into the game's folder" > "$STATE"
    if [ ! -x "$TOOLS/python/bin/python3" ]; then
        download "$PY_URL" "$TOOLS/python.tar.gz" || return 1
        echo "$PY_SHA  $TOOLS/python.tar.gz" | sha256sum -c --quiet >/dev/null 2>&1 || return 1
        rm -rf "$TOOLS/python"
        tar -xzf "$TOOLS/python.tar.gz" -C "$TOOLS" || return 1    # -> python/
        rm -f "$TOOLS/python.tar.gz"
    fi
    local l st=1
    while IFS= read -r l; do
        case "$l" in "== fetch exit "*) st=${l#== fetch exit }; continue ;; esac
        echo "$l" >> "$TOOLS/fetch.log"
        case "$l" in progress\ *) progress 0.02 "Downloading the build tools: ${l#progress }" ;; esac
    done < <("$TOOLS/python/bin/python3" -I "$HERE/amped2/tools/portable_tools.py" "$TOOLS" 2>&1; echo "== fetch exit $?")
    [ "$st" = 0 ] || return 1
    touch "$TOOLS/.complete"
}

run_install() {
last='' rc=4
while IFS= read -r line; do
    line=${line%$'\r'}
    if [[ "$line" =~ ^==\ exit\ ([0-9]+)\ ==$ ]]; then
        rc=${BASH_REMATCH[1]}
    elif [[ "$line" =~ ^==\ (.*)\ ==$ ]]; then
        p=$(stage_progress "${BASH_REMATCH[1]}")
        if [ -n "$p" ]; then
            echo "$p" > "$STATE"
            progress "${p%% *}" "${p#* }"
        fi
    fi
    case "$line" in
        FAILED:*) last=${line#FAILED: } ;;
        "Missing: "*|"  sudo "*|"  "*apt-get*|"  "*pacman*|"  "*dnf*) echo "$line" >> "$STATE.hint" ;;
    esac
done < <(bash "$HERE/install.sh" "$@" "${args[@]}" 2>&1 </dev/null; echo "== exit $? ==")
}

if [ -f "$TOOLS/.complete" ]; then
    run_install --tools="$TOOLS"
else
    run_install
    if [ "$rc" = 3 ] && [ "$ACCEPT_TOOLS" = 1 ]; then
        rm -f "$STATE.hint"
        if ! fetch_tools; then
            echo "The build tools couldn't be downloaded into $TOOLS (see fetch.log there). Check the internet connection and that the game's drive has 1.5 GB free, then set up again."
            exit 3
        fi
        run_install --tools="$TOOLS"
    fi
fi

case "$rc" in
    0)
        mkdir -p "$DATA" && printf '%s' "$STAMP" > "$MARKER"
        progress 1 "Done"
        rm -f "$STATE.hint"
        exit 0 ;;
    2)
        printf 'wrong-input game %s\n' "${last:-That is not the retail Amped 2 disc (USA or Europe/Australia).}"
        echo "${last:-That is not the retail Amped 2 disc.}"
        exit 2 ;;
    3)
        [ -f "$STATE.hint" ] && cat "$STATE.hint"
        rm -f "$STATE.hint"
        echo "Build tools are missing. Allow the free build tools on the game's page (they are downloaded into the game's folder), or install them with the command above in a terminal, then set up again."
        exit 3 ;;
    *)
        rm -f "$STATE.hint"
        echo "The build failed: ${last:-see install.log}. The full log is $DIR/install.log."
        exit 4 ;;
esac
