#!/usr/bin/env python3
"""Fetch the build tools RE-Amped2 needs into one folder, with no installer
and no administrator rights: for a game set up from RecompLauncher, which
must never ask for elevation (installer/src/Toolchain.cs runs this when
RECOMPLAUNCHER=1 and the player allowed the tools).

    python portable_tools.py DEST [--only msvc,cmake,ninja,java] [--list]

DEST gets:
  msvc/      Microsoft's C/C++ compiler (x64) and the Windows SDK, straight
             from the Visual Studio 2022 channel manifest: the compiler
             packages are zips (.vsix), the SDK's MSIs are unpacked with
             `msiexec /a` (an administrative extraction: no elevation).
             Every file is checked against the SHA-256 the manifest gives.
             msvc/env.txt lists PATH, INCLUDE and LIB for a build.
  cmake/     CMake (Kitware's portable zip)
  ninja.exe  Ninja (CMake's generator here: there is no Visual Studio)
  java/      a Java runtime for the menu mod (Eclipse Temurin JRE)
Python itself comes first, from python.org's NuGet package (Toolchain.cs),
since this script needs one to run.

On Linux (tools/linux/launcher-prepare.sh, which first fetches a Python
from python-build-standalone) DEST gets instead:
  zig/       zig, whose `zig cc` is Clang with its own glibc headers and
             libraries: the compiler, targeting glibc 2.31; bin/cc, bin/ar
             and bin/ranlib are wrappers around it
  cmake/     CMake (Kitware's Linux tarball), ninja (one file)
  java/      a Java runtime for the menu mod (Eclipse Temurin JRE)
  kit/       the libraries the game links against (SDL2, libepoxy,
             libcrypto) with their headers and a pkg-config:
             tools/linux/build-kit.sh makes it; AMPED2_LINUX_KIT_URL (a
             URL or a local file) replaces the published one, for tests
install.sh --tools DEST then builds with them, no development packages
needed (installer/README.md, "Build tools on Linux").

The pinned downloads (CMake, Ninja, Java) are checked against fixed
SHA-256 hashes. A part that is already complete (its .done marker) is kept,
so a rebuild after an update downloads nothing.

Microsoft's tools are under the Visual Studio Build Tools licence, which
the player accepts in RecompLauncher (the tools option's licence tick)
before this runs; vctip.exe, the compiler's telemetry helper, is left out.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

CHANNEL = "https://aka.ms/vs/17/release/channel"   # Visual Studio 2022, release
HOST = TARGET = "x64"

LINUX = sys.platform.startswith("linux")
GLIBC_TARGET = "x86_64-linux-gnu.2.31"     # the kit's glibc; any newer system runs it

# Linux: tarballs (zip for Ninja), one folder at the top unless noted.
PINNED_LINUX = {
    "zig": ("https://ziglang.org/download/0.14.1/zig-x86_64-linux-0.14.1.tar.xz",
            "24aeeec8af16c381934a6cd7d95c807a8cb2cf7df9fa40d359aa884195c4716c"),
    "cmake": ("https://github.com/Kitware/CMake/releases/download/v3.31.10/cmake-3.31.10-linux-x86_64.tar.gz",
              "3cb3dd247b6a1de2d0f4b20c6fd4326c9024e894cebc9dc8699758887e566ca7"),
    "ninja": ("https://github.com/ninja-build/ninja/releases/download/v1.12.1/ninja-linux.zip",
              "6f98805688d19672bd699fbbfa2c2cf0fc054ac3df1f0e6a47664d963d530255"),
    "java": ("https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.9%2B10/"
             "OpenJDK21U-jre_x64_linux_hotspot_21.0.9_10.tar.gz",
             "aeab55d064a1a27a3744b0880b9b414077b4ed2b1790817eea3df60aec946431"),
    # tools/linux/build-kit.sh's output, a release of the toolkit fork: a
    # release in RE-Amped2's own repository could become its "latest", which
    # is what RecompLauncher installs.
    "kit": ("https://github.com/Nico-D-eu/xboxrecomp/releases/download/linux-kit-1/"
            "re-amped2-kit-1-glibc2.31-x86_64.tar.xz",
            "bce5c271796ec7625cab98e5f06b47302756ea50a2ac7dd16fb66bd263d189f0"),
}
KIT_PREFIX = "/opt/re-amped2-kit"           # where build-kit.sh built it

PINNED = {
    "cmake": ("https://github.com/Kitware/CMake/releases/download/v3.31.10/cmake-3.31.10-windows-x86_64.zip",
              "13d1a463d7130df5339baedd63d8ae990aaf385062b2f42f372796143ae94086"),
    "ninja": ("https://github.com/ninja-build/ninja/releases/download/v1.12.1/ninja-win.zip",
              "f550fec705b6d6ff58f2db3c374c2277a37691678d6aba463adcbb129108467a"),
    "java": ("https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.9%2B10/"
             "OpenJDK21U-jre_x64_windows_hotspot_21.0.9_10.zip",
             "39c5e23f3ce4d420663afba8ffde28034b72e2b3e240943dc2321bc1f912eef9"),
}

# The Windows SDK MSIs a desktop x64 build needs (headers of every
# architecture: some x64 headers live in the "x86" ones).
SDK_MSIS = [
    "Windows SDK for Windows Store Apps Tools-x86_en-us.msi",
    "Windows SDK for Windows Store Apps Headers-x86_en-us.msi",
    # Most of Include\<ver>\shared (winapifamily.h, ...) is in these.
    "Windows SDK for Windows Store Apps Headers OnecoreUap-x86_en-us.msi",
    "Windows SDK OnecoreUap Headers x64-x86_en-us.msi",
    "Windows SDK OnecoreUap Headers x86-x86_en-us.msi",
    "Windows SDK for Windows Store Apps Libs-x86_en-us.msi",
    "Universal CRT Headers Libraries and Sources-x86_en-us.msi",
    "Windows SDK Desktop Headers x64-x86_en-us.msi",
    "Windows SDK Desktop Headers x86-x86_en-us.msi",
    "Windows SDK Desktop Libs x64-x86_en-us.msi",
]


def say(*a):
    print(*a, flush=True)


def fetch(url, sha256=None, dest=None):
    """Download url (to dest, or into memory), checking sha256 if given."""
    req = urllib.request.Request(url.replace(" ", "%20"), headers={"User-Agent": "RE-Amped2-setup"})
    h = hashlib.sha256()
    out = open(dest, "wb") if dest else io.BytesIO()
    with urllib.request.urlopen(req, timeout=120) as r:
        while True:
            block = r.read(1 << 20)
            if not block:
                break
            h.update(block)
            out.write(block)
    if sha256 and h.hexdigest() != sha256.lower():
        if dest:
            out.close()
            os.remove(dest)
        raise SystemExit(f"Download damaged (SHA-256 mismatch): {url}")
    if dest:
        out.close()
        return dest
    return out.getvalue()


def vernum(s):
    return tuple(int(x) for x in re.findall(r"\d+", s))


def short_dir(dest):
    """A new, empty folder with a short path, for msiexec: under the game
    drive's root if it lets us write there (same drive: the move is a
    rename), else in the user's own temp folder."""
    drive = os.path.splitdrive(os.path.abspath(dest))[0]
    bases = [drive + os.sep] if drive else []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        bases.append(os.path.join(local, "Temp"))
    for base in bases:
        try:
            return tempfile.mkdtemp(prefix="ra2sdk-", dir=base)
        except OSError:
            continue
    return tempfile.mkdtemp(prefix="ra2sdk-")


