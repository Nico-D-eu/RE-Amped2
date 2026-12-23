"""Trees on a blank mountain.

A level's trees are in two files: <L>.trees, what is drawn, and <L>.treehit,
the trunks a rider runs into. A mountain says which level's forest it has and
where a tree of which kind stands; this writes both files anew from the
player's own copy. The models, textures and light stay the level's own.

From afar the game draws a tree as a few flat pictures, whose corners, turned
and lit, are in the file for each tree. A new tree gets those of the level's
tree of the same model that is turned the most like it, moved and sized.

docs/mountains.md, "Trees", describes the formats. Nothing made here from the
game's files goes into git.
"""
import math
import struct
from statistics import median

MARK = struct.pack("<2I", 0xFF000001, 0xFF000000)
MAX_TREES = 5000                # the disc's levels have up to 7356
RECORD = struct.Struct("<2B2H") # in a mountain's file: kind, size, x, z
SIZE = (0.5, 1.5)               # a size byte, 0 to 255, in the usual size of the model

# Per level with trees, its kinds and the models of each. The editor's page
# has the same table.
FORESTS = {
    "ML1": (("Firs", (7, 8, 9, 10)), ("Snowy firs", (11, 12, 13, 14, 15)), ("Birches", (2, 3, 4, 5, 6)), ("Bushes", (0, 1))),
    "LX1": (("Snowy firs", (5, 6, 7, 8)), ("Young firs", (1, 3, 4)), ("Bare trees", (0, 2)), ("Bent firs", (9, 10))),
    "BR2": (("Spruces", (4, 5, 6, 7, 8, 9, 10)), ("Pines", (11, 12, 13, 14, 15)), ("Bare oaks", (2, 3)), ("Bushes", (0, 1))),
    "BK1": (("Pines", (0, 1, 2, 3, 4, 5)), ("Snowy firs", (6, 7, 8, 9)), ("Young firs", (12, 13)), ("Bare trees", (10, 11))),
    "AU2": (("Gum trees", (0, 1, 2, 3, 4)), ("Bushes", (5, 6, 7, 8, 9))),
    "HD2": (("Firs", (3, 4, 5, 6)), ("Young firs", (0, 1, 2))),
}


def chance(x, z):
    """A number from 0 to 1 that is always the same for a place: which of a
    kind's models stands there, and how it is turned."""
    n = (x * 374761393 + z * 668265263) & 0xFFFFFFFF
    n = ((n ^ n >> 13) * 1274126177) & 0xFFFFFFFF
    return (n ^ n >> 16) / 4294967296


