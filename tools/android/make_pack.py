#!/usr/bin/env python3
"""Make the pack the RE-Amped2 Android app takes: the game's library, built
on this PC from the player's own disc, and the game's files.

    python tools/android/make_pack.py --lib build-android/libmain.so \\
        --game game [--mods mods] [--hd-movies] --out RE-Amped2-android-pack.zip

The app on the releases page has none of the game in it (docs/android.md).
Copied to a phone and chosen there, this file brings the rest. It holds the
player's copy of the game: it is for their own devices, never for sharing.

pack.json comes first and says how many files and bytes follow, so the app
can tell a cut-off copy. Saves (game/UDATA, TDATA, CACHE) are never packed.
"""
import argparse
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

FORMAT = 1
LIB = "lib/arm64-v8a/libmain.so"
SKIP_GAME = {"udata", "tdata", "cache"}
SKIP_MODS = {"cache"}                   # the game makes it again
# Compressed already: packing them again costs minutes and saves nothing.
STORED = {".res", ".gfx", ".xmv", ".wma", ".wmv", ".mp4", ".xwb", ".zip", ".png", ".jpg"}


def tree(root: Path, prefix: str, skip: set):
    """(archive name, path) of every file below root, in a fixed order."""
    for top in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if top.name.lower() in skip:
            continue
        files = [top] if top.is_file() else sorted(p for p in top.rglob("*") if p.is_file())
        for p in files:
            yield prefix + p.relative_to(root).as_posix(), p


def project_version(lib: Path) -> str:
    """git's description of this checkout, or the VERSION file of a release."""
    here = Path(__file__).resolve().parents[2]
    f = here / "VERSION"
    if f.is_file():
        return f.read_text(encoding="utf-8").strip()
    try:
        r = subprocess.run(["git", "-C", str(here), "describe", "--tags", "--always"],
                           capture_output=True, text=True, check=True)
        return r.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "?"


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--lib", type=Path, required=True, help="libmain.so built for arm64-v8a")
    a.add_argument("--game", type=Path, help="the extracted game folder")
    a.add_argument("--mods", type=Path, help="the mods folder")
    a.add_argument("--hd-movies", action="store_true", help="with --mods: movie_pack too (about 4 GB)")
    a.add_argument("--version", help="what to call this build")
    a.add_argument("--out", type=Path, required=True)
    o = a.parse_args()

    head = o.lib.read_bytes()[:20]
    if head[:4] != b"\x7fELF" or head[4] != 2 or head[18:20] != b"\xb7\x00":
        sys.exit(f"{o.lib} is not a library for 64-bit ARM")
    entries = [(LIB, o.lib)]
    if o.game:
        if not (o.game / "default.xbe").is_file():
            sys.exit(f"{o.game} has no default.xbe: not the extracted game folder")
        entries += tree(o.game, "game/", SKIP_GAME)
    if o.mods and o.mods.is_dir():
        entries += tree(o.mods, "mods/", SKIP_MODS | (set() if o.hd_movies else {"movie_pack"}))

    total = sum(p.stat().st_size for _, p in entries)
    info = {"kind": "re-amped2-android-pack", "format": FORMAT, "abi": "arm64-v8a",
            "version": o.version or project_version(o.lib), "files": len(entries), "bytes": total}
    part = o.out.with_name(o.out.name + ".part")
    done = shown = 0
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            z.writestr("pack.json", json.dumps(info, indent=2))
            for name, p in entries:
                z.write(p, name, zipfile.ZIP_STORED if p.suffix.lower() in STORED else None)
                done += p.stat().st_size
                if done - shown > 256 << 20:
                    shown = done
                    print(f"  {done >> 20} of {total >> 20} MB", flush=True)
        os.replace(part, o.out)
    finally:
        part.unlink(missing_ok=True)
    print(f"Pack: {o.out} ({o.out.stat().st_size >> 20} MB, {len(entries)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
