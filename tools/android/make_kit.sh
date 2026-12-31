#!/usr/bin/env bash
# make_kit.sh - What the Android app needs to build the game on the device
# from the player's disc image (docs/android.md, "Building on the device"):
#
#   lib/libllvm.so          Clang and LLD in one program, for arm64 only
#   lib/libpyrun.so         Python as a program (android/native/pyrun.c)
#   lib/libpython3.14.so    the interpreter
#   kit.zip                 the project's sources, the toolkit's Python tools
#                           and headers, its libraries compiled, Capstone,
#                           Python's library, Android's C headers and link
#                           stubs, NumPy, Pillow, unluac and the project's mod
#                           scripts and art, and the licences
#
#   tools/android/make_kit.sh TOOLKIT SDL2_PREFIX WORK_DIR OUT_DIR
#
# TOOLKIT      the xboxrecomp checkout installer/toolkit.ref names
# SDL2_PREFIX  SDL2 for arm64-v8a, as for the APK
# WORK_DIR     kept between runs: LLVM takes most of an hour the first time.
#              On a Linux file system, not under /mnt.
#
# On Linux or WSL, with the NDK in ANDROID_HOME (or ~/android-sdk), cmake,
# ninja, a C++ compiler and Python 3. Nothing of the game goes in or is
# needed: the C code made from the disc is stood in for by an empty file.
# android/build_apk.sh --kit OUT_DIR puts the result in the app.
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
TOOLKIT=$(realpath "$1"); SDLPRE=$(realpath "$2")
mkdir -p "$3" "$4"; WORK=$(realpath "$3"); OUT=$(realpath "$4")
SDK=${ANDROID_HOME:-$HOME/android-sdk}
NDK=${ANDROID_NDK:-$SDK/ndk/27.2.12479018}
API=29
JOBS=${JOBS:-$(nproc)}

LLVM_V=21.1.8
LLVM_URL=https://github.com/llvm/llvm-project/releases/download/llvmorg-$LLVM_V/llvm-project-$LLVM_V.src.tar.xz
LLVM_SHA=4633a23617fa31a3ea51242586ea7fb1da7140e426bd62fc164261fe036aa142
PY_V=3.14.11
PY_URL=https://www.python.org/ftp/python/$PY_V/python-$PY_V-aarch64-linux-android.tar.gz
PY_SHA=7d4ee7897a964d7045a4f0938d19491583a5e747165d69ad25dfa038189e8ab4
CS_V=5.0.7
CS_URL=https://files.pythonhosted.org/packages/source/c/capstone/capstone-$CS_V.tar.gz
CS_SHA=796bdd69b05fa124fc2aa2e74b9a0b3d4c4e7f3e02add5e583cf2f3bca282ede

# For the menus, look, challenges and mountains (tools/android/make_mods.py).
NP_WHL=numpy-2.6.0-cp314-cp314-android_24_arm64_v8a.whl
NP_URL=https://files.pythonhosted.org/packages/58/26/2a334a14fd138a70976ebc993f5c747d54ffa6db5590a4a86aca3bb44b06/$NP_WHL
NP_SHA=e7ca67e18331d800bae6414d945db97617af1df4f6cc2de65ef550771cad80b8
PIL_V=13.0.0
PIL_URL=https://files.pythonhosted.org/packages/source/p/pillow/pillow-$PIL_V.tar.gz
PIL_SHA=cdcd1ba258178f7356d74170c9a81ba4eab6a5d55748bc402a5a2a6fe6be3510
UNLUAC_URL=https://downloads.sourceforge.net/project/unluac/Unstable/unluac_2025_12_23.jar
UNLUAC_SHA=98be0fa84ac73ca66dce2842a2e4512226f4c611b6500dc96415571fc5538fcc     # as tools/linux/package.sh

mkdir -p "$WORK/dl" "$OUT/lib"
fetch() {   # URL SHA256
    local f="$WORK/dl/${1##*/}"
    [ -f "$f" ] || curl -fsSL -o "$f" "$1"
    echo "$2  $f" | sha256sum -c --quiet || { echo "${1##*/}: wrong SHA-256" >&2; exit 1; }
}
echo "Sources"
fetch "$LLVM_URL" "$LLVM_SHA"; fetch "$PY_URL" "$PY_SHA"; fetch "$CS_URL" "$CS_SHA"
fetch "$NP_URL" "$NP_SHA"; fetch "$PIL_URL" "$PIL_SHA"; fetch "$UNLUAC_URL" "$UNLUAC_SHA"
cd "$WORK"
[ -d "llvm-project-$LLVM_V.src/lld" ] || tar xf "dl/llvm-project-$LLVM_V.src.tar.xz" \
    "llvm-project-$LLVM_V.src"/{llvm,clang,cmake,third-party,libunwind,lld}
