"""Lamps on a blank mountain by night.

A lamp is three things to the game: a pool of light in the level's light
picture (ground.shade draws it), an entry in DynamicLights.CFG, by which
riders and objects are lit, and what is seen of it, a post and a glow. All of
it is worked out here; docs/mountains.md describes the formats.
"""
import math
import struct

NIGHTS = ("ML2", "AU2")         # the skies whose light picture has room for lamps
COLOURS = {1: (1.0, 0.84, 0.52), 2: (0.93, 0.96, 1.0), 3: (0.45, 0.66, 1.0), 4: (1.0, 0.42, 0.34)}
POOL, LIT = 0.95, 0.9           # how bright the snow gets under one, and a rider
FULL = 0.6                      # below 1 the pool stays bright further out
CELL = 40.0                     # metres of the file's grid, at least


class Lamp:
    """place: of the light itself. It shines straight down; reach: how far
    from under it the pool ends, on flat snow."""

    def __init__(self, place, reach, height, colour):
        self.place, self.colour = place, COLOURS[colour]
        self.edge = height / math.hypot(height, reach)          # cosine of half the cone
        self.range = 3 * height                                 # it fades towards this depth
        self.far = 2 * reach                                    # nothing of it further off

    def at(self, x, y, z):
        """How bright at a place, 0 to 1: the game's own formula for the file."""
        a, b, c = self.place
        deep = b - y
        if not 0 < deep < self.range:
            return 0.0
        cone = (deep / math.sqrt((x - a) ** 2 + deep * deep + (z - c) ** 2) - self.edge) / (1 - self.edge)
        return cone * (1 - (deep / self.range) ** 2) if cone > 0 else 0.0


def config(lamps, away):
    """DynamicLights.CFG: the lamps, then a grid whose cells list those that
    reach them. away: a place out of everyone's sight, for the one black lamp
    of a mountain without any (the level's own have to go)."""
    lamps = list(lamps)
    dark = not lamps
    if dark:
        lamps = [Lamp(away, 1, 1, 1)]
    out = struct.pack("<I", len(lamps))
    for one in lamps:
        c = [0.0 if dark else v * LIT for v in one.colour]
        # Light from straight above as spherical harmonics, nine rows of a
        # colour: even; along y, z and x; xy, yz, 3zz-1, xz, xx-yy.
        for share in (1, 1.232, 0, 0, 0, 0, -0.336, 0, -0.582):
            out += struct.pack("<3f", *(v * share for v in c))
        out += struct.pack("<8f", *one.place, 0, -1, 0, one.edge, one.range)
    xs = [v for one in lamps for v in (one.place[0] - one.far, one.place[0] + one.far)]
    zs = [v for one in lamps for v in (one.place[2] - one.far, one.place[2] + one.far)]
    x1, z1 = max(xs), max(zs)                                   # it counts from here down
    cell = max(CELL, (x1 - min(xs)) / 32, (z1 - min(zs)) / 32)
    nx, nz = (max(1, math.ceil((hi - lo) / cell)) for hi, lo in ((x1, min(xs)), (z1, min(zs))))
    lists, where = b"", []
    for i in range(nx):
        for j in range(nz):
            a, b = x1 - i * cell, z1 - j * cell
            here = [k for k, one in enumerate(lamps)
                    if math.hypot(one.place[0] - min(max(one.place[0], a - cell), a),
                                  one.place[2] - min(max(one.place[2], b - cell), b)) < one.far]
            where.append(len(lists))
            lists += struct.pack("<%dH" % (len(here) + 1), len(here), *here)
    return out + struct.pack("<2I3fI", nx, nz, x1, z1, cell, len(lists)) + lists + struct.pack("<%dI" % len(where), *where)


def stand_for(lamps, points, middle, height):
    """Where a model's place has to be. The game lights it as a whole, by what
    reaches its place, and a jump's middle can be dark while half of it is in
    the light. So it goes towards the lamp that does the most for the snow
    under it, to where that lamp is as bright as on that snow on average."""
    def bright(one, x, z):
        y = height(x, z)
        return one.at(x, y, z) if y is not None else 0.0

    share, one = max(((sum(bright(one, x, z) ** FULL * POOL for x, _, z in points) / len(points), one) for one in lamps),
                     key=lambda s: s[0])
    if share < 0.02:
        return middle
    way = []
    for k in range(33):
        x, z = (m + (p - m) * k / 32 for m, p in ((middle[0], one.place[0]), (middle[2], one.place[2])))
        if height(x, z) is not None:
            way.append((abs(bright(one, x, z) - share), x, z))
    _, x, z = min(way)
    return [x, height(x, z), z]