def done_marker(dest, part):
    return os.path.join(dest, f".{part}.done")


# ── MSVC and the Windows SDK ──────────────────────────────────────────

def vs_packages():
    channel = json.loads(fetch(CHANNEL))
    item = next(i for i in channel["channelItems"] if i["id"] == "Microsoft.VisualStudio.Manifests.VisualStudio")
    manifest = json.loads(fetch(item["payloads"][0]["url"]))
    pkgs = {}
    for p in manifest["packages"]:
        pkgs.setdefault(p["id"].lower(), []).append(p)
    return pkgs


def pick_versions(pkgs):
    msvc, sdk = {}, {}
    for pid in pkgs:
        tail = ".tools.hostx64.targetx64.base"
        if pid.startswith("microsoft.vc.") and pid.endswith(tail) \
                and "premium" not in pid and "preview" not in pid:
            # microsoft.vc.14.44.17.14.tools...: the toolset and its VS release
            v = pid[len("microsoft.vc."):-len(tail)]
            if re.fullmatch(r"[\d.]+", v):
                msvc[v] = pid
        for kit in ("microsoft.visualstudio.component.windows10sdk.",
                    "microsoft.visualstudio.component.windows11sdk."):
            if pid.startswith(kit) and pid.rsplit(".", 1)[1].isdigit():
                sdk[pid.rsplit(".", 1)[1]] = pid
    return max(msvc, key=vernum), max(sdk, key=vernum), sdk


