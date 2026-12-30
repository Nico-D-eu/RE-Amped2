#!/bin/bash
# Pack RE-Amped2 for Android into an APK, without Gradle: javac, d8, aapt2,
# zipalign and apksigner from the Android SDK.
#
#   android/build_apk.sh BUILD_DIR SDL2_SOURCE SDL2_PREFIX [OUT.apk]
#   android/build_apk.sh --shell [--kit KIT_DIR] WORK_DIR SDL2_SOURCE SDL2_PREFIX [OUT.apk]
#
# BUILD_DIR    the NDK build of this project (holds libmain.so), e.g.
#                cmake -S . -B build-android -G Ninja -DCMAKE_BUILD_TYPE=Release \
#                  -DCMAKE_TOOLCHAIN_FILE=$NDK/build/cmake/android.toolchain.cmake \
#                  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-29 \
#                  -DCMAKE_FIND_ROOT_PATH=$SDL2_PREFIX -DSDL2_DIR=$SDL2_PREFIX/lib/cmake/SDL2
# SDL2_SOURCE  the SDL2 source release (its android-project holds the Java)
# SDL2_PREFIX  SDL2 built for arm64-v8a with the same NDK and installed
#
# Needs ANDROID_HOME (or ~/android-sdk) with build-tools;34.0.0 and
# platforms;android-34, and a JDK.
#
# Without --shell the APK has libmain.so in it, built here from the player's
# own disc: for their own devices only. Copy the extracted game/ folder to
# Android/data/org.reamped2.app/files/game, or give it a pack.
#
# --shell makes the app for the releases page (docs/android.md): no
# libmain.so, nothing of the game. It is refused if anything but the app's
# own files would go in.
#
# --kit KIT_DIR (from tools/android/make_kit.sh) puts in what the app builds
# the game with on the device, from the player's disc image. An app without it
# only takes a pack made on a PC (tools/android/make_pack.py).
#
# TEST_PACKAGE=org.reamped2.app.test TEST_LABEL="RE-Amped2 test" makes an app
# that installs beside the real one, for trying things out.
#
# Signing: the debug key made on first use (~/.android/debug.keystore), fine
# for sideloading, or for a release the project's own key:
#   RE_AMPED2_KEYSTORE=/path/release.keystore RE_AMPED2_KEY_ALIAS=re-amped2
# with the password asked for, or in RE_AMPED2_KEYSTORE_PASS. Android only
# updates an app signed with the same key, so that key must never be lost.
#
# SAVE_DOOR=/path/RecompSaveDoor.java adds RecompLauncher's Save Door (cloud
# saves). The file is theirs and is not in this repository.
set -euo pipefail
SHELL_ONLY=
KIT=
while :; do
    case "${1:-}" in
        --shell) SHELL_ONLY=1; shift ;;
        --kit) KIT=$(realpath "$2"); shift 2 ;;
        *) break ;;
    esac
done
[ -z "$SHELL_ONLY" ] || mkdir -p "$1"
BUILD=$(realpath "$1"); SDLSRC=$(realpath "$2"); SDLPRE=$(realpath "$3")
OUT=$(realpath -m "${4:-$BUILD/RE-Amped2.apk}")
SDK=${ANDROID_HOME:-$HOME/android-sdk}
BT=$SDK/build-tools/34.0.0
JAR=$SDK/platforms/android-34/android.jar
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
W=$BUILD/apk-staging
rm -rf "$W"; mkdir -p "$W/classes" "$W/lib/arm64-v8a"

[ -n "$SHELL_ONLY" ] || [ -f "$BUILD/libmain.so" ] || { echo "no $BUILD/libmain.so: build the project with the NDK first" >&2; exit 1; }

echo "Java: SDL's activity and the app's own"
cp "$HERE/AndroidManifest.xml" "$W/AndroidManifest.xml"
DOOR=()
if [ -n "${SAVE_DOOR:-}" ]; then
    python3 "$HERE/save_door.py" "$W/AndroidManifest.xml"
    DOOR=("$SAVE_DOOR")
fi
javac -nowarn -source 8 -target 8 -cp "$JAR" -d "$W/classes" \
    $(find "$SDLSRC/android-project/app/src/main/java" "$HERE/java" -name '*.java') "${DOOR[@]}" 2>&1 | grep -v "^warning\|^Note:" || true
"$BT/d8" --release --min-api 29 --lib "$JAR" --output "$W" $(find "$W/classes" -name '*.class')

