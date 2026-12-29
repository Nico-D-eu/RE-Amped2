"""A mountain's own ground in the place of a level's.

`replace` takes a level's model (<L>.pgf, from the player's own copy) and a
grid of heights, and gives the model back with that ground instead of the
level's: what is drawn, and the lookup the game finds the ground with. The
materials and textures stay the level's own; its buildings, lifts, rocks and
fences are left out. `check` reads a model's lookup back by the game's rules,
and `shade` makes the picture of sun and shadow (Lightmap.xpr) for a ground.

docs/mountains.md, "A level's terrain", describes the format. Nothing made
here from the game's files goes into git.
"""
import math
import struct
from array import array

import lamps as L

MARK = 0x0FFF0001
TILE = 40               # quads along a tile's side
LEAF = 30               # triangles in a leaf of a tile's tree, about

# What a quad is made of: the number the game's collision goes by. How it
# looks is up to the level's materials (looks() below).
SNOW, PACKED, HARD, ROCK = 404, 403, 400, 151


class Ground:
    """Heights on a square grid. height, powder: one a point, row by row
    (z, then x); surface: one a quad. cols and rows are quads, whole tiles."""

    def __init__(self, x0, z0, step, cols, rows, height, surface=None, powder=None):
        if cols % TILE or rows % TILE:
            raise ValueError("the ground has to be whole tiles of %d" % TILE)
        self.x0, self.z0, self.step, self.cols, self.rows = x0, z0, step, cols, rows
        self.height = array("f", height)
        self.surface = array("H", surface or [SNOW] * (cols * rows))
        self.powder = array("f", powder or [0.0] * len(self.height))
        if len(self.height) != (cols + 1) * (rows + 1) or len(self.powder) != len(self.height) \
                or len(self.surface) != cols * rows:
            raise ValueError("the ground's grid is not complete")

    def point(self, c, r):
        return self.x0 + c * self.step, self.height[r * (self.cols + 1) + c], self.z0 + r * self.step

    def normal(self, c, r):
        h, w = self.height, self.cols + 1
        a, b = max(c - 1, 0), min(c + 1, self.cols)
        d, e = max(r - 1, 0), min(r + 1, self.rows)
        x = (h[r * w + a] - h[r * w + b]) / ((b - a) * self.step)
        z = (h[d * w + c] - h[e * w + c]) / ((e - d) * self.step)
        n = math.sqrt(x * x + 1 + z * z)
        return x / n, 1 / n, z / n


def pack_normal(n):
    x, y, z = int(round(n[0] * 1023)), int(round(n[1] * 1023)), int(round(n[2] * 511))
    return (x & 0x7FF) | (y & 0x7FF) << 11 | (z & 0x3FF) << 22