[ -d py ] || { mkdir py.part; tar xf "dl/${PY_URL##*/}" -C py.part; mv py.part py; }
[ -d "capstone-$CS_V" ] || tar xf "dl/capstone-$CS_V.tar.gz"
[ -d "pillow-$PIL_V" ] || tar xf "dl/pillow-$PIL_V.tar.gz" "pillow-$PIL_V"/{src,setup.py,LICENSE}
rm -rf np; mkdir np; python3 -I -m zipfile -e "dl/$NP_WHL" np

NDK_CMAKE=(-G Ninja "-DCMAKE_TOOLCHAIN_FILE=$NDK/build/cmake/android.toolchain.cmake"
           -DANDROID_ABI=arm64-v8a "-DANDROID_PLATFORM=android-$API" -DCMAKE_BUILD_TYPE=Release)
PAGES=-Wl,-z,max-page-size=16384     # phones with 16 KB pages

echo "Clang and LLD (the long step the first time)"
if [ ! -f llvm-build/build.ninja ]; then
    # One program (LLVM's "driver" build) with only the two tools in it.
    OFF=()
    for t in BUGPOINT LLI OPT LLC DSYMUTIL LLVM_MCA LLVM_LTO LLVM_LTO2 LLVM_EXEGESIS LLVM_PDBUTIL \
             LLVM_REDUCE LLVM_PROFGEN LLVM_PROFDATA LLVM_COV LLVM_XRAY LLVM_DWARFDUMP LLVM_DWP \
             LLVM_GSYMUTIL LLVM_IFS LLVM_LIBTOOL_DARWIN LLVM_LIPO LLVM_ML LLVM_MT LLVM_NM \
             LLVM_OBJCOPY LLVM_OBJDUMP LLVM_RC LLVM_READOBJ LLVM_READTAPI LLVM_SIZE LLVM_SYMBOLIZER \
             LLVM_CXXFILT LLVM_AR LLVM_DEBUGINFOD LLVM_DEBUGINFOD_FIND SANCOV LLVM_CGDATA; do
        OFF+=("-DLLVM_TOOL_${t}_BUILD=OFF")
    done
    cmake -S "llvm-project-$LLVM_V.src/llvm" -B llvm-build "${NDK_CMAKE[@]}" -DANDROID_STL=c++_static \
        "-DLLVM_ENABLE_PROJECTS=clang;lld" -DLLVM_TARGETS_TO_BUILD=AArch64 \
        "-DLLVM_DEFAULT_TARGET_TRIPLE=aarch64-linux-android$API" "-DLLVM_HOST_TRIPLE=aarch64-linux-android$API" \
        -DLLVM_TOOL_LLVM_DRIVER_BUILD=ON -DLLVM_ENABLE_ASSERTIONS=OFF -DLLVM_ENABLE_ZLIB=OFF \
        -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_LIBXML2=OFF -DLLVM_ENABLE_LIBEDIT=OFF -DLLVM_ENABLE_LIBPFM=OFF \
        -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF \
        -DLLVM_INCLUDE_DOCS=OFF -DLLVM_ENABLE_BINDINGS=OFF -DLLVM_ENABLE_PLUGINS=OFF -DCLANG_PLUGIN_SUPPORT=OFF \
        -DCLANG_ENABLE_STATIC_ANALYZER=OFF -DCLANG_ENABLE_ARCMT=OFF -DCLANG_ENABLE_OBJC_REWRITER=OFF \
        -DCLANG_BUILD_EXAMPLES=OFF -DLLVM_ENABLE_PIC=ON -DLLVM_PARALLEL_LINK_JOBS=1 \
        "-DCMAKE_EXE_LINKER_FLAGS=-Wl,--gc-sections $PAGES -s" "${OFF[@]}" > llvm-config.log
fi
ninja -C llvm-build -j "$JOBS" llvm-driver clang-resource-headers > llvm-build.log ||
    { tail -20 llvm-build.log >&2; exit 1; }
cp llvm-build/bin/llvm "$OUT/lib/libllvm.so"