def package(pkgs, pid):
    for p in pkgs.get(pid.lower(), []):
        if p.get("language") in (None, "en-US", "neutral"):
            return p
    raise SystemExit(f"Not in Microsoft's manifest: {pid}")


def fetch_msvc(dest, list_only=False):
    pkgs = vs_packages()
    v, sdkv, sdk = pick_versions(pkgs)
    say(f"MSVC {v}, Windows SDK 10.0.{sdkv}")
    if list_only:
        return
    out = os.path.join(dest, "msvc")
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    total = 0
    # desktop.base has the static C runtime (libcmt, libvcruntime); the
    # import libraries of the DLL one (msvcrt.lib, vcruntime.lib, which /MD
    # links) come in store.base, beside its UWP-only folders.
    for pid in (f"microsoft.vc.{v}.crt.headers.base",
                f"microsoft.vc.{v}.crt.{TARGET}.desktop.base",
                f"microsoft.vc.{v}.crt.{TARGET}.store.base",
                f"microsoft.vc.{v}.tools.host{HOST}.target{TARGET}.base",
                f"microsoft.vc.{v}.tools.host{HOST}.target{TARGET}.res.base"):
        for pl in package(pkgs, pid)["payloads"]:
            data = fetch(pl["url"], pl["sha256"])
            total += len(data)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for name in z.namelist():
                    if not name.startswith("Contents/") or name.endswith("/"):
                        continue
                    path = os.path.join(out, *name[len("Contents/"):].split("/"))
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "wb") as f:
                        f.write(z.read(name))
            say(f"progress MSVC: {pid} ({total >> 20} MB)")

    # The SDK component names a package whose payloads are the installers.
    comp = package(pkgs, sdk[sdkv])
    inst = None
    for dep in comp.get("dependencies", {}):
        p = pkgs.get(dep.lower())
        if p and any(pl["fileName"].replace("\\", "/").startswith("Installers/") for pl in p[0].get("payloads", [])):
            inst = p[0]
            break
    if not inst:
        raise SystemExit("The Windows SDK's installers are not in Microsoft's manifest")
    payloads = {pl["fileName"].replace("\\", "/")[len("Installers/"):]: pl
                for pl in inst["payloads"] if pl["fileName"].replace("\\", "/").startswith("Installers/")}
    work = tempfile.mkdtemp(prefix="sdk-", dir=dest)
    try:
        msis = []
        cabs = set()
        for name in SDK_MSIS:
            pl = payloads.get(name)
            if not pl:
                raise SystemExit(f"Not in the Windows SDK: {name}")
            path = fetch(pl["url"], pl["sha256"], os.path.join(work, name))
            msis.append(path)
            # The cabinets an MSI reads sit beside it under their own names,
            # which are in its Media table: find them in its bytes.
            raw = open(path, "rb").read()
            cabs.update(m.decode() for m in re.findall(rb"[0-9a-f]{32}\.cab", raw))
            total += os.path.getsize(path)
        for cab in sorted(cabs):
            pl = payloads.get(cab)
            if pl:
                fetch(pl["url"], pl["sha256"], os.path.join(work, cab))
                total += os.path.getsize(os.path.join(work, cab))
        say(f"progress Windows SDK: {len(msis)} installers, {len(cabs)} cabinets ({total >> 20} MB)")
        # msiexec can't write paths over 260 characters, and the SDK's
        # C++/WinRT headers run to 121 below the target: a game folder deeper
        # than about 135 characters fails (error 1603). So the MSIs unpack
        # into a short folder, cppwinrt (never used: the game is C) goes, and
        # the rest moves into place.
        stage = short_dir(dest)
        try:
            for path in msis:
                # /a: an administrative install, which only unpacks the files.
                code = subprocess.call(["msiexec.exe", "/a", path, "/quiet", "/qn", f"TARGETDIR={stage}"])
                if code != 0:
                    raise SystemExit(f"msiexec could not unpack {os.path.basename(path)} (code {code})")
            inc = os.path.join(stage, "Windows Kits", "10", "Include")
            for ver in os.listdir(inc):
                shutil.rmtree(os.path.join(inc, ver, "cppwinrt"), ignore_errors=True)
            shutil.move(os.path.join(stage, "Windows Kits"), os.path.join(out, "Windows Kits"))
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    # The extracted layout: VC/Tools/MSVC/<full version>, Windows Kits/10.
    vc = os.path.join(out, "VC", "Tools", "MSVC")
    full = max(os.listdir(vc), key=vernum)
    kits = os.path.join(out, "Windows Kits", "10")
    sdkfull = max((d for d in os.listdir(os.path.join(kits, "Include")) if d[0].isdigit()), key=vernum)
    tools = os.path.join(vc, full)
    bindir = os.path.join(tools, "bin", f"Host{HOST}", TARGET)
    tip = os.path.join(bindir, "vctip.exe")
    if os.path.exists(tip):
        os.remove(tip)                       # telemetry, not needed to build
    # What an x64 desktop build never reads: the other processors' libraries
    # and tools, redistributables, sources (about 580 MB of 1.5 GB).
    junk = [os.path.join(kits, d) for d in ("Catalogs", "DesignTime", "Redist", "Source")]
    for arch in ("x86", "arm", "arm64"):
        junk += [os.path.join(kits, "Lib", sdkfull, sub, arch) for sub in ("ucrt", "um", "ucrt_enclave")]
        junk.append(os.path.join(kits, "bin", sdkfull, arch))
    junk.append(os.path.join(kits, "Lib", sdkfull, "ucrt_enclave"))
    junk += [os.path.join(tools, "lib", TARGET, d) for d in ("store", "uwp", "enclave", "onecore")]
    for path in junk:
        shutil.rmtree(path, ignore_errors=True)
    rel = lambda p: os.path.relpath(p, out).replace("\\", "/")
    env = {
        "msvc": full,
        "sdk": sdkfull,
        "PATH": [rel(bindir), rel(os.path.join(kits, "bin", sdkfull, HOST)),
                 rel(os.path.join(kits, "bin", sdkfull, HOST, "ucrt"))],
        "INCLUDE": [rel(os.path.join(tools, "include"))] +
                   [rel(os.path.join(kits, "Include", sdkfull, d)) for d in ("ucrt", "shared", "um", "winrt")],
        "LIB": [rel(os.path.join(tools, "lib", TARGET)),
                rel(os.path.join(kits, "Lib", sdkfull, "ucrt", TARGET)),
                rel(os.path.join(kits, "Lib", sdkfull, "um", TARGET))],
    }
    for key in ("PATH", "INCLUDE", "LIB"):
        for p in env[key]:
            if not os.path.isdir(os.path.join(out, p)):
                raise SystemExit(f"Incomplete compiler: no {p}")
    for exe in ("cl.exe", "link.exe"):
        if not os.path.exists(os.path.join(bindir, exe)):
            raise SystemExit(f"Incomplete compiler: no {exe}")
    if not os.path.exists(os.path.join(kits, "bin", sdkfull, HOST, "rc.exe")):
        raise SystemExit("Incomplete Windows SDK: no rc.exe")
    # KEY=value lines, paths relative to msvc/ and joined with ';' (the
    # installer is .NET Framework, which has no JSON reader of its own).
    with open(os.path.join(out, "env.txt"), "w", newline="\r\n") as f:
        for key, val in env.items():
            f.write(f"{key}={';'.join(val) if isinstance(val, list) else val}\n")
    say(f"MSVC {full} and Windows SDK {sdkfull} in {out} ({total >> 20} MB downloaded)")


