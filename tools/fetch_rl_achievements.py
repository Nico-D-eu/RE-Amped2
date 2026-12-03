#!/usr/bin/env python3
"""Fetch the Recomp Achievements SDK (rl-achievements) into
third_party/rl-achievements, at a fixed commit, checked against a fixed hash.

    python tools/fetch_rl_achievements.py [DEST]

RE-Amped2 reports achievements and leaderboard scores to RecompLauncher
through it (src/achievements.c). Its licence (Recomp Achievements License
1.0) lets any game use and ship it, but it is not MIT: launchers need the
authors' permission. So it is not committed to this repository. The release
packers (installer/build.ps1, tools/linux/package.sh) run this script and
ship the SDK with its licence; a checkout without it builds with
achievements left out (CMakeLists.txt).

Only the library is taken: sdk/include, sdk/src, cJSON and the rcheevos
runtime, with their licences. The hash covers every file taken (path and
bytes), so it doesn't depend on how GitHub packs the archive. To move to a
newer commit: change COMMIT, run with --print-hash, update TREE_SHA256.
"""
import hashlib
import io
import os
import shutil
import sys
import tarfile
import urllib.request

REPO = "elripalda/RecompAchievements"
COMMIT = "ba51afdb16f59bd6bb3a7171a39c9b7ef2ae96f6"   # 2026-12-02
TREE_SHA256 = "c777cc36692ff26cfbfb506cc264b2af14df230bdd3487ae3c85062328cfa4e6"

KEEP = (
    "LICENSE",
    "README.md",
    "sdk/CMakeLists.txt",
    "sdk/include/",
    "sdk/src/",
    "sdk/third_party/cjson/",
    "sdk/third_party/rcheevos/LICENSE",
    "sdk/third_party/rcheevos/VERSION",
    "sdk/third_party/rcheevos/include/",
    "sdk/third_party/rcheevos/src/runtime/",
    "sdk/third_party/rcheevos/src/util/",
)


def wanted(rel):
    return any(rel == k or (k.endswith("/") and rel.startswith(k)) for k in KEEP)


def tree_hash(files):
    h = hashlib.sha256()
    for rel in sorted(files):
        data = files[rel]
        h.update(rel.encode() + b"\0" + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()


def main(argv):
    print_hash = "--print-hash" in argv
    args = [a for a in argv if not a.startswith("--")]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dest = os.path.abspath(args[0]) if args else os.path.join(root, "third_party", "rl-achievements")

    url = f"https://codeload.github.com/{REPO}/tar.gz/{COMMIT}"
    with urllib.request.urlopen(url, timeout=60) as r:
        blob = r.read()
    files = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile():
                continue
            parts = m.name.split("/", 1)       # RecompAchievements-<commit>/...
            if len(parts) != 2 or ".." in parts[1].split("/") or not wanted(parts[1]):
                continue
            files[parts[1]] = tar.extractfile(m).read()
    got = tree_hash(files)
    if print_hash:
        print(got)
        return 0
    if got != TREE_SHA256:
        print(f"rl-achievements at {COMMIT[:12]} has hash {got}, expected {TREE_SHA256}", file=sys.stderr)
        return 1
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    for rel, data in files.items():
        path = os.path.join(dest, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    with open(os.path.join(dest, "COMMIT"), "w") as f:
        f.write(f"{REPO} {COMMIT}\n")
    print(f"rl-achievements {COMMIT[:12]}: {len(files)} files in {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