echo "Capstone and Python"
cmake -S "capstone-$CS_V/src" -B cs-build "${NDK_CMAKE[@]}" -DBUILD_SHARED_LIBS=ON \
    -DCAPSTONE_ARCHITECTURE_DEFAULT=OFF -DCAPSTONE_X86_SUPPORT=ON -DCAPSTONE_BUILD_CSTOOL=OFF \
    -DCAPSTONE_BUILD_TESTS=OFF "-DCMAKE_SHARED_LINKER_FLAGS=$PAGES -s" > cs-config.log
ninja -C cs-build > cs-build.log
CC=$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android$API-clang
# It finds Python beside itself, also where the loader ignores LD_LIBRARY_PATH.
"$CC" -O2 -s $PAGES -Wl,-rpath,'$ORIGIN' "$HERE/android/native/pyrun.c" -L py/prefix/lib -lpython3.14 -o "$OUT/lib/libpyrun.so"
cp py/prefix/lib/libpython3.14.so "$OUT/lib/"
"$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip" "$OUT/lib/libpython3.14.so"

echo "Pillow's core, and unluac for Android"
# The parts the scripts use: images in memory and PNG. Its setup.py has the list.
PIL_SRC=$(python3 - "pillow-$PIL_V/setup.py" <<'EOF'
import ast, sys
lists = {}
for n in ast.parse(open(sys.argv[1]).read()).body:
    if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("_IMAGING", "_LIB_IMAGING"):
        lists[n.targets[0].id] = ast.literal_eval(n.value)
print(*["src/_imaging.c", "src/libImaging/Mode.c"] + [f"src/{n}.c" for n in lists["_IMAGING"]]
      + [f"src/libImaging/{n}.c" for n in lists["_LIB_IMAGING"]])
EOF
)
# shellcheck disable=SC2086
(cd "pillow-$PIL_V" && "$CC" -O2 -fPIC -shared -s $PAGES -Wl,--no-undefined -DHAVE_LIBZ "-DPILLOW_VERSION=\"$PIL_V\"" \
    -I../py/prefix/include/python3.14 $PIL_SRC -L../py/prefix/lib -lpython3.14 -lz -lm -o ../_imaging.so)
"$SDK/build-tools/34.0.0/d8" --release --min-api $API --lib "$SDK/platforms/android-34/android.jar" \
    --output unluac-dex.jar "dl/${UNLUAC_URL##*/}"

echo "The toolkit's libraries and the compiler flags, from the project's own CMake build"
rm -rf src; mkdir -p src/amped2/src/recomp/gen
cp -r "$HERE"/{CMakeLists.txt,cmake,config} src/amped2/
cp "$HERE"/src/*.[ch] src/amped2/src/
[ -d "$HERE/third_party/rl-achievements/sdk" ] || python3 "$HERE/tools/fetch_rl_achievements.py"
mkdir -p src/amped2/third_party; cp -r "$HERE/third_party/rl-achievements" src/amped2/third_party/
mkdir src/xboxrecomp; cp -r "$TOOLKIT"/{CMakeLists.txt,include,src,templates,tools} src/xboxrecomp/
find src/xboxrecomp/tools -name output -type d -prune -exec rm -rf {} +
echo "/* stands in for the C code made from the disc */" > src/amped2/src/recomp/gen/recomp_0000.c
# Git for Windows' worktrees can't be read from WSL: the versions may be given.
echo "amped2=${AMPED2_REF:-$(git -C "$HERE" rev-parse --short HEAD)}" > src/manifest.txt
echo "xboxrecomp=${TOOLKIT_REF:-$(git -C "$TOOLKIT" rev-parse --short HEAD)}" >> src/manifest.txt
cmake -S src/amped2 -B game-build "${NDK_CMAKE[@]}" "-DCMAKE_FIND_ROOT_PATH=$SDLPRE" \
    "-DSDL2_DIR=$SDLPRE/lib/cmake/SDL2" "-DXBOXRECOMP_DIR=$WORK/src/xboxrecomp" > game-config.log
ninja -C game-build -t targets all | sed -n 's/^\([^ ]*\.a\): C_STATIC.*/\1/p' | grep -v "/test" > archives.txt
xargs ninja -C game-build < archives.txt > game-build.log || { tail -20 game-build.log >&2; exit 1; }

echo "kit.zip"
python3 "$HERE/tools/android/make_kit.py" --work "$WORK" --ndk "$NDK" --sdl "$SDLPRE" --api "$API" \
    --llvm "llvm-project-$LLVM_V.src" --capstone "capstone-$CS_V" --pillow "pillow-$PIL_V" --project "$HERE" --out "$OUT/kit.zip"
ls -la "$OUT" "$OUT/lib"
