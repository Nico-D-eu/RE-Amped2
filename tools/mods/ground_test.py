"""Checks tools/mods/ground.py on the player's own levels.

    python tools/mods/ground_test.py

Per level: the model comes back byte for byte, its lookup reads as the game
reads it, and a slope of our own takes the ground's place, with the same
checks. Needs game/Levels; writes nothing.
"""
import math
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import ground as G
import mountain as M


def one(level):
    path = M.ROOT / "game" / "Levels" / level / (level + ".gfx")
    with zipfile.ZipFile(path) as z:
        data = z.read(M.entry(z, level + ".pgf"))
    if G.Model(data).write() != data:
        return level, "the model doesn't come back the same"
    try:
        own = G.check(data, whole=False)
        n = 3 * G.TILE
        height = [800 - 1.5 * c + 5 * math.sin(r / 9) for r in range(n + 1) for c in range(n + 1)]
        surface = [G.ROCK if 50 < r < 60 and 50 < c < 60 else G.SNOW for r in range(n) for c in range(n)]
        new = G.replace(data, G.Ground(0, 0, 4, n, n, height, surface))
        got = G.check(new)
        G.Model(new)
    except ValueError as e:
        return level, str(e)
    if got != {"tiles": 9, "triangles": 2 * n * n}:
        return level, "a new ground is not whole: %s" % got
    return level, "ok, %(tiles)d tiles and %(triangles)d triangles of its own" % own


def main():
    bad = 0
    with ProcessPoolExecutor(4) as pool:
        for level, says in pool.map(one, M.LEVELS):
            bad += not says.startswith("ok")
            print("%s: %s" % (level, says))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