class Forest:
    """A level's <L>.trees and <L>.treehit."""

    def __init__(self, trees, hit):
        d = self.d = trees
        version, models, groups, _, tag = struct.unpack_from("<f4I", d, 0)
        if abs(version - 2.3) > 0.01 or tag != 0xFF000000 or d[20:24] != b"XPR0":
            raise ValueError("a level's trees are not as expected")
        at = 20 + struct.unpack_from("<I", d, 24)[0]
        count, stride = struct.unpack_from("<2I", d, at + 8)
        self.verts, end = at + 16, at + 16 + count * stride
        at = end + 5 + d[end + 4]                       # the kind of picture, and its corners' format
        if stride != 20 or d[at:at + 8] != MARK:
            raise ValueError("a level's trees are not as expected")
        while True:                                     # the models are of any length: the groups follow a mark
            at = d.find(MARK, at + 1)
            if at < 0:
                raise ValueError("a level's groups of trees were not found")
            found = self._groups(at + 8, models, groups, count)
            if found:
                break
        self.models, self.rest = d[end:at + 8], d[found[1]:]
        self._samples(models, found[0])
        self._posts(hit)

    def _groups(self, at, models, groups, corners):
        d, out, next_corner = self.d, [], 0
        for _ in range(groups):
            if at + 30 > len(d):
                return None
            count = struct.unpack_from("<H", d, at + 28)[0]
            end = at + 30 + 22 * count
            if end + 9 > len(d):
                return None
            stand = [struct.unpack_from("<H5f", d, at + 30 + 22 * k) for k in range(count)]
            first, triangles, _ = struct.unpack_from("<2IB", d, end)
            next_corner += 3 * triangles
            if first != next_corner - 3 * triangles or any(t[0] >= models for t in stand):
                return None
            out.append((stand, first, triangles))
            at = end + 9
        return (out, at) if next_corner == corners and d[at:at + 8] == MARK else None

    def _samples(self, models, groups):
        """Per model, the trees there are: (turn, size, place, corners). Each
        model has its own number of triangles, the same everywhere: the only
        numbers that add up in every group."""
        rows = [([sum(t[0] == m for t in stand) for m in range(models)], n) for stand, _, n in groups]
        each = solve(rows, models)
        self.samples = [[] for _ in range(models)]
        for stand, first, _ in groups:
            at = self.verts + 20 * first
            for model, turn, size, x, y, z in stand:
                n = 60 * each[model]
                if size > 0:
                    self.samples[model].append((turn % math.tau, size, (x, y, z), self.d[at:at + n]))
                at += n
        if not all(self.samples):
            raise ValueError("a level has a tree it never shows")
        self.usual = [median(s[1] for s in one) for one in self.samples]
        self.shape = []                                 # height, and half the crown's width
        for one in self.samples:
            _, s, (x, y, z), corners = one[0]
            points = [struct.unpack_from("<3f", corners, at) for at in range(0, len(corners), 20)]
            self.shape.append(((max(p[1] for p in points) - y) / s, 0.45 * max(math.hypot(p[0] - x, p[2] - z) for p in points) / s))

    def _posts(self, hit):
        """Per model, the trunk: radius, height and foot in the tree's size."""
        version, size, _, _, _, at = struct.unpack_from("<6I", hit, 0)
        count = (size - at) // 24                       # BK1 has more trunks than it says
        if version not in (3, 4) or size != len(hit):
            raise ValueError("a level's trunks are not as expected")
        near, found = {}, [[] for _ in self.samples]
        for k in range(count):
            p = struct.unpack_from("<4fIf", hit, at + 24 * k)
            near[round(p[0]), round(p[2])] = p
        for one, posts in zip(self.samples, found):
            for _, s, (x, y, z), _ in one:
                p = near.get((round(x), round(z)))
                if p:                                   # version 3 has a turn where 4 has what it is made of
                    posts.append((p[3] / s, p[5] / s, (p[1] - y) / s, p[4] if version == 4 else 200))
        if not all(found):
            raise ValueError("a level's trees have no trunks")
        self.posts = [tuple(median(p[k] for p in posts) for k in range(3)) + (max({p[3] for p in posts}, key=[
            p[3] for p in posts].count),) for posts in found]

    def write(self, places, light=None):
        """The two files with a tree at each of places: (model, turn, size, x,
        y, z), size in the model's usual one. light: a level's own light for
        trees, from another Forest's rest."""
        trees, posts = [], []
        for model, turn, size, x, y, z in places:
            turn, one = turn % math.tau, self.samples[model]
            off = lambda s: min(abs(s[0] - turn), math.tau - abs(s[0] - turn))
            like = min(one, key=off)
            s = size * self.usual[model]
            k, (a, b, c), corners = s / like[1], like[2], bytearray(like[3])
            for at in range(0, len(corners), 20):
                p = struct.unpack_from("<3f", corners, at)
                struct.pack_into("<3f", corners, at, x + (p[0] - a) * k, y + (p[1] - b) * k, z + (p[2] - c) * k)
            trees.append((model, like[0], s, x, y, z, bytes(corners)))
            r, high, foot, made = self.posts[model]
            posts.append((x, y + foot * s, z, r * s, made, high * s))
        groups = []
        bunch(trees, groups)
        out, corners, first = b"", [], 0
        for g in groups:
            drawn = b"".join(t[6] for t in g)
            points = [struct.unpack_from("<3f", drawn, at) for at in range(0, len(drawn), 20)]
            box = [(min(p[k] for p in points), max(p[k] for p in points)) for k in range(3)]
            x, z = sum(box[0]) / 2, sum(box[2]) / 2
            low = min(box[1][0], min(t[4] for t in g))
            out += struct.pack("<7fH", x, box[1][1], z, x, low, z, max(math.hypot(p[0] - x, p[2] - z) for p in points), len(g))
            out += b"".join(struct.pack("<H5f", *t[:6]) for t in g) + struct.pack("<2IB", first, len(points) // 3, 1)
            corners.append(drawn)
            first += len(points)
        head = bytearray(self.d[:self.verts])
        struct.pack_into("<I", head, 8, len(groups))
        struct.pack_into("<I", head, self.verts - 8, first)
        return b"".join([bytes(head), *corners, self.models, out, light or self.rest]), make_hit(posts)


def solve(rows, n):
    """Whole numbers x with sum(a * x) == b for each (a, b) of rows."""
    m, done = [[float(v) for v in a] + [float(b)] for a, b in rows], []
    for c in range(n):
        best = max((r for r in range(len(m)) if r not in done), key=lambda r: abs(m[r][c]))
        if abs(m[best][c]) < 1e-6:
            raise ValueError("a level's trees can't be told apart")
        done.append(best)
        p = [v / m[best][c] for v in m[best]]
        m = [p if r == best else [v - q[c] * w for v, w in zip(q, p)] if abs(q[c]) > 1e-12 else q for r, q in enumerate(m)]
    x = [round(m[r][n]) for r in done]
    if any(sum(a * v for a, v in zip(row, x)) != b for row, b in rows) or min(x) < 1:
        raise ValueError("a level's trees can't be told apart")
    return x


def bunch(trees, out, most=45, wide=130):
    """Groups of trees that stand together: the game draws, and from afar
    leaves out, a group at a time."""
    lo, hi = ([f(t[k] for t in trees) for k in (3, 5)] for f in (min, max))
    axis = 0 if hi[0] - lo[0] >= hi[1] - lo[1] else 1
    if len(trees) <= most and hi[axis] - lo[axis] <= wide:
        out.append(trees)
        return
    trees = sorted(trees, key=lambda t: t[3 + 2 * axis])
    half = len(trees) // 2
    bunch(trees[:half], out, most, wide)
    bunch(trees[half:], out, most, wide)


def make_hit(posts, most=30):
    """<L>.treehit: a tree of boxes over the trunks. posts: (x, y, z, radius,
    what it is made of, height)."""
    nodes, order = [], []

    def add(items, box):
        node = [box, 0, 0.0, 0, 0]
        n = len(nodes)
        nodes.append(node)
        if len(items) <= most:
            node[1:3] = len(items), len(order)
            node[0] = [min(p[0] - p[3] for p in items), min(p[1] for p in items), min(p[2] - p[3] for p in items),
                       max(p[0] + p[3] for p in items), max(p[1] + p[5] for p in items), max(p[2] + p[3] for p in items)]
            order.extend(items)
            return n
        axis = 0 if box[3] - box[0] >= box[5] - box[2] else 2
        items = sorted(items, key=lambda p: p[axis] - p[3])     # by the near side, as the disc has them
        half = len(items) // 2
        at = items[half][axis] - items[half][3]
        low, high = list(box), list(box)
        low[axis + 3] = high[axis] = at
        node[1:3] = axis, at
        node[3] = add(items[:half], low)
        node[4] = add(items[half:], high)
        node[0] = [min(nodes[c][0][k] for c in node[3:]) for k in range(3)] + [max(nodes[c][0][k + 3] for c in node[3:]) for k in range(3)]
        return n

    add(list(posts), [min(p[k] - p[3] for p in posts) for k in range(3)] + [max(p[k] + p[3] for p in posts) for k in range(3)])
    out = b"".join(struct.pack("<6fI", *n[0], n[1]) + (struct.pack("<f", n[2]) if n[3] else struct.pack("<I", n[2]))
                   + struct.pack("<2I", *n[3:]) for n in nodes)
    out += b"".join(struct.pack("<4fIf", *p) for p in order)
    return struct.pack("<6I", 4, 24 + len(out), len(nodes), 24, len(order), 24 + 40 * len(nodes)) + out


def places(t, data, slope):
    """Where a mountain's trees stand, from its file: (model, turn, size, x,
    y, z), as Forest.write wants them."""
    kinds, out = FORESTS[t["forest"]], []
    for kind, size, x, z in RECORD.iter_unpack(data):
        luck = chance(x, z)
        models = kinds[kind][1]
        model = models[int(luck * len(models))]
        at = x / 65535 * slope.wide, z / 65535 * slope.long
        round_it = [slope.height(at[0] + a, at[1] + b) for a, b in ((0, 0), (0.8, 0), (-0.8, 0), (0, 0.8), (0, -0.8))]
        foot = min(y for y in round_it if y is not None) - 0.25
        out.append((model, luck * 997 % 1 * math.tau, SIZE[0] + size / 255 * (SIZE[1] - SIZE[0]), at[0], foot, at[1]))
    return out