def blocks(lamps, height, nx, nz, box):
    """The pools as colours for the light picture, by block of 4 x 4 points:
    {block: the colours of its four corners}. height(x, z) is None beside the
    mountain."""
    x0, z0, x1, z1 = box
    dx, dz = (x1 - x0) / nx, (z1 - z0) / nz
    w, corners = nx + 1, {}
    for one in lamps:
        a, _, c = one.place
        for j in range(max(0, int((c - one.far - z0) / dz)), min(nz, int((c + one.far - z0) / dz) + 1) + 1):
            for i in range(max(0, int((x1 - a - one.far) / dx)), min(nx, int((x1 - a + one.far) / dx) + 1) + 1):
                x, z = x1 - i * dx, z0 + j * dz
                y = height(x, z)
                bright = one.at(x, y, z) ** FULL * POOL if y is not None else 0
                if bright > 0.004:
                    old = corners.get(j * w + i, (0, 0, 0))
                    corners[j * w + i] = tuple(min(1.0, p + q * bright) for p, q in zip(old, one.colour))
    out, none = {}, (0, 0, 0)
    for k in corners:
        i, j = k % w, k // w
        for p, q in ((i, j), (i - 1, j), (i, j - 1), (i - 1, j - 1)):
            if 0 <= p < nx and 0 <= q < nz:
                n = q * w + p
                out[q * nx + p] = [corners.get(m, none) for m in (n, n + 1, n + w, n + w + 1)]
    return out


def to565(c):
    r, g, b = (min(1.0, max(0.0, v)) for v in c)
    return round(r * 31) << 11 | round(g * 63) << 5 | round(b * 31)


def lit_block(four, mask):
    """A DXT3 block of colours that run from corner to corner. mask: the 16
    points in shadow. The alpha is how bright the snow is in all, the moon's
    light at its fullest, and without it no lamp would show: in a shadow it
    is the lamp's."""
    shade = lambda p, q: [(a * (1 - p) + b * p) * (1 - q) + (c * (1 - p) + d * p) * q for a, b, c, d in zip(*four)]
    points = [shade((k % 4 + 0.5) / 4, (k // 4 + 0.5) / 4) for k in range(16)]
    light = [sum(p) for p in points]
    alpha = sum((min(15, round(max(p) * 18)) if mask >> k & 1 else 15) << 4 * k for k, p in enumerate(points))
    hi, lo = max(light), min(light)
    bits = 0
    if hi - lo > 0.01:
        for k, v in enumerate(light):
            bits |= (1, 3, 2, 0)[min(3, int((v - lo) / (hi - lo) * 3 + 0.5))] << 2 * k
    return alpha.to_bytes(8, "little") + struct.pack("<2HI", to565(points[light.index(hi)]), to565(points[light.index(lo)]), bits)


# ---- what is seen ------------------------------------------------------------------

def glow_texture(colour):
    """64 x 128 DXT5 with 7 levels, drawn here: a halo above, below it the
    light in the air, bright at the top. The model adds it to what is behind."""
    c = to565(v * 0.6 + 0.4 for v in COLOURS[colour])

    def alpha(u, v):
        if v < 0.5:
            r = math.hypot(u - 0.5, v * 2 - 0.5) * 2
            return max(0.0, 1 - r) ** 2.2 + (0.6 if r < 0.12 else 0)
        down = min(1.0, max(0.0, (v - 0.52) / 0.46))
        return 0.22 * (1 - down) ** 1.6 * max(0.0, 1 - abs(u - 0.5) * 2) ** 0.8

    out = b""
    for level in range(7):
        wide, high = max(1, 64 >> level), max(1, 128 >> level)
        for by in range(0, max(4, high), 4):
            for bx in range(0, max(4, wide), 4):
                a = [int(255 * min(1.0, alpha((min(bx + k % 4, wide - 1) + 0.5) / wide, (min(by + k // 4, high - 1) + 0.5) / high)))
                     for k in range(16)]
                hi, lo = max(a), min(a)
                bits = 0
                for k, v in enumerate(a):
                    step = round((hi - v) / (hi - lo) * 7) if hi > lo else 0
                    bits |= (0 if step == 0 else 1 if step == 7 else step + 1) << 3 * k
                out += bytes((hi, lo)) + bits.to_bytes(6, "little") + struct.pack("<2HI", c, c, 0)
    return out


def glow(place, reach, height):
    """A lamp's halo and beam as triangles: three corners of (x, y, z, u, v)."""
    x, y, z = place
    size, wide, deep = 0.16 * height + 0.5, 0.35 * reach, 0.85 * height
    out = []
    for k in range(3):
        a = math.pi * k / 3
        p, q = math.cos(a), math.sin(a)
        halo = [(x + s * p * size, y + t * size, z + s * q * size, 0.5 + 0.48 * s, 0.25 - 0.235 * t)
                for s, t in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
        beam = [(x + s * p * r, y - d, z + s * q * r, 0.5 + 0.48 * s, v)
                for s, r, d, v in ((-1, 0.25, 0, 0.53), (1, 0.25, 0, 0.53), (1, wide, deep, 0.97), (-1, wide, deep, 0.97))]
        for a, b, c, d in (halo, beam):
            out += [(a, b, c), (a, c, d), (c, b, a), (d, c, a)]         # from both sides
    return out