class Model:
    """The parts of a level's .pgf, in the file's order."""

    def __init__(self, d):
        w = struct.unpack_from("<8I", d, 0)
        if w[1] != MARK or w[7] != MARK or w[2] != len(d):
            raise ValueError("not a level model")
        start = 32 + 20 * w[5] + w[4]               # texture headers, textures
        self.top, g = d[:start], d[start:]
        at = w[6] + 4                               # the material list, up to the next mark
        self.materials, self.header = g[:at], list(struct.unpack_from("<18I", g, at))
        h = self.header
        if h[0] != MARK or h[17] != MARK:
            raise ValueError("a level model's header is not as expected")
        at += 72
        verts, at = g[at:at + h[1]], at + h[1]
        n = h[11]
        voff = [struct.unpack_from("<3I", g, at + 12 * k) for k in range(n)]
        at += 12 * n
        index, at = g[at:at + h[2]], at + h[2]
        ioff = [struct.unpack_from("<3I", g, at + 12 * k) for k in range(n)]
        at += 12 * n + 4
        if any(v[0] != 0x00800001 for v in voff) or any(i[0] != 0x00010001 for i in ioff):
            raise ValueError("a level model's buffers are not as expected")
        cut = lambda data, off: [data[a[1]:b] for a, b in zip(off, [o[1] for o in off[1:]] + [len(data)])]
        self.verts, self.index = cut(verts, voff), cut(index, ioff)
        self.spheres, at = g[at:at + h[4]], at + h[4]
        self.kinds, at = g[at:at + h[5]], at + h[5]
        self.hit, at = g[at:at + h[8]], at + h[8]
        self.names, at = g[at:at + h[9]], at + h[9]
        self.draws = [list(struct.unpack_from("<12I", g, at + 48 * k)) for k in range(h[14])]
        self.rest = g[at + 48 * h[14]:]
        # Then a record a buffer, 12 words: its place in the list of vertex
        # buffers, 3 words, in the list of index buffers, 1 word, draws, the
        # first one's place, its sphere's place, bytes a vertex, vertices, 0.
        self.records = [list(struct.unpack_from("<12I", self.rest, 4 + 48 * k)) for k in range(n)]
        self.of = [range(w[7] // 48, w[7] // 48 + w[6]) for w in self.records]
        if any((w[0], w[4], w[8], w[9] * w[10]) != (12 * k, 12 * k, 18 * k, len(v)) or not o
               or o[-1] >= len(self.draws) or self.draws[o[0]][1]
               for k, (w, o, v) in enumerate(zip(self.records, self.of, self.verts))):
            raise ValueError("a level model's draws are not as expected")

    def write(self):
        h, out, off = self.header, [], []
        h[1], h[2], h[8] = sum(map(len, self.verts)), sum(map(len, self.index)), len(self.hit)
        h[14] = len(self.draws)
        for parts, tag in ((self.verts, 0x00800001), (self.index, 0x00010001)):
            at, heads = 0, b""
            for p in parts:
                heads += struct.pack("<3I", tag, at, 0)
                at += len(p)
            off.append(heads)
        g = b"".join([self.materials, struct.pack("<18I", *h), *self.verts, off[0], *self.index, off[1],
                      struct.pack("<I", MARK), self.spheres, self.kinds, self.hit, self.names,
                      *(struct.pack("<12I", *w) for w in self.draws), self.rest[:4],
                      *(struct.pack("<12I", *w) for w in self.records), self.rest[4 + 48 * len(self.records):]])
        top = bytearray(self.top)
        struct.pack_into("<2I", top, 8, len(top) + len(g), len(g) - len(self.materials) - 4)
        return bytes(top) + g


class Hit:
    """The lookup: a tree over the level, cells, a tree in each, lists."""

    def __init__(self, d):
        self.d = d
        (self.version, self.size, self.nodes, self.lists, self.cells, self.matrices, self.trees, self.tris,
         _, self.powder) = struct.unpack_from("<10I", d, 0)
        self.count = (self.trees - self.cells) // 72

    def node(self, i):
        return struct.unpack_from("<6fif4I", self.d, self.nodes + 48 * i)

    def cell(self, i):
        return struct.unpack_from("<6f12I", self.d, self.cells + 72 * i)

    def leaf(self, i):
        """(box, triangles, runs of (count, surface) as they stand) or None."""
        w = struct.unpack_from("<6f4I", self.d, self.trees + 40 * i)
        if w[8] or w[9]:
            return None
        return w[:6], struct.unpack_from("<%dH" % w[6], self.d, self.tris + 2 * w[7]), self.tris + 2 * (w[7] + w[6])


def looks(model):
    """Per surface, the materials the level draws it with, the usual ones first."""
    hit, seen = Hit(model.hit), {}
    for i in range(hit.count):
        c = hit.cell(i)
        if not c[13] & 1 or c[7] != 28:
            continue
        for k in range(c[9] // 40, c[9] // 40 + c[8]):
            leaf = hit.leaf(k)
            if not leaf:
                continue
            _, tris, at = leaf
            n = 0
            while n < len(tris):
                count, surface = (len(tris), c[15]) if c[15] != 0xFFFF else struct.unpack_from("<2H", hit.d, at)
                at += 4
                for t in tris[n:n + count]:
                    for w in (model.draws[q] for q in model.of[c[6]]):
                        if w[1] <= t < w[1] + w[2]:
                            key = surface, w[4], w[5]
                            seen[key] = seen.get(key, 0) + 1
                            break
                n += count
    best = {}
    for (surface, a, b), n in sorted(seen.items(), key=lambda q: -q[1]):
        if n >= 100 and not any((a, b) in q for q in best.values()):
            best.setdefault(surface, []).append((a, b))
    return best


# ---- the trees -----------------------------------------------------------------------

def overlaps(a, b):
    return all(a[k] <= b[k + 3] and a[k + 3] >= b[k] for k in range(3))


def around(boxes):
    return [min(b[k] for b in boxes) for k in range(3)] + [max(b[k + 3] for b in boxes) for k in range(3)]


def split(items, boxes, box, most, leaf, inner, depth=0):
    """A tree over boxes, parents first. leaf and inner are called with the
    place in the tree, and make the node."""
    if len(items) > most and depth < 24:
        for axis in sorted(range(3), key=lambda k: box[k] - box[k + 3]):
            if axis == 1:
                continue                    # ground lies flat: only x and z tell pieces apart
            mid = sorted((boxes[i][axis] + boxes[i][axis + 3]) / 2 for i in items)
            at = mid[len(mid) // 2]
            low = [i for i in items if boxes[i][axis] <= at]
            high = [i for i in items if boxes[i][axis + 3] >= at]
            if len(low) < 0.8 * len(items) and len(high) < 0.8 * len(items):
                a, b = list(box), list(box)
                a[axis + 3] = b[axis] = at
                node = inner(box, axis, at, len(items))
                node[-2] = split(low, boxes, a, most, leaf, inner, depth + 1)
                node[-1] = split(high, boxes, b, most, leaf, inner, depth + 1)
                return node[0]
    return leaf(box, items)


def make_hit(cells):
    """cells: (box, buffer, material, surface or None, triangles, powder);
    triangles: (box, number in the strip, surface)."""
    trees, lists, heads, powder = [], array("H"), [], array("f")
    for box, buffer, material, only, tris, deep in cells:
        first = len(trees)

        def inner(b, axis, at, count):
            node = [len(trees) - first, b, axis, at, 0, 0]
            trees.append(node)
            return node

        def leaf(b, items):
            n = len(trees) - first
            items = sorted(items, key=lambda i: (tris[i][2], tris[i][1]))
            trees.append([n, b, len(items), len(lists), 0, 0])
            lists.extend(tris[i][1] for i in items)
            if only is None:
                k = 0
                while k < len(items):
                    e = k
                    while e < len(items) and tris[items[e]][2] == tris[items[k]][2]:
                        e += 1
                    lists.extend((e - k, tris[items[k]][2]))
                    k = e
            return n

        boxes = [t[0] for t in tris]
        split(range(len(tris)), boxes, box, LEAF, leaf, inner)
        heads.append(struct.pack("<6f12I", *box, buffer, 28, len(trees) - first, 40 * first,
                                 len(tris) | 6 << 16, buffer, 0, 1, material, 0xFFFF if only is None else only,
                                 len(powder), 0))
        powder.extend(deep)
    nodes, order = [], array("H")
    boxes = [c[0] for c in cells]

    def level_inner(b, axis, at, count):
        node = [len(nodes), b, axis, at, count, 0, 0, 0]
        nodes.append(node)
        return node

    def level_leaf(b, items):
        n = len(nodes)
        nodes.append([n, b, -1, 0.0, len(items), len(order), 0, 0])
        order.extend(items)
        return n

    split(range(len(cells)), boxes, around(boxes), 2, level_leaf, level_inner)
    if len(order) % 2:
        order.append(0)
    a = b"".join(struct.pack("<6fif4I", *n[1], *n[2:]) for n in nodes)
    c = b"".join(struct.pack("<6fI", *n[1], n[2]) + (struct.pack("<f", n[3]) if n[4] else struct.pack("<I", n[3]))
                 + struct.pack("<2I", *n[4:]) for n in trees)
    parts = [a, order.tobytes(), b"".join(heads), c, lists.tobytes(), powder.tobytes()]
    at = [40]
    for p in parts:
        at.append(at[-1] + len(p))
    pad = -at[-1] % 16
    identity = struct.pack("<16f", *(1.0 if k % 5 == 0 else 0.0 for k in range(16)))
    size = at[-1] + pad + 64
    return struct.pack("<10I", 4, size, at[0], at[1], at[2], at[6] + pad, at[3], at[4], at[4], at[5]) \
        + b"".join(parts) + bytes(pad) + identity


# ---- the ground in a model -----------------------------------------------------------

def surfaces(ground, tc, tr):
    first = [(tr * TILE + r) * ground.cols + tc * TILE for r in range(TILE)]
    return set().union(*(ground.surface[k:k + TILE] for k in first))


# How often a surface's texture repeats, in a metre, about as the levels have
# it. Rock laid as close as snow turns into rows of dots from afar.
REPEAT = {SNOW: 0.15, 403: 0.15, 400: 0.08, ROCK: 0.03}


def laid(surface, x, z):
    """Where in its texture a surface is at x, z. Rock's is turned and bent a
    little, or its patches stand in rows."""
    k = REPEAT.get(surface, 0.08)
    if surface != ROCK:
        return x * k, z * k
    return (k * (0.8 * x + 0.6 * z) + 0.45 * math.sin(z / 41) + 0.2 * math.sin(x / 17),
            k * (0.8 * z - 0.6 * x) + 0.45 * math.sin(x / 53) + 0.2 * math.sin(z / 19))


def tile(ground, tc, tr, present):
    """One tile: its vertices, indices, triangles, and a draw (start, count)
    for each of the surfaces `present`. Each has corners of its own, because
    each has its own size of texture."""
    n = TILE + 1
    points = [(tc * TILE + c, tr * TILE + r) for r in range(n) for c in range(n)]
    xyz = [ground.point(*p) for p in points]
    normals, verts, used = [pack_normal(ground.normal(*p)) for p in points], [], []
    deep = [ground.powder[r * (ground.cols + 1) + c] for c, r in points]
    index, draws, tris = array("H", (0, 0, 0, 0)), [], []
    of = lambda c, r: ground.surface[(tr * TILE + r) * ground.cols + tc * TILE + c]
    for surface in present:
        place = {}                                  # the corners this surface has, by their place in the tile

        def corner(k):
            if k not in place:
                place[k] = len(used)
                used.append(k)
                verts.append(struct.pack("<3fI2fI", *xyz[k], normals[k], *laid(surface, xyz[k][0], xyz[k][2]), 0))
            return place[k]

        start = len(index) if draws else 0
        for r in range(TILE):
            c = 0
            while c < TILE:
                e = c
                while e < TILE and of(e, r) == surface:
                    e += 1
                if e == c:
                    c += 1
                    continue
                run = [q for k in range(c, e + 1) for q in (corner((r + 1) * n + k), corner(r * n + k))]
                if len(index) > start:              # joined with triangles that have no area
                    index.extend((index[-1], run[0]))
                index.extend(run)
                c = e
        draws.append([start, len(index) - start - 2])
        for t in range(start, len(index) - 2):
            i = index[t:t + 3]
            if len(set(i)) == 3:
                p = [xyz[used[q]] for q in i]
                tris.append(([min(v[k] for v in p) for k in range(3)] + [max(v[k] for v in p) for k in range(3)],
                             t, surface))
    return [xyz[k] for k in used], b"".join(verts), index, draws, tris, [deep[k] for k in used]


def sphere(points):
    lo, hi = [min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]
    mid = [(a + b) / 2 for a, b in zip(lo, hi)]
    return struct.pack("<2B4f", 0x42, 0x0F, *mid, max(math.dist(mid, p) for p in points) + 0.1), lo + hi


SHADOW = 16             # bytes a corner of a shadow's outline has: a place, and 1, or a direction, and 0
AROUND = 60             # metres past the edge of the level's own ground that its things still stand
FILL = 24               # metres between the corners of what closes the hole in the mountains around
REACH = 900             # metres from the edge to where the mountains around are the level's own again


def moved(old, x, z):
    """How far the mountains around a level with the box `old` go, for a
    ground with its middle at x, z."""
    return x - (old[0] + old[3]) / 2, z - (old[2] + old[5]) / 2


def hide(m, b, spot):
    """What is left of buffer b is a triangle without an area at spot. The game
    loads a level into 20 MB, and the level's own trees and the new ground
    don't fit in it with what can't be seen any more. Returns the sphere."""
    w = m.records[b]
    at = struct.pack("<3f", *spot)
    m.verts[b] = b"".join(at + m.verts[b][k * w[9] + 12:(k + 1) * w[9]] for k in range(3))
    m.index[b], w[10], w[6] = struct.pack("<4H", 0, 1, 2, 2), 3, 1
    m.draws[w[7] // 48][1:3] = 0, 1
    return struct.pack("<2B4f", 0x42, 0x0F, *spot, 0.1)


def fill(m, b, points, was, bend, box, spare):
    """The mountains around, buffer b, have a hole where the level's own
    ground was, bigger than most new grounds. The game doesn't clear the
    picture first, so what was there a moment ago is seen in the hole. This
    closes it in the same material. points: the corners before they were
    bent; was: the height of the level's own ground by square of FILL metres;
    bend: from a place to its height now; box: x0, z0, x1, z1 to look in;
    spare: whether a place is out of sight anyway."""
    x0, z0 = box[:2]
    w, h = (int((box[k + 2] - box[k]) / FILL) + 2 for k in (0, 1))
    first, ids = m.draws[m.of[b][0]], struct.unpack("<%dH" % (len(m.index[b]) // 2), m.index[b])
    there, middles = {}, set()              # its height at the corners of the squares, and the squares whose middle it covers
    for q in m.of[b]:
        start, count = m.draws[q][1:3]
        for t in range(start, min(start + count, len(ids) - 2)):
            i = ids[t:t + 3]
            if len(set(i)) < 3:
                continue
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (points[k] for k in i)
            d = (bx - ax) * (cz - az) - (cx - ax) * (bz - az)
            if abs(d) < 1e-6 or max(ax, bx, cx) < x0 or max(az, bz, cz) < z0:
                continue
            for off, seen in ((0, there), (0.5, None)):
                for c in range(max(0, math.ceil((min(ax, bx, cx) - x0) / FILL - off)), min(w - 1, math.floor((max(ax, bx, cx) - x0) / FILL - off)) + 1):
                    for e in range(max(0, math.ceil((min(az, bz, cz) - z0) / FILL - off)), min(h - 1, math.floor((max(az, bz, cz) - z0) / FILL - off)) + 1):
                        x, z = x0 + (c + off) * FILL - ax, z0 + (e + off) * FILL - az
                        u, v = (x * (cz - az) - (cx - ax) * z) / d, ((bx - ax) * z - x * (bz - az)) / d
                        if u >= 0 and v >= 0 and u + v <= 1:
                            if seen is None:
                                middles.add((c, e))
                            else:
                                seen[c, e] = max(seen.get((c, e), -1e9), ay + u * (by - ay) + v * (cy - ay))
    # In the hole the level's own ground tells the height, and where that has nothing, what is beside it.
    high = {(c, e): there.get((c, e), was.get((math.floor(x0 / FILL + c), math.floor(z0 / FILL + e))))
            for c in range(w) for e in range(h)}
    blank = [k for k, y in high.items() if y is None]
    while blank:
        found = {}
        for c, e in blank:
            near = [y for y in (high.get((c + i, e + k)) for i, k in ((1, 0), (-1, 0), (0, 1), (0, -1))) if y is not None]
            if near:
                found[c, e] = sum(near) / len(near)
        if not found:
            return
        high.update(found)
        blank = [k for k in blank if k not in found]
    place = {k: bend(x0 + k[0] * FILL, y - (2 if k in there else 0), z0 + k[1] * FILL) for k, y in high.items()}
    four = lambda c, e: [(c, e), (c + 1, e), (c, e + 1), (c + 1, e + 1)]
    open_ = {(c, e) for c in range(w - 1) for e in range(h - 1) if (c, e) not in middles or any(k not in there for k in four(c, e))}
    open_ = {(c, e) for c in range(w - 1) for e in range(h - 1)      # and one more around, so nothing shows between
             if any((c + i, e + k) in open_ for i in (-1, 0, 1) for k in (-1, 0, 1)) and not all(spare(*place[k]) for k in four(c, e))}
    if not open_:
        return
    # The picture lies on them straight from above: u goes with x, v with z.
    stride, on = m.records[b][9], sorted(set(ids[first[1]:first[1] + first[2] + 2]))
    laid_ = []
    for axis, at in ((0, 16), (2, 20)):
        a = [(points[k][axis], struct.unpack_from("<f", m.verts[b], k * stride + at)[0]) for k in on]
        n, sx, sy = len(a), sum(q[0] for q in a), sum(q[1] for q in a)
        slope = (n * sum(p * q for p, q in a) - sx * sy) / (n * sum(p * p for p, _ in a) - sx * sx)
        laid_.append((slope, (sy - slope * sx) / n))
    corner, verts, index = {}, [], array("H", ids + ids[-1:] * (len(ids) % 2))
    start = len(index)

    def add(k):
        if k not in corner:
            c, e = k
            side = lambda i, j: place.get((c + i, e + j), place[k])
            (lx, ly, _), (rx, ry, _), (_, fy, fz), (_, by, bz) = side(-1, 0), side(1, 0), side(0, -1), side(0, 1)
            n = (-(ry - ly) / ((rx - lx) or 1), 1, -(by - fy) / ((bz - fz) or 1))
            l = math.hypot(*n)
            corner[k] = len(points) + len(verts)
            uv = [f * (o + q * FILL) + g for (f, g), o, q in zip(laid_, (x0, z0), k)]
            verts.append(struct.pack("<3fI2f", *place[k], pack_normal([q / l for q in n]), *uv))
        return corner[k]

    for e in range(h - 1):
        c = 0
        while c < w - 1:
            end = c
            while (end, e) in open_:
                end += 1
            if end > c:
                run = [add(q) for k in range(c, end + 1) for q in ((k, e + 1), (k, e))]
                if len(index) > start:              # joined with triangles that have no area
                    index.extend((index[-1], run[0]))
                index.extend(run)
            c = end + 1
    if len(points) + len(verts) > 65535:
        raise ValueError("too much to fill between the ground and the mountains around")
    m.verts[b] += b"".join(verts)
    m.index[b], w = index.tobytes(), m.records[b]
    draws = [m.draws[q] for q in m.of[b]] + [first[:1] + [start, len(index) - start - 2] + first[3:]]
    w[10] += len(verts)
    w[6:8] = len(draws), 48 * len(m.draws)
    m.draws += [list(q) for q in draws]


def surround(m, ground, hit, known, spheres, was):
    """The mountains around, one mesh that goes on under the level: moved so
    that the new ground is in their middle, under it out of sight, and beside
    it bent to meet its edge. What stands within the level but isn't in the
    lookup goes out of sight: ponds, fences, cables, strips of lit snow. Some
    are over 100 m long, so it is where they stand that tells, not their size."""
    old = hit.node(0)[:6]
    wide, long = ground.cols * ground.step, ground.rows * ground.step
    dx, dz = moved(old, ground.x0 + wide / 2, ground.z0 + long / 2)

    below = min(ground.height) - 500

    def under(x, z):            # a little below the lowest snow near here
        c, r = (x - ground.x0) / ground.step, (z - ground.z0) / ground.step
        some = [ground.height[min(ground.rows, max(0, int(r + b))) * (ground.cols + 1) + min(ground.cols, max(0, int(c + a)))]
                for a in (-7, -3, 0, 3, 7) for b in (-7, -3, 0, 3, 7)]
        return min(some) - 3

    def outside(x, z):
        return math.hypot(max(ground.x0 - x, 0, x - ground.x0 - wide), max(ground.z0 - z, 0, z - ground.z0 - long))

    def bend(x, y, z):          # from where it was in the level to where it is now
        x, z = x + dx, z + dz
        off, low = outside(x, z), under(x, z)
        t = min(1, max(0, off - 40) / REACH)
        return x, low - (4 if off <= 0 else 0) if t == 0 else low + (y - low) * t * t * (3 - 2 * t), z

    def spare(x, y, z):         # well inside the new ground
        return ground.x0 + 2 * FILL < x < ground.x0 + wide - 2 * FILL and ground.z0 + 2 * FILL < z < ground.z0 + long - 2 * FILL

    most = None
    for b, v in enumerate(m.verts):
        if b in known:
            continue
        stride = m.records[b][9]
        points = [struct.unpack_from("<3f", v, at) for at in range(0, len(v) - 11, stride)]
        if stride == SHADOW:        # its corners without a place are directions of the light: never to be moved
            points = [p for k, p in enumerate(points) if struct.unpack_from("<f", v, k * stride + 12)[0]] or points
        inside = sum(old[0] < p[0] < old[3] and old[2] < p[2] < old[5] for p in points)
        within = all(old[k] - AROUND < p[k] < old[k + 3] + AROUND for p in points for k in (0, 2))
        if not inside or (not within and inside < 100):
            continue            # the sky, clouds
        if within or stride == SHADOW:
            spheres[b] = hide(m, b, (ground.x0, below, ground.z0))
            continue
        new, out = [], bytearray(v)
        for k, p in enumerate(points):
            new.append(bend(*p))
            struct.pack_into("<3f", out, k * stride, *new[-1])
        m.verts[b], spheres[b] = bytes(out), sphere(new)[0]
        if stride == 24 and (most is None or inside > most[0]):
            most = inside, b, points
    if most is None:
        raise ValueError("the mountains around were not found")
    box = [min(old[0], ground.x0 - dx) - 60, min(old[2], ground.z0 - dz) - 60,
           max(old[3], ground.x0 + wide - dx) + 60, max(old[5], ground.z0 + long - dz) + 60]
    fill(m, *most[1:], was, bend, box, spare)


def replace(data, ground, sky=()):
    """The model with this ground in place of the level's own."""
    m = Model(data)
    hit, look = Hit(m.hit), looks(m)
    if SNOW not in look or PACKED not in look:
        raise ValueError("the level has no snow to draw with")
    look.setdefault(HARD, look[PACKED])             # not every level has ice of its own
    cells = [hit.cell(i) for i in range(hit.count)]
    own = [c for c in cells if c[13] & 1 and c[7] == 28]
    want = [(tc, tr) for tr in range(ground.rows // TILE) for tc in range(ground.cols // TILE)]
    if len(want) > len(own):
        raise ValueError("%d tiles, and this level has room for %d" % (len(want), len(own)))
    # A draw of the level's with each surface's usual look, to make ours from.
    like = {}
    for s in set(ground.surface):
        if s not in look:
            raise ValueError("this level has nothing to draw surface %d with" % s)
        like[s] = next(w for w in m.draws if tuple(w[4:6]) == look[s][0])
    spheres = [m.spheres[18 * k:18 * k + 18] for k in range(len(m.verts))]
    below = min(ground.height) - 500
    was = {}                                        # how high the level's own ground was, for the mountains around
    for c in own:
        for x, y, z in (struct.unpack_from("<3f", m.verts[c[6]], at) for at in range(0, len(m.verts[c[6]]) - 11, c[7])):
            was.setdefault((math.floor(x / FILL), math.floor(z / FILL)), []).append(y)
    was = {k: sum(q) / len(q) for k, q in was.items()}
    new = []
    for (tc, tr), c in zip(want, own):
        present, b = sorted(surfaces(ground, tc, tr), reverse=True), c[6]
        xyz, verts, index, draws, tris, deep = tile(ground, tc, tr, present)
        m.records[b][6:8] = len(draws), 48 * len(m.draws)
        for s, (start, count) in zip(present, draws):
            m.draws.append(like[s][:1] + [start, count] + like[s][3:])
        m.verts[b], m.index[b], m.records[b][10] = verts, index.tobytes(), len(xyz)
        spheres[b], box = sphere(xyz)
        box[1], box[4] = box[1] - 0.1, box[4] + 0.1     # a flat tile's box isn't flat
        new.append((box, b, c[14], present[0] if len(present) == 1 else None, tris, deep))
    # Everything else that stood on the level's ground goes out of sight.
    kept = {n[1] for n in new}
    for c in cells:
        b = c[6]
        if b in kept or b in sky:
            continue
        spheres[b] = hide(m, b, (ground.x0, below, ground.z0))
    surround(m, ground, hit, {c[6] for c in cells}, spheres, was)
    m.spheres = b"".join(spheres) + m.spheres[18 * len(spheres):]     # AU2 has a few more
    m.hit = make_hit(sorted(new, key=lambda n: n[1]))
    return m.write()


def dress(data, piled):
    """The model with more snow on it: (triangle, its corners' normals, how
    far their texture is pulled along x and z) each, drawn as the
    slope's own packed snow is, in the tile it lies over. Only to be seen: the
    lookup stays as it was, and src/mountain.c is what a rider rides on."""
    if not piled:
        return data
    m = Model(data)
    hit, look = Hit(m.hit), looks(m)
    cells = [c for c in (hit.cell(i) for i in range(hit.count)) if c[13] & 1 and c[7] == 28 and m.records[c[6]][9] == 28]
    like = next(w for w in m.draws if tuple(w[4:6]) == look[PACKED][0])
    parts = {}
    for tri, normals, pulls in piled:
        x, z = sum(p[0] for p in tri) / 3, sum(p[2] for p in tri) / 3
        c = min(cells, key=lambda c: (max(c[0] - x, 0, x - c[3]) + max(c[2] - z, 0, z - c[5]), c[6]))
        parts.setdefault(c[6], []).append((tri, normals, pulls))
    for b, some in parts.items():
        place, verts, index, r = {}, [], array("H"), m.records[b]
        for tri, normals, pulls in some:
            three = []
            for p, n, (u, w) in zip(tri, normals, pulls):
                v = struct.pack("<3fI2fI", *p, pack_normal(n), *laid(PACKED, p[0] + u, p[2] + w), 0)
                if v not in place:
                    place[v] = r[10] + len(verts)
                    verts.append(v)
                three.append(place[v])
            # In a strip every other triangle is the other way round: each of
            # these begins at an even place.
            a, b3, c3 = three
            if index:
                index.extend((index[-1], a))
                if len(index) % 2:
                    index.append(a)
            index.extend((a, c3, b3))
        if r[10] + len(verts) > 65535:
            raise ValueError("too much snow in one place")
        old = m.index[b]
        old += old[-2:] * (len(old) // 2 % 2)
        start = len(old) // 2
        m.verts[b] += b"".join(verts)
        m.index[b] = old + index.tobytes()
        r[10] += len(verts)
        draws = [m.draws[q] for q in m.of[b]] + [like[:1] + [start, len(index) - 2] + like[3:]]
        r[6:8] = len(draws), 48 * len(m.draws)
        m.draws += [list(w) for w in draws]
        points = [struct.unpack_from("<3f", m.verts[b], k) for k in range(0, len(m.verts[b]), 28)]
        m.spheres = m.spheres[:18 * b] + sphere(points)[0] + m.spheres[18 * b + 18:]
    return m.write()


def check(data, whole=True):
    """Reads a level's lookup as the game does. Returns what is in it.
    whole: every tile has to be in the level's tree (the disc's AU2 has a
    flat patch of two triangles that isn't)."""
    m = Model(data)
    hit = Hit(m.hit)
    if hit.size != len(m.hit):
        raise ValueError("the lookup's size is wrong")
    seen, todo = set(), [0]
    while todo:
        i = todo.pop()
        n = hit.node(i)
        if n[10] or n[11]:
            if not (0 <= n[6] <= 2 and i < n[10] < n[11]):
                raise ValueError("node %d of the level's tree" % i)
            todo += [n[10], n[11]]
        else:
            for k in range(n[9], n[9] + n[8]):
                c = struct.unpack_from("<H", hit.d, hit.lists + 2 * k)[0]
                if not overlaps(hit.cell(c)[:6], n[:6]):
                    raise ValueError("cell %d is in the wrong place of the level's tree" % c)
                seen.add(c)
    if whole and {i for i in range(hit.count) if hit.cell(i)[13] & 1} - seen:
        raise ValueError("cells the level's tree doesn't reach")
    total = 0
    for i in range(hit.count):
        c = hit.cell(i)
        if not c[13] & 1:
            continue
        v, ids = m.verts[c[6]], struct.unpack("<%dH" % (len(m.index[c[11]]) // 2), m.index[c[11]])
        point = lambda q: struct.unpack_from("<3f", v, c[7] * q)
        found, first = set(), c[9] // 40
        for k in range(first, first + c[8]):
            leaf = hit.leaf(k)
            if not leaf:
                continue
            box, tris, at = leaf
            for t in tris:
                p = [point(q) for q in ids[t:t + 3]]
                b = [min(q[a] for q in p) for a in range(3)] + [max(q[a] for q in p) for a in range(3)]
                if not overlaps([q - 0.1 for q in b[:3]] + [q + 0.1 for q in b[3:]], box):
                    raise ValueError("triangle %d of cell %d is in the wrong leaf" % (t, i))
            if c[15] == 0xFFFF:
                n = 0
                while n < len(tris):
                    n += struct.unpack_from("<H", hit.d, at)[0]
                    at += 4
                if n != len(tris):
                    raise ValueError("the surfaces of a leaf in cell %d" % i)
            found.update(tris)
        if len(found) != c[10] & 0xFFFF:
            raise ValueError("cell %d has %d triangles and its tree %d" % (i, c[10] & 0xFFFF, len(found)))
        total += len(found)
    return {"tiles": sum(hit.cell(i)[13] & 1 for i in range(hit.count)), "triangles": total}


# ---- sun and shadow ------------------------------------------------------------------

def raised(piled):
    """How high piled snow stands, for each square metre: {(x, z): y}."""
    out = {}
    for (a, b, c), *_ in piled:
        ux, uz, vx, vz = b[0] - a[0], b[2] - a[2], c[0] - a[0], c[2] - a[2]
        d = ux * vz - uz * vx
        if abs(d) < 1e-9:
            continue
        for i in range(math.floor(min(a[0], b[0], c[0])), math.floor(max(a[0], b[0], c[0])) + 1):
            for k in range(math.floor(min(a[2], b[2], c[2])), math.floor(max(a[2], b[2], c[2])) + 1):
                px, pz = i + 0.5 - a[0], k + 0.5 - a[2]
                p, q = (px * vz - pz * vx) / d, (ux * pz - uz * px) / d
                if p >= 0 and q >= 0 and p + q <= 1:
                    y = a[1] + p * (b[1] - a[1]) + q * (c[1] - a[1])
                    out[i, k] = max(y, out.get((i, k), y))
    return out


def shade(xpr, ground, box, sun, trees=(), lamps=(), piled=()):
    """Lightmap.xpr for this ground: white where the sun gets to. box: the
    level's (x0, z0, x1, z1); sun: the direction towards it; trees: (x, foot,
    z, height, width). The picture's u runs against x, its v with z. A level
    by night has the moon's light in the picture's alpha, and that of its
    lamps (lamps.Lamp) in the colours; by day they are left out. piled: the
    snow on the ground, as for dress."""
    form = struct.unpack_from("<I", xpr, 24)[0]
    kind, mips, wide, high = form >> 8 & 255, form >> 16 & 15, 1 << (form >> 20 & 15), 1 << (form >> 24 & 15)
    if xpr[:4] != b"XPR0" or kind not in (0x0C, 0x0E) or min(wide, high) < 256:
        raise ValueError("this level's light picture is not as expected")
    nx, nz = wide // 4, high // 4                   # one colour a block of 4 x 4
    x0, z0, x1, z1 = box
    long = math.hypot(sun[0], sun[2])
    dx, dz, up = sun[0] / long, sun[2] / long, max(sun[1] / long, 0.3)
    h, w, step = ground.height, ground.cols + 1, ground.step

    def height(x, z):
        c, r = (x - ground.x0) / step, (z - ground.z0) / step
        if not (0 <= c < ground.cols and 0 <= r < ground.rows):
            return None
        a, b = int(c), int(r)
        c, r = c - a, r - b
        i = b * w + a
        return (h[i] * (1 - c) + h[i + 1] * c) * (1 - r) + (h[i + w] * (1 - c) + h[i + w + 1] * c) * r

    light = bytearray(b"\x01" * (nx * nz))
    for j in range(nz):
        z = z0 + (j + 0.5) / nz * (z1 - z0)
        for i in range(nx):
            x = x1 - (i + 0.5) / nx * (x1 - x0)
            y = height(x, z)
            if y is not None:
                t = step
                while t < 40 * step:
                    over = height(x + dx * t, z + dz * t)
                    if over is None:
                        break
                    if over > y + up * t + 0.3:
                        light[j * nx + i] = 0
                        break
                    t *= 1.35
    # Trees are finer, a point at a time: lines across their shadow.
    dark, px, pz = bytearray(wide * high), wide / (x1 - x0), high / (z1 - z0)
    near = 0.8 / max(px, pz)
    for x, foot, z, tall, broad in trees:
        t = 0.0
        while t * up < tall:
            sx, sz = x - dx * t, z - dz * t
            y = height(sx, sz)
            left = 1 - (t * up + (y or foot) - foot) / tall     # of the tree, over this point of its shadow
            if y is None or left <= 0:
                break
            half = max(0.4, broad * min(1, 1.3 * left) * (1 if t * up > 0.12 * tall else 0.25))
            u, v = (x1 - sx) * px, (sz - z0) * pz
            for k in range(-int(half / near), int(half / near) + 1):
                p, q = int(u + dz * k * near * px), int(v + dx * k * near * pz)
                if 0 <= p < wide and 0 <= q < high:
                    dark[q * wide + p] = 1
            t += near

    # Jumps and pipes: from each square metre of them, down along the light.
    stands = raised(piled)
    for (i, k), y in stands.items():
        x, z = i + 0.5, k + 0.5
        if y < (height(x, z) or y) + 0.3:
            continue
        t = 0.8
        while t < 40:
            sx, sz = x - dx * t, z - dz * t
            snow = height(sx, sz)
            if snow is None or y - up * t < snow:
                break
            if y - up * t > stands.get((math.floor(sx), math.floor(sz)), snow) + 0.3:
                for a in (-0.5, 0.0, 0.5):
                    p, q = int((x1 - sx + dz * a) * px), int((sz - z0 + dx * a) * pz)
                    if 0 <= p < wide and 0 <= q < high:
                        dark[q * wide + p] = 1
            t += 0.5

    out, full, none = bytearray(xpr[:32]), (31 << 11 | 63 << 5 | 31), 0
    pools = L.blocks(lamps, height, nx, nz, box) if kind == 0x0E and lamps else {}
    glows = {k: [sum(c) / 4 for c in zip(*four)] for k, four in pools.items()}
    parts = array("B", bytes(nx * nz))              # how much of a block is lit, of 16, for the smaller pictures
    bits = {bytes(b >> k & 1 for k in range(4)): b for b in range(16)}
    for k, lit in enumerate(light):
        mask, at = 0 if lit else 0xFFFF, k // nx * 4 * wide + k % nx * 4
        if lit:
            for q in range(4):
                mask |= bits[bytes(dark[at + q * wide:at + q * wide + 4])] << 4 * q
        parts[k] = 16 - bin(mask).count("1")
        if kind == 0x0C:
            pick = sum(1 << 2 * b for b in range(16) if mask >> b & 1) if mask not in (0, 0xFFFF) else 0
            c = none if mask == 0xFFFF else full
            out += struct.pack("<2HI", c, none if pick else c, pick)
        elif k in pools:
            out += L.lit_block(pools[k], mask)
        else:
            out += sum(15 << 4 * b for b in range(16) if not mask >> b & 1).to_bytes(8, "little") + bytes(8)
    for _ in range(1, mips):
        wide, high = max(1, wide // 2), max(1, high // 2)
        a, b = max(1, wide // 4), max(1, high // 4)
        fx, fz = nx // a, nz // b
        parts = array("B", (sum(parts[(j * fz + q) * nx + i * fx + p] for q in range(fz) for p in range(fx)) // (fx * fz)
                            for j in range(b) for i in range(a)))
        small = {}
        for k, c in glows.items():
            to = small.setdefault(min(k // nx // fz, b - 1) * a + min(k % nx // fx, a - 1), [0, 0, 0])
            for q in range(3):
                to[q] += c[q] / (fx * fz)
        glows, nx, nz = small, a, b
        for k, lit in enumerate(parts):
            if kind == 0x0E:
                c = L.to565(glows[k]) if k in glows else 0
                out += (min(15, max(lit, round(max(glows.get(k, (0,))) * 18))) * 0x1111111111111111).to_bytes(8, "little") + struct.pack("<2HI", c, c, 0)
            else:
                c = lit * 31 // 16
                out += struct.pack("<2HI", c << 11 | c << 6 | c, c << 11 | c << 6 | c, 0)
    out += bytes(max(0, len(xpr) - len(out)))
    if len(out) != len(xpr):
        raise ValueError("this level's light picture has another size")
    return bytes(out)
