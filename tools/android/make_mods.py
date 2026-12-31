#!/usr/bin/env python3
"""Make the RE-Amped2 menus, look, sharp fonts, developer challenges and
mountains on the Android device, from the player's own game files.

    libpyrun.so make_mods.py --kit DIR --game DIR --mods DIR --work DIR

It runs the scripts of tools/mods in the order of the PC installer
(installer/src/InstallJob.cs: InstallMenuMod, BuildDevChallenges,
BuildMountains, InstallLook) and puts the results in --mods, beside the game
folder, as they are on a PC. Other packs the player has there stay.

Everything is made in --work first, so a failure or a stop leaves what the
player had. Without the menus nothing else works, so that failure ends it;
of the rest, what can't be made is left out with a line "note <text>".
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LOOK, CHALLENGES, FONTS = "re-amped2", "dev-challenges", "fonts"


def progress(at, text):
    print(f"progress {at:.4f} {text}", flush=True)


def note(text):
    print("note " + text, flush=True)


def run(root, script, *args):
    """One of the project's scripts. Its words go to the log only if it fails:
    they are long and players send the log in."""
    t = time.monotonic()
    r = subprocess.run([sys.executable, str(root / "tools/mods" / script), *map(str, args)], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    print(f"== {script} {args[0] if args else ''}: {time.monotonic() - t:.1f} s, exit {r.returncode}", flush=True)
    if r.returncode != 0:
        print(r.stdout[-3000:], flush=True)
    return r.returncode == 0


def copy_folder(source, target):
    """Contents only. shutil.copytree would give the folders the modes they
    have in the app's private storage, and the player couldn't open them."""
    target.mkdir(parents=True)
    for p in source.iterdir():
        if p.is_dir():
            copy_folder(p, target / p.name)
        else:
            shutil.copyfile(p, target / p.name)


def put(made, place):
    """A finished folder in place of the one there. They may be on different
    storage, so it is copied beside it first."""
    part, old = place.with_name(place.name + ".part"), place.with_name(place.name + ".old")
    for d in (part, old):
        shutil.rmtree(d, ignore_errors=True)
    copy_folder(made, part)
    if place.exists():
        os.rename(place, old)
    os.rename(part, place)
    shutil.rmtree(old, ignore_errors=True)


def listed_packs(mods):
    try:
        packs = json.loads((mods / "mods.json").read_text(encoding="utf-8")).get("packs", [])
        return [p for p in packs if isinstance(p, str)]
    except (OSError, ValueError, AttributeError):
        return []


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for n in ("kit", "game", "mods", "work"):
        a.add_argument("--" + n, type=Path, required=True)
    o = a.parse_args()
    root = o.work
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(o.kit / "mods", root)       # tools, content and branding, as in the repository
    (root / "game").symlink_to(o.game, target_is_directory=True)
    # In an app, Android runs no dex file that the app could still write to.
    (root / "tools/bin/unluac-dex.jar").chmod(0o444)
    made, packs = root / "mods", root / "mods" / "packs"

    progress(0.0, "Making the RE-Amped2 menus")
    if not run(root, "menus.py") or not (made / "build/game").is_dir():
        return 1
    pool = ThreadPoolExecutor(1)        # the fonts need nothing of the rest
    fonts = pool.submit(run, root, "font_pack.py", "--game", o.game, "--out", packs / FONTS)
    progress(0.35, "Adding the developer challenges")
    challenges = run(root, "dev_challenge.py", "--content", root / "content/dev-challenges", "build") and \
        (packs / CHALLENGES / "loose").is_dir()
    if not challenges:
        note("The developer challenges couldn't be added.")
    progress(0.6, "Adding the players' mountains")
    if not run(root, "mountain.py", "build", *sorted((root / "content/mountains").glob("*.json"))):
        note("Some of the players' mountains couldn't be added.")
    progress(0.8, "Making the sharp fonts")
    fonts = fonts.result()
    if not fonts:
        note("The sharp fonts couldn't be made; the game uses its original ones.")

    progress(0.88, "Putting the menus and extras in place")
    put(made / "build/game", o.mods / "build/game")
    for name, good in ((CHALLENGES, challenges), (FONTS, fonts)):
        if good:
            for d in ("loose", "textures"):
                if (packs / name / d).is_dir():
                    put(packs / name / d, o.mods / "packs" / name / d)
        else:
            shutil.rmtree(o.mods / "packs" / name, ignore_errors=True)
    for pack in packs.glob("mountain-*"):
        put(pack, o.mods / "packs" / pack.name)
    put(root / "branding/pack/textures", o.mods / "packs" / LOOK / "textures")

    # The menu's list of mountains, from every mountain there is, the player's
    # own too; and those they put in my-mountains, as on a PC.
    progress(0.95, "Putting the mountains in the menus")
    project = o.mods.parent
    own = any((project / "my-mountains").glob("*.json"))
    if not run(root, "mountain.py", "mine" if own else "menu", "--project", project):
        note("Some of the mountains couldn't be put in the menus.")

    # The order says who wins: the challenges' font atlases have a mark the
    # plain sharp ones don't.
    ours = [LOOK] + [CHALLENGES] * challenges + [FONTS] * fonts
    others = [p for p in listed_packs(o.mods) if p not in (LOOK, CHALLENGES, FONTS)]
    (o.mods / "mods.json").write_text(json.dumps({"packs": ours + others}) + "\n", encoding="utf-8")
    shutil.rmtree(root, ignore_errors=True)
    progress(1, "Done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
