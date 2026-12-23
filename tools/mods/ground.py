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
        # Each buffer has its draws one after the other, the first from index 0.
        self.of = []
        for k, w in enumerate(self.draws):
            if w[1] == 0:
                self.of.append([])
            self.of[-1].append(k)
        # Then a record a buffer, 12 words: its place in the list of vertex
        # buffers, 3 words, in the list of index buffers, 1 word, draws, their
        # place, its sphere's place, bytes a vertex, vertices, 0.
        self.records = [list(struct.unpack_from("<12I", self.rest, 4 + 48 * k)) for k in range(n)]
        if len(self.of) != n or any(
                (w[0], w[4], w[6], w[7], w[8], w[9] * w[10]) != (12 * k, 12 * k, len(o), 48 * o[0], 18 * k, len(v))
                for k, (w, o, v) in enumerate(zip(self.records, self.of, self.verts))):
            raise ValueError("a level model's draws are not as expected")

    def write(self):
        h, out, off = self.header, [], []
        h[1], h[2], h[8] = sum(map(len, self.verts)), sum(map(len, self.index)), len(self.hit)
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


def tile(ground, tc, tr, order):
    """One tile: its vertices, indices, triangles, and a draw (start, count)
    for each entry of order, a surface or None for a draw with nothing in it.
    The first draw starts at index 0 and no other does, as in the levels."""
    n, step = TILE + 1, ground.step
    points = [(tc * TILE + c, tr * TILE + r) for r in range(n) for c in range(n)]
    xyz = [ground.point(*p) for p in points]
    verts = b"".join(struct.pack("<3fI2fI", *v, pack_normal(ground.normal(*p)), v[0] * 0.15, v[2] * 0.15, 0)
                     for p, v in zip(points, xyz))
    deep = [ground.powder[r * (ground.cols + 1) + c] for c, r in points]
    index, draws, tris = array("H", (0, 0, 0, 0)), [], []
    of = lambda c, r: ground.surface[(tr * TILE + r) * ground.cols + tc * TILE + c]
    for surface in order:
        if surface is None:                     # a triangle without area
            draws.append([1 if draws else 0, 1])
            continue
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
                run = [q for k in range(c, e + 1) for q in ((r + 1) * n + k, r * n + k)]
                if len(index) > start:              # joined with triangles that have no area
                    index.extend((index[-1], run[0]))
                index.extend(run)
                c = e
        draws.append([start, len(index) - start - 2])
        for t in range(start, len(index) - 2):
            i = index[t:t + 3]
            if len(set(i)) == 3:
                p = [xyz[q] for q in i]
                tris.append(([min(v[k] for v in p) for k in range(3)] + [max(v[k] for v in p) for k in range(3)],
                             t, surface))
    return xyz, verts, index, draws, tris, deep


def sphere(points):
    lo, hi = [min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]
    mid = [(a + b) / 2 for a, b in zip(lo, hi)]
    return struct.pack("<2B4f", 0x42, 0x0F, *mid, max(math.dist(mid, p) for p in points) + 0.1), lo + hi


