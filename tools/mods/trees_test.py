"""Do the forests this tool writes hold together?

    python tools/mods/trees_test.py

Writes a forest of every level that has trees and reads it back the way the
game does: every picture's corner has to belong to one tree, every tree to a
group whose bounds it is inside, and every trunk has to be found from where it
stands. Reads the player's levels in game/Levels and changes nothing.
"""
import math
import random
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mods"))
import mountain as M  # noqa: E402
import trees as T  # noqa: E402


def trunk(hit, x, z):
    """The trunk at x, z, found down the tree of boxes."""
    _, _, _, nodes, _, items = struct.unpack_from("<6I", hit, 0)
    todo, steps = [0], 0
    while todo:
        steps += 1
        at = nodes + 40 * todo.pop()
        box = struct.unpack_from("<6f", hit, at)
        if not (box[0] <= x <= box[3] and box[2] <= z <= box[5]):
            continue
        a, b = struct.unpack_from("<2I", hit, at + 32)
        if a:
            axis, split = struct.unpack_from("<If", hit, at + 24)
            if (x, 0, z)[axis] >= split:
                todo.append(b)
            if (x, 0, z)[axis] <= split + 5:        # a trunk is on the side its near edge is
                todo.append(a)
            continue
        count, first = struct.unpack_from("<2I", hit, at + 24)
        for k in range(first, first + count):
            p = struct.unpack_from("<4fIf", hit, items + 24 * k)
            if abs(p[0] - x) < 0.01 and abs(p[2] - z) < 0.01:
                return p, steps
    return None, steps


def forest(level):
    found = M.trees_of(ROOT, level)
    f, r = T.Forest(*found), random.Random(level)
    n = len(f.samples)
    for count in (1, 40, 5000):
        places = [(r.randrange(n), r.uniform(-9, 9), r.uniform(*T.SIZE), r.uniform(0, 1900), r.uniform(900, 1300), r.uniform(0, 900))
                  for _ in range(count)]
        trees, hit = f.write(places)
        again = T.Forest.__new__(T.Forest)          # read as the level's own are
        again.d = trees
        groups = struct.unpack_from("<I", trees, 8)[0]
        corners, stride = struct.unpack_from("<2I", trees, 28 + struct.unpack_from("<I", trees, 24)[0])
        verts = 36 + struct.unpack_from("<I", trees, 24)[0]
        at = verts + stride * corners + len(f.models)
        got, end = again._groups(at, n, groups, corners)
        if trees[end:] != f.rest:
            raise ValueError("%s: what follows the trees changed" % level)
        stood = sorted((t[0], round(t[3], 2), round(t[5], 2)) for stand, _, _ in got for t in stand)
        if stood != sorted((p[0], round(struct.unpack("<f", struct.pack("<f", p[3]))[0], 2), round(struct.unpack("<f", struct.pack("<f", p[5]))[0], 2)) for p in places):
            raise ValueError("%s: other trees came back" % level)
        for (stand, first, triangles), head in zip(got, heads(trees, at, got)):
            x, top, z, _, low, _, radius = head
            if len(stand) > 60 or radius > 125:
                raise ValueError("%s: a group of %d trees, %g m" % (level, len(stand), radius))
            for k in range(first, first + 3 * triangles):
                p = struct.unpack_from("<3f", trees, verts + 20 * k)
                if math.hypot(p[0] - x, p[2] - z) > radius + 0.01 or not low - 0.01 <= p[1] <= top + 0.01:
                    raise ValueError("%s: a tree is outside its group" % level)
        most = 0
        for model, _, size, x, y, z in places:
            p, steps = trunk(hit, *(struct.unpack("<f", struct.pack("<f", v))[0] for v in (x, z)))
            most = max(most, steps)
            if not p or p[3] <= 0 or not p[1] <= y + 1:
                raise ValueError("%s: a tree without a trunk: %s" % (level, p))
    return "%s: %d models, %d trees in %d groups, a trunk found in %d steps" % (level, n, count, len(got), most)


def heads(d, at, groups):
    for stand, _, _ in groups:
        yield struct.unpack_from("<7f", d, at)
        at += 39 + 22 * len(stand)


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        for line in pool.map(forest, T.FORESTS):
            print(line)
    print("all right")
