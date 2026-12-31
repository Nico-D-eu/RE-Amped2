#!/usr/bin/env python3
"""The last step of make_kit.sh: gather kit.zip and write build.json, the
compiler and linker flags for tools/android/build_game.py. The flags are the
ones CMake gives the same files, so there is no second list to keep up."""
import argparse
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import zipfile
from pathlib import Path

# Python modules the generator has no use for.
PY_SKIP = {"test", "idlelib", "ensurepip", "tkinter", "turtledemo", "turtle.py", "pydoc_data",
           "site-packages", "__pycache__", "sqlite3", "venv", "lib2to3", "unittest"}
PY_LIB_SKIP = re.compile(r"^(_test|xx|_xx|_ssl|_sqlite3|_codecs_(cn|hk|jp|kr|tw|iso2022)|_multibyte|_ctypes_test)")


def main():
    a = argparse.ArgumentParser()
    for n in ("work", "ndk", "sdl", "llvm", "capstone", "pillow", "project", "out"):
        a.add_argument("--" + n, type=Path, required=True)
    a.add_argument("--api", required=True)
    o = a.parse_args()
    w = o.work
    src, build = w / "src", w / "game-build"
    sysroot = o.ndk / "toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr"
    rt = Path(glob.glob(str(o.ndk / "toolchains/llvm/prebuilt/linux-x86_64/lib/clang/*/lib/linux"))[0])
    files = {}                                  # name in the zip -> file or text

    def add(root, name, keep=lambda rel: True):
        root = Path(root)
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root).as_posix()
            if p.is_file() and "__pycache__" not in rel and keep(rel):
                files[f"{name}/{rel}"] = p

    # The project's sources and the toolkit.
    add(src / "amped2/src", "amped2/src", lambda r: not r.startswith("recomp/gen/"))
    add(src / "amped2/config", "amped2/config")
    add(src / "amped2/third_party/rl-achievements/sdk/include", "rl-achievements/include")
    add(src / "xboxrecomp/include", "xboxrecomp/include")
    add(src / "xboxrecomp/src", "xboxrecomp/src", lambda r: r.endswith((".h", ".inc", ".def")))
    files["xboxrecomp/templates/runtime/recomp_types.h"] = src / "xboxrecomp/templates/runtime/recomp_types.h"
    files["xboxrecomp/tools/__init__.py"] = src / "xboxrecomp/tools/__init__.py"
    for t in ("xbe_parser", "disasm", "func_id", "abi_analysis", "recomp"):
        add(src / "xboxrecomp/tools" / t, "xboxrecomp/tools/" + t,
            lambda r: not re.search(r"(^|/)test_", r) and r.endswith((".py", ".txt", ".json")))
    files["manifest.txt"] = src / "manifest.txt"
    files["amped2_version.c"] = build / "amped2_version.c"
    for n in ("build_game.py", "make_mods.py"):
        files[n] = o.project / "tools/android" / n

    # What make_mods.py works with, laid out as in the repository. All of it
    # is the project's own (AGENTS.md); the scripts edit the player's files.
    for n in ("menus", "dev_challenge", "font_pack", "mountain", "blank", "ground", "lamps", "trees"):
        files[f"mods/tools/mods/{n}.py"] = o.project / f"tools/mods/{n}.py"
    for n in ("amped_assets", "archive", "lua50beta", "rui_actions", "string_table", "xboxtex"):
        files[f"mods/tools/assets/{n}.py"] = o.project / f"tools/assets/{n}.py"
    files["mods/tools/bin/unluac-dex.jar"] = w / "unluac-dex.jar"
    add(o.project / "content/dev-challenges", "mods/content/dev-challenges")
    add(o.project / "content/mountains", "mods/content/mountains", lambda r: r.endswith(".json"))
    add(o.project / "branding/pack/textures", "mods/branding/pack/textures")

    # Python and Capstone.
    add(w / "py/prefix/lib/python3.14", "python/lib/python3.14",
        lambda r: r.split("/")[0] not in PY_SKIP and not r.startswith("config-")
        and not (r.startswith("lib-dynload/") and PY_LIB_SKIP.match(r[12:])))
    site = "python/lib/python3.14/site-packages/capstone/"
    # Capstone's Python part names every processor it knows when it starts.
    for p in sorted((w / o.capstone / "capstone").glob("*.py")):
        files[site + p.name] = p
    files[site + "lib/libcapstone.so"] = w / "cs-build/libcapstone.so"

    # NumPy without its tests and what is for building with it, and Pillow.
    site = "python/lib/python3.14/site-packages/"
    add(w / "np", site.rstrip("/"),
        lambda r: r.split("/")[0] in ("numpy", "numpy.libs") and not r.endswith((".pyi", ".a", ".h", ".pxd", ".c"))
        and not re.search(r"(^|/)(tests|f2py|distutils|_pyinstaller)/|_tests\.cpython|/_simd\.cpython", r))
    add(w / o.pillow / "src/PIL", site + "PIL", lambda r: r.endswith(".py"))
    files[site + "PIL/_imaging.so"] = w / "_imaging.so"

    # Headers, link stubs, the compiler's own headers and helper libraries.
    add(sysroot / "include", "sysroot/usr/include",
        lambda r: not r.startswith(("c++/", "vulkan/", "aarch64-linux-android/a.out"))
        and (r.startswith("aarch64-linux-android/") or not re.match(r"(arm|i686|x86_64|riscv64)-?\w*-?linux-android", r)))
    add(w / "llvm-build/lib/clang/21/include", "clang/include",
        lambda r: not re.match(r"(ppc_wrappers|openmp_wrappers|cuda_wrappers|llvm_|hlsl|riscv|avx|amx|sm\w+intrin)", r))
    stubs = sysroot / "lib/aarch64-linux-android" / o.api
    for n in ("crtbegin_so.o", "crtend_so.o", "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
              "libmediandk.so", "libGLESv3.so", "libEGL.so"):
        files["lib/" + n] = stubs / n
    files["lib/libclang_rt.builtins.a"] = rt / "libclang_rt.builtins-aarch64-android.a"
    files["lib/libunwind.a"] = rt / "aarch64/libunwind.a"
    files["lib/libatomic.a"] = rt / "aarch64/libatomic.a"
    files["lib/libSDL2.so"] = o.sdl / "lib/libSDL2.so"
    add(o.sdl / "include", "sdl/include")

    # Flags: what CMake would do, with the places changed.
    db = json.loads(subprocess.run(["ninja", "-C", str(build), "-t", "compdb"], check=True,
                                   capture_output=True, text=True).stdout)
    places = [(str(src / "amped2/third_party/rl-achievements/sdk/include"), "@KIT@/rl-achievements/include"),
              (str(src / "amped2"), "@WORK@/amped2"), (str(src / "xboxrecomp"), "@KIT@/xboxrecomp"),
              (str(o.sdl), "@KIT@/sdl")]

    def moved(s):
        for old, new in places:
            s = s.replace(old, new)
        return s

    flags, listed, gen = [], [], None
    for c in db:
        if "/RE-Amped2.dir/" not in "/" + c["output"] or not c["file"].endswith(".c"):
            continue
        words = shlex.split(c["command"])[1:]
        words = words[:words.index("-MD")]
        # -g: half as slow again, and 100 MB more memory a file.
        words = [moved(x) for x in words if x != "-g" and not re.match(r"-O\d$|--sysroot|-W(?!no)", x)]
        words += ["-O2", "-w", "--sysroot=@KIT@/sysroot", "-resource-dir=@KIT@/clang"]
        if words not in flags:
            flags.append(words)
        k = flags.index(words)
        name = c["file"]
        if name.endswith("/gen/recomp_0000.c"):
            gen = k
        elif name.endswith("amped2_version.c"):
            listed.append(["@KIT@/amped2_version.c", k])
        else:
            listed.append([moved(name), k])
    if gen is None or len(listed) < 5:
        sys.exit("the build description has no game files")
    left = [x for f in flags for x in f if str(w) in x or str(o.ndk) in x]
    if left:
        sys.exit(f"places of this PC in the flags: {left}")

    archives = (w / "archives.txt").read_text().split()
    for p in archives:
        files["lib/" + os.path.basename(p)] = build / p
    # What Clang passes for -shared with the NDK (clang -###), and CMake's.
    link = ["-EL", "--fix-cortex-a53-843419", "-z", "now", "-z", "relro", "-z", "max-page-size=16384",
            "--hash-style=gnu", "--eh-frame-hdr", "--build-id=sha1", "-m", "aarch64linux", "-shared",
            "-Bsymbolic", "-soname", "libmain.so", "--gc-sections", "--no-undefined", "--strip-debug",
            "@KIT@/lib/crtbegin_so.o", "-L@KIT@/lib", "@OBJECTS@", "--start-group",
            *("@KIT@/lib/" + os.path.basename(p) for p in archives), "--end-group",
            "-lSDL2", "-llog", "-landroid", "-lmediandk", "-lGLESv3", "-lEGL", "-latomic", "-ldl", "-lm", "-lc",
            "-lclang_rt.builtins", "-l:libunwind.a", "@KIT@/lib/crtend_so.o"]
    files["build.json"] = json.dumps({"flags": flags, "gen": gen, "files": listed, "link": link}, indent=1)

    # Licences of what the app carries for this.
    files["licenses/LLVM.txt"] = w / o.llvm / "llvm/LICENSE.TXT"
    files["licenses/Python.txt"] = w / "py/prefix/lib/python3.14/LICENSE.txt"
    files["licenses/Capstone.txt"] = w / o.capstone / "LICENSE.TXT"
    numpy_info = next((w / "np").glob("numpy-*.dist-info"))
    add(numpy_info / "licenses", "licenses/NumPy")
    files["licenses/Pillow.txt"] = w / o.pillow / "LICENSE"
    files["licenses/unluac.txt"] = o.project / "licenses/unluac-LICENSE.txt"
    files["licenses/Android-NDK.txt"] = o.ndk / "NOTICE"
    files["licenses/Recomp-Achievements.txt"] = src / "amped2/third_party/rl-achievements/LICENSE"

    # Nothing of the game: neither its program nor C code made from it.
    bad = [n for n in files if n.lower().endswith((".xbe", ".iso")) or "/gen/" in n]
    if bad:
        sys.exit(f"these must not be in a kit: {bad}")
    missing = [n for n, p in files.items() if isinstance(p, Path) and not p.is_file()]
    if missing:
        sys.exit(f"missing: {missing}")
    total = 0
    with zipfile.ZipFile(o.out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        size = sum(p.stat().st_size if isinstance(p, Path) else len(p) for p in files.values())
        z.writestr("kit.json", json.dumps({"files": len(files), "bytes": size}))
        for name, p in sorted(files.items()):
            data = p.read_bytes() if isinstance(p, Path) else p.encode()
            total += len(data)
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
    print(f"{len(files)} files, {total >> 20} MB, {o.out.stat().st_size >> 20} MB packed")


if __name__ == "__main__":
    main()