# ── Pinned zips ───────────────────────────────────────────────────────

def fetch_zip(dest, part):
    url, sha = PINNED[part]
    data = fetch(url, None if sha.startswith("PIN_") else sha)
    if sha.startswith("PIN_"):
        say(f"{part}: sha256 {hashlib.sha256(data).hexdigest()} (not pinned yet)")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if part == "ninja":
            with open(os.path.join(dest, "ninja.exe"), "wb") as f:
                f.write(z.read("ninja.exe"))
            return
        out = os.path.join(dest, part)
        if os.path.isdir(out):
            shutil.rmtree(out)
        # One folder at the top (cmake-3.31.10-windows-x86_64/, jdk-...-jre/):
        # its contents go into DEST/<part>.
        for name in z.namelist():
            if name.endswith("/") or "/" not in name:
                continue
            path = os.path.join(out, *name.split("/")[1:])
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(z.read(name))
    say(f"progress {part}: {len(data) >> 20} MB")


# ── Linux ─────────────────────────────────────────────────────────────

def fetch_linux(dest, part):
    import tarfile
    url, sha = PINNED_LINUX[part]
    if part == "kit" and os.environ.get("AMPED2_LINUX_KIT_URL"):
        url, sha = os.environ["AMPED2_LINUX_KIT_URL"], None    # tests: a local kit
    if url.startswith("/") or url.startswith("file:"):
        path = url[len("file://"):] if url.startswith("file:") else url
        data = open(path, "rb").read()
    else:
        data = fetch(url, None if sha.startswith("PIN_") else sha)
        if sha.startswith("PIN_"):
            say(f"{part}: sha256 {hashlib.sha256(data).hexdigest()} (not pinned yet)")
    if part == "ninja":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            with open(os.path.join(dest, "ninja"), "wb") as f:
                f.write(z.read("ninja"))
        os.chmod(os.path.join(dest, "ninja"), 0o755)
        say(f"progress {part}: {len(data) >> 20} MB")
        return
    out = os.path.join(dest, part)
    if os.path.isdir(out):
        shutil.rmtree(out)
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        # One folder at the top: its contents go into DEST/<part>.
        members = []
        for m in t.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            m.name = parts[1]
            if m.islnk():
                m.linkname = m.linkname.split("/", 1)[-1]
            members.append(m)
        t.extractall(out, members=members, filter="tar")
    if part == "zig":
        # cc, ar and ranlib for CMake and install.sh, all zig; glibc 2.31,
        # the kit's, so what is built here runs on any newer system.
        bindir = os.path.join(out, "bin")
        os.makedirs(bindir, exist_ok=True)
        for name, cmd in (("cc", f"cc -target {GLIBC_TARGET}"), ("c++", f"c++ -target {GLIBC_TARGET}"),
                          ("ar", "ar"), ("ranlib", "ranlib")):
            with open(os.path.join(bindir, name), "w", newline="\n") as f:
                f.write(f'#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/../zig" {cmd} "$@"\n')
            os.chmod(os.path.join(bindir, name), 0o755)
    if part == "kit":
        # build-kit.sh built it under KIT_PREFIX; its .pc and CMake files
        # name that path. The .pc files find it from their own folder:
        # pkg-config escapes that path, while one written out here breaks
        # in two at a space ("drm free/...").
        for root, _, files in os.walk(os.path.join(out, "lib")):
            for name in files:
                if name.endswith((".pc", ".cmake")):
                    p = os.path.join(root, name)
                    s = open(p, encoding="utf-8", errors="surrogateescape").read()
                    if KIT_PREFIX in s:
                        prefix = "${pcfiledir}/../.." if name.endswith(".pc") else out
                        with open(p, "w", encoding="utf-8", errors="surrogateescape") as f:
                            f.write(s.replace(KIT_PREFIX, prefix))
    say(f"progress {part}: {len(data) >> 20} MB")


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    dest = os.path.abspath(argv[0])
    only = ["zig", "cmake", "ninja", "java", "kit"] if LINUX else ["msvc", "cmake", "ninja", "java"]
    if "--only" in argv:
        only = argv[argv.index("--only") + 1].split(",")
    if "--list" in argv:
        fetch_msvc(dest, list_only=True)
        return 0
    os.makedirs(dest, exist_ok=True)
    for part in only:
        marker = done_marker(dest, part)
        if os.path.exists(marker):
            say(f"{part}: already here")
            continue
        if LINUX:
            fetch_linux(dest, part)
        elif part == "msvc":
            fetch_msvc(dest)
        else:
            fetch_zip(dest, part)
        open(marker, "w").close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
