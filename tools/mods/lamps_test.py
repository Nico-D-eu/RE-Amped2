"""Checks lamps.py without the game's files: DynamicLights.CFG is read back the
way the game reads it, and the pools are where the lamps are.

    python tools/mods/lamps_test.py
"""
import math
import random
import struct
import sys

import lamps as L


def look_up(d, x, z):
    """The lamps the game goes through at a place (0x00146D70)."""
    count = struct.unpack_from("<I", d)[0]
    at = 4 + 140 * count
    nx, nz, x1, z1, cell, size = struct.unpack_from("<2I3fI", d, at)
    lists = at + 24
    if len(d) != lists + size + 4 * nx * nz:
        raise ValueError("the file has another size")
    i, j = math.floor((x1 - x) / cell), math.floor((z1 - z) / cell)
    if not (0 <= i < nx and 0 <= j < nz):
        return set()
    where = lists + struct.unpack_from("<I", d, lists + size + 4 * (i * nz + j))[0]
    n = struct.unpack_from("<H", d, where)[0]
    return set(struct.unpack_from("<%dH" % n, d, where + 2))


def main():
    r = random.Random(7)
    for n in (0, 1, 2, 40, 300):
        lamps = [L.Lamp((r.uniform(0, 1500), r.uniform(40, 60), r.uniform(0, 900)), r.uniform(5, 40), r.uniform(3, 20), r.randint(1, 4))
                 for _ in range(n)]
        d = L.config(lamps, (9, -999, 9))
        seen = 0
        for _ in range(4000):
            x, y, z = r.uniform(-60, 1560), r.uniform(20, 60), r.uniform(-60, 960)
            there = look_up(d, x, z)
            for k, one in enumerate(lamps):
                near = math.hypot(x - one.place[0], z - one.place[2]) < one.far
                if near and one.at(x, y, z) > 0:
                    seen += 1
                    if k not in there:
                        sys.exit("a lamp is missing from its cell")
        if n > 30 and not seen:
            sys.exit("no place was under a lamp")
        if n == 0 and (len(look_up(d, 9, 9)) > 1 or any(struct.unpack_from("<27f", d, 4))):
            sys.exit("a mountain without lamps has light")
    # One lamp over flat snow: bright under it, dark where its light ends.
    one = L.Lamp((100, 58, 200), 18, 8, 1)
    lit = L.blocks([one], lambda x, z: 50.0, 128, 128, (0, 0, 512, 512))
    at = lambda x, z: max(max(c) for c in lit.get(int(z // 4) * 128 + int((512 - x) // 4), [(0,)]))
    if not (at(100, 200) > 0.8 and at(108, 200) > 0.3 and at(130, 200) == 0 and at(100, 230) == 0):
        sys.exit("the pool isn't under the lamp")
    points = [(108 + k, 50, 200) for k in range(8)]
    x, y, z = L.stand_for([one], points, (111.5, 52, 200), lambda x, z: 50.0)
    share = sum(one.at(p[0], 50, 200) ** L.FULL * L.POOL for p in points) / 8
    if not (x < 111 and abs(one.at(x, y, z) - share) < 0.05) or L.stand_for([one], [(300, 50, 200)], (300, 52, 200), lambda x, z: 50.0) != (300, 52, 200):
        sys.exit("a model isn't in its light")
    block = L.lit_block(lit[50 * 128 + 103], 0xFFFF)
    if len(block) != 16 or block[:8] == bytes(8) or len(L.glow_texture(1)) != 10944:
        sys.exit("the pictures aren't right")
    print("all right")


if __name__ == "__main__":
    main()