def replace(data, ground, sky=()):
    """The model with this ground in place of the level's own."""
    m = Model(data)
    hit, look = Hit(m.hit), looks(m)
    if SNOW not in look:
        raise ValueError("the level has no snow to draw with")
    cells = [hit.cell(i) for i in range(hit.count)]
    own = [c for c in cells if c[13] & 1 and c[7] == 28]
    # The surfaces fewest of the level's buffers draw choose first.
    drawn = [{tuple(m.draws[q][4:6]) for q in m.of[c[6]]} for c in own]
    room = lambda present: sum(all(d & set(look.get(s, ())) for s in present) for d in drawn)
    want = sorted(((surfaces(ground, tc, tr), tc, tr) for tr in range(ground.rows // TILE)
                   for tc in range(ground.cols // TILE)), key=lambda w: (room(w[0]), w[1:]))
    if len(want) > len(own):
        raise ValueError("%d tiles, and this level has room for %d" % (len(want), len(own)))
    spheres = [m.spheres[18 * k:18 * k + 18] for k in range(len(m.verts))]
    below = min(ground.height) - 500
    new = []
    for present, tc, tr in want:
        # A draw's materials are its own, so a tile goes in a buffer that
        # draws all its surfaces. The one with the usual looks, then the one
        # with the fewest draws to spare.
        best = None
        for c in own:
            draws, order, odd = m.of[c[6]], [None] * len(m.of[c[6]]), 0
            for s in present:
                at = [(n, k) for n, pair in enumerate(look.get(s, ())) for k, q in enumerate(draws)
                      if tuple(m.draws[q][4:6]) == pair]
                if not at:
                    break
                odd += min(at)[0]
                order[min(at)[1]] = s
            else:
                if best is None or (odd, len(draws)) < best[0]:
                    best = (odd, len(draws)), c, order
        if best is None:
            raise ValueError("no room left for a tile of %s" % ", ".join(map(str, sorted(present))))
        _, c, order = best
        own.remove(c)
        b = c[6]
        xyz, verts, index, draws, tris, deep = tile(ground, tc, tr, order)
        for q, (start, count) in zip(m.of[b], draws):
            m.draws[q][1:3] = start, count
        m.verts[b], m.index[b], m.records[b][10] = verts, index.tobytes(), len(xyz)
        spheres[b], box = sphere(xyz)
        box[1], box[4] = box[1] - 0.1, box[4] + 0.1     # a flat tile's box isn't flat
        new.append((box, b, c[14], min(present) if len(present) == 1 else None, tris, deep))
    # Everything else that stood on the level's ground goes to one point.
    kept = {n[1] for n in new}
    for c in cells:
        b = c[6]
        if b in kept or b in sky:
            continue
        stride, v = c[7], bytearray(m.verts[b])
        spot = ground.x0, below, ground.z0
        for at in range(0, len(v) - 11, stride):
            struct.pack_into("<3f", v, at, *spot)
        m.verts[b], spheres[b] = bytes(v), struct.pack("<2B4f", 0x42, 0x0F, *spot, 0.1)
    m.spheres = b"".join(spheres) + m.spheres[18 * len(spheres):]     # AU2 has a few more
    m.hit = make_hit(sorted(new, key=lambda n: n[1]))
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

def shade(xpr, ground, box, sun, size=2048):
    """Lightmap.xpr for this ground: white where the sun gets to. box: the
    level's (x0, z0, x1, z1); sun: the direction towards it. The picture's u
    runs against x, its v with z."""
    head = xpr[:32]
    if len(xpr) != 32 + size * size // 2:
        raise ValueError("this level's light picture has another size")
    n = size // 4                                   # one colour a block of 4 x 4
    x0, z0, x1, z1 = box
    long = math.hypot(sun[0], sun[2])
    dx, dz, up = sun[0] / long, sun[2] / long, sun[1] / long
    h, w, step = ground.height, ground.cols + 1, ground.step

    def height(x, z):
        c, r = (x - ground.x0) / step, (z - ground.z0) / step
        if not (0 <= c < ground.cols and 0 <= r < ground.rows):
            return None
        a, b = int(c), int(r)
        c, r = c - a, r - b
        i = b * w + a
        return (h[i] * (1 - c) + h[i + 1] * c) * (1 - r) + (h[i + w] * (1 - c) + h[i + w + 1] * c) * r

    out = bytearray(head)
    for j in range(n):
        z = z0 + (j + 0.5) / n * (z1 - z0)
        for i in range(n):
            x = x1 - (i + 0.5) / n * (x1 - x0)
            y, lit = height(x, z), 31
            if y is not None:
                t = step
                while t < 40 * step:
                    over = height(x + dx * t, z + dz * t)
                    if over is None:
                        break
                    if over > y + up * t + 0.3:
                        lit = 0
                        break
                    t *= 1.35
            c = lit << 11 | lit * 2 << 5 | lit
            out += struct.pack("<2HI", c, c, 0)
    return bytes(out)