echo "Manifest, icon and native libraries"
# The launcher icon (android/res, made from branding/RE-Amped2.ico).
"$BT/aapt2" compile --dir "$HERE/res" -o "$W/res.zip"
RENAME=()
if [ -n "${TEST_PACKAGE:-}" ]; then
    RENAME=(--rename-manifest-package "$TEST_PACKAGE")
    sed -i "s/android:label=\"RE-Amped2\"/android:label=\"${TEST_LABEL:-RE-Amped2 test}\"/" "$W/AndroidManifest.xml"
fi
"$BT/aapt2" link -o "$W/base.apk" --manifest "$W/AndroidManifest.xml" -I "$JAR" \
    --min-sdk-version 29 --target-sdk-version 34 "${RENAME[@]}" "$W/res.zip"
[ -n "$SHELL_ONLY" ] || cp "$BUILD/libmain.so" "$W/lib/arm64-v8a/"
cp "$SDLPRE/lib/libSDL2.so" "$W/lib/arm64-v8a/"
if [ -n "$KIT" ]; then
    cp "$KIT"/lib/{libllvm,libpyrun,libpython3.14}.so "$W/lib/arm64-v8a/"
    mkdir -p "$W/assets"; cp "$KIT/kit.zip" "$W/assets/"
    python3 -c 'import sys, zipfile; sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read("manifest.txt"))' \
        "$KIT/kit.zip" > "$W/assets/kit.txt"
fi
# Python's zipfile rather than zip(1), which many systems lack.
python3 - "$W" <<'PY'
import os, sys, zipfile
w = sys.argv[1]
with zipfile.ZipFile(os.path.join(w, "base.apk"), "a", zipfile.ZIP_DEFLATED) as z:
    z.write(os.path.join(w, "classes.dex"), "classes.dex")
    for name in sorted(os.listdir(os.path.join(w, "lib", "arm64-v8a"))):
        z.write(os.path.join(w, "lib", "arm64-v8a", name), "lib/arm64-v8a/" + name)
    if os.path.isdir(os.path.join(w, "assets")):
        z.write(os.path.join(w, "assets", "kit.txt"), "assets/kit.txt")
        z.write(os.path.join(w, "assets", "kit.zip"), "assets/kit.zip", zipfile.ZIP_STORED)
PY

echo "Align and sign"
"$BT/zipalign" -f -p 4 "$W/base.apk" "$W/aligned.apk"
if [ -n "$SHELL_ONLY" ]; then
    # What goes on the releases page: SDL, the app and the build kit, and
    # nothing else. In the kit: no program off the disc, no C made from it.
    python3 - "$W/aligned.apk" <<'PY'
import io, sys, zipfile
apk = zipfile.ZipFile(sys.argv[1])
lib = "lib/arm64-v8a/"
own = {"AndroidManifest.xml", "classes.dex", "resources.arsc", lib + "libSDL2.so"}
kit = {lib + "libllvm.so", lib + "libpyrun.so", lib + "libpython3.14.so", "assets/kit.zip", "assets/kit.txt"}
names = set(apk.namelist())
extra = [n for n in names - own - kit if not n.startswith("res/")]
if extra or lib + "libSDL2.so" not in names or (names & kit and not kit <= names):
    sys.exit("not only the app's own files, or half a kit: %s" % (extra or sorted(names & kit)))
if "assets/kit.zip" in names:
    z = zipfile.ZipFile(io.BytesIO(apk.read("assets/kit.zip")))
    bad = [i.filename for i in z.infolist()
           if i.filename.lower().endswith((".xbe", ".iso", ".gfx", ".res", ".xpr")) or "/gen/" in i.filename
           or b"XBEH" == z.open(i).read(4)]
    if bad:
        sys.exit("files of the game in the kit: %s" % bad)
PY
fi
if [ -n "${RE_AMPED2_KEYSTORE:-}" ]; then
    PASS=(); [ -z "${RE_AMPED2_KEYSTORE_PASS:-}" ] || PASS=(--ks-pass env:RE_AMPED2_KEYSTORE_PASS)
    "$BT/apksigner" sign --ks "$RE_AMPED2_KEYSTORE" --ks-key-alias "${RE_AMPED2_KEY_ALIAS:-re-amped2}" \
        "${PASS[@]}" --out "$OUT" "$W/aligned.apk"
    "$BT/apksigner" verify --print-certs "$OUT" | head -3; ls -la "$OUT"
    exit 0
fi
KS=$HOME/.android/debug.keystore
if [ ! -f "$KS" ]; then
    mkdir -p "$(dirname "$KS")"
    keytool -genkeypair -keystore "$KS" -storepass android -keypass android \
        -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
        -dname "CN=Android Debug,O=Android,C=US" >/dev/null
fi
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
    --out "$OUT" "$W/aligned.apk"
"$BT/apksigner" verify "$OUT" && ls -la "$OUT"
