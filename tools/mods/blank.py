"""A blank mountain: one whose ground is in its own file.

mountain.py builds on a slope of the disc's; a mountain with a "ground" (a
grid of heights and surfaces, from the editor's brushes) takes the place of
that slope. This turns what such a file has into what the level's files hold:
the ground (ground.py), where a rider starts, the finish, the edges and the
lines down the hill (<L>.bnd), photographers, lifts, sun and shadow.

docs/mountains.md describes the file and the game's formats. The game's own
files are read from the player's copy, and nothing made of them goes into git.
"""
import base64
import binascii
import math
import re
import struct
import sys
import zlib
from array import array

import ground as G
import trees as T

# Slopes that lend their snow and sky: all that a mountain can be on.
LEVELS = ["ML1", "ML2", "LX1", "LX2", "BR2", "BR4", "BK1", "AU2", "HD2", "NZ1"]
STEP = (2.5, 6)                 # metres between two heights
TILES, MAX_TILES = (2, 13), 39  # along a side, and all together: NZ1's room
UNIT, FLOOR = 0.02, 1000.0      # a height's unit in the file; where 0 is in the game, on NZ1
SURFACES = [G.SNOW, G.PACKED, G.HARD, G.ROCK]           # in the file: 0 to 3
POWDER = 0.25                   # metres of loose snow on surface 0
EDGE = 6.0                      # metres from the grid's end to the game's hard edge
WARN = 10.0                     # and from there to the edge it warns at
MAX_STARTS, MAX_RUNS, MAX_POINTS, MAX_PHOTOS = 4, 8, 100, 60


# ---- the file ----------------------------------------------------------------------

def unpack(text, size, what="the ground"):
    """Base64 of zlib data that has to come out as size bytes."""
    try:
        z = zlib.decompressobj()
        out = z.decompress(base64.b64decode(text, validate=True), size + 1)
    except (binascii.Error, ValueError, zlib.error):
        raise ValueError(what + " can't be read")
    if len(out) != size or not z.eof:
        raise ValueError(what + " isn't complete")
    return out


def pack(data):
    return base64.b64encode(zlib.compress(bytes(data), 9)).decode()


def encode(cols, heights, surfaces):
    """heights in metres, row by row; each is written as what it adds to a
    plane through its three neighbours, which packs well."""
    w, h = cols + 1, [int(round(v / UNIT)) for v in heights]
    out = array("H")
    for i, v in enumerate(h):
        c, up = i % w, i >= w
        a, b, d = h[i - 1] if c else 0, h[i - w] if up else 0, h[i - w - 1] if c and up else 0
        out.append((v - a - b + d) & 0xFFFF)
    if sys.byteorder == "big":
        out.byteswap()
    return {"heights": pack(out.tobytes()), "surfaces": pack(surfaces)}


def decode(g):
    cols, rows = g["tilesX"] * G.TILE, g["tilesZ"] * G.TILE
    w = cols + 1
    d = array("H", unpack(g["heights"], 2 * w * (rows + 1)))
    if sys.byteorder == "big":
        d.byteswap()
    h = array("H", bytes(len(d) * 2))
    for i, v in enumerate(d):
        c, up = i % w, i >= w
        a, b, e = h[i - 1] if c else 0, h[i - w] if up else 0, h[i - w - 1] if c and up else 0
        h[i] = (v + a + b - e) & 0xFFFF
    kinds = unpack(g["surfaces"], cols * rows)
    if max(kinds) >= len(SURFACES):
        raise ValueError("the ground has an unknown surface")
    return [v * UNIT for v in h], kinds


def forest(t):
    """The trees' records (trees.RECORD) in a mountain's file."""
    data = unpack(t["places"], T.RECORD.size * t["count"], "the forest")
    if any(k >= len(T.FORESTS[t["forest"]]) for k in data[::T.RECORD.size]):
        raise ValueError("the forest has an unknown kind of tree")
    return data


def tree_problems(t, only, bad):
    if not isinstance(t, dict):
        return bad("the forest is not a forest")
    only(t, ("forest", "count", "places"), "the forest")
    if not isinstance(t.get("forest"), str) or t["forest"] not in T.FORESTS:
        return bad("the forest has to be one of " + ", ".join(T.FORESTS))
    if type(t.get("count")) is not int or not 1 <= t["count"] <= T.MAX_TREES:
        return bad("the forest has to have 1 to %d trees" % T.MAX_TREES)
    if not isinstance(t.get("places"), str):
        return bad("the forest's places are missing")
    try:
        forest(t)
    except ValueError as e:
        bad(str(e))


def problems(m, number, only, bad):
    """What is wrong with the parts only a blank mountain has."""
    g = m["ground"]
    if "trees" in m:
        tree_problems(m["trees"], only, bad)
    if not isinstance(g, dict):
        return bad("the ground is missing")
    only(g, ("tilesX", "tilesZ", "step", "heights", "surfaces"), "the ground")
    fine = True
    for k in ("tilesX", "tilesZ"):
        if type(g.get(k)) is not int or not TILES[0] <= g[k] <= TILES[1]:
            bad("the ground's %s has to be a whole number from %d to %d" % ((k,) + TILES))
            fine = False
    if fine and g["tilesX"] * g["tilesZ"] > MAX_TILES:
        bad("the ground has %d tiles; the most is %d" % (g["tilesX"] * g["tilesZ"], MAX_TILES))
        fine = False
    step = g.get("step")
    if isinstance(step, bool) or not isinstance(step, (int, float)) or not STEP[0] <= step <= STEP[1]:
        bad("the ground's step has to be from %g to %g" % STEP)
        fine = False
    for k in ("heights", "surfaces"):
        if not isinstance(g.get(k), str):
            bad("the ground's %s are missing" % k)
            fine = False
    if not fine:
        return None
    try:
        decode(g)
    except ValueError as e:
        bad(str(e))
    wide, long = g["tilesX"] * G.TILE * step, g["tilesZ"] * G.TILE * step

    def spot(p, what):
        number(p.get("x"), EDGE, wide - EDGE, what + ": x")
        number(p.get("z"), EDGE, long - EDGE, what + ": z")

    def some(key, least, most, what):
        v = m.get(key, [])
        if not isinstance(v, list) or not least <= len(v) <= most:
            bad("there have to be %d to %d %s" % (least, most, what))
            return []
        return v

    for n, s in enumerate(some("starts", 1, MAX_STARTS, "start points"), 1):
        if not isinstance(s, dict):
            bad("start %d is not a start point" % n)
            continue
        only(s, ("x", "z", "rotation"), "start %d" % n)
        spot(s, "start %d" % n)
        number(s.get("rotation", 0), -360, 360, "start %d: rotation" % n)
    f = m.get("finish")
    if not isinstance(f, dict):
        bad("the finish is missing")
    else:
        only(f, ("x", "z", "rotation", "width", "length"), "the finish")
        spot(f, "the finish")
        number(f.get("rotation", 0), -360, 360, "the finish: rotation")
        number(f.get("width", 60), 10, 400, "the finish: width")
        number(f.get("length", 40), 10, 400, "the finish: length")
    for n, line in enumerate(some("runs", 0, MAX_RUNS, "lines"), 1):
        if not isinstance(line, list) or not 2 <= len(line) <= MAX_POINTS:
            bad("line %d has to have 2 to %d points" % (n, MAX_POINTS))
            continue
        for p in line:
            if not isinstance(p, list) or len(p) != 2:
                bad("line %d has a broken point" % n)
                break
            spot({"x": p[0], "z": p[1]}, "line %d" % n)
    for n, p in enumerate(some("photos", 0, MAX_PHOTOS, "photographers"), 1):
        if not isinstance(p, dict):
            bad("photographer %d is not a place" % n)
            continue
        only(p, ("x", "z"), "photographer %d" % n)
        spot(p, "photographer %d" % n)
    return None


# ---- the slope ---------------------------------------------------------------------

class Slope:
    """The ground of a blank mountain, as mountain.py asks a level for its."""

    def __init__(self, g, floor=FLOOR):
        self.heights, self.kinds = decode(g)
        self.cols, self.rows, self.step = g["tilesX"] * G.TILE, g["tilesZ"] * G.TILE, g["step"]
        self.wide, self.long = self.cols * self.step, self.rows * self.step
        self.heights = [h + floor for h in self.heights]
        self.lo, self.hi = min(self.heights), max(self.heights)

    def height(self, x, z):
        c, r = x / self.step, z / self.step
        if not (0 <= c <= self.cols and 0 <= r <= self.rows):
            return None
        a, b = min(int(c), self.cols - 1), min(int(r), self.rows - 1)
        u, v, w = c - a, r - b, self.cols + 1
        i, h = b * w + a, self.heights
        if v >= u:                              # the two triangles of a quad, as drawn
            return h[i] + (h[i + w] - h[i]) * v + (h[i + w + 1] - h[i + w]) * u
        return h[i] + (h[i + 1] - h[i]) * u + (h[i + w + 1] - h[i + 1]) * v

    def ground(self):
        w = self.cols + 1
        deep = array("f", bytes(4 * len(self.heights)))
        for i, k in enumerate(self.kinds):      # a corner has loose snow if all round it have
            if k == 0:
                q = i // self.cols * w + i % self.cols
                for j in (q, q + 1, q + w, q + w + 1):
                    deep[j] += POWDER / 4
        return G.Ground(0.0, 0.0, self.step, self.cols, self.rows, self.heights,
                        [SURFACES[k] for k in self.kinds], deep)

    def extent(self):
        """The level's outer limits: what its light picture is laid over."""
        return [-40.0, self.lo - 60, -40.0], [self.wide + 40, self.hi + 60, self.long + 40]


def turned(x, z, rotation, s, t):
    r = math.radians(rotation)
    return x + s * math.sin(r) + t * math.cos(r), z + s * math.cos(r) - t * math.sin(r)


# ---- the level's files -------------------------------------------------------------

def boundary(m, slope):
    """<L>.bnd: the finish, the edge the game warns at, the edge it turns a
    rider back at, and the lines down the hill as pairs of points."""
    f = m["finish"]
    w, n = f.get("width", 60) / 2, f.get("length", 40)
    inside = lambda p: (min(max(p[0], 1.0), slope.wide - 1), min(max(p[1], 1.0), slope.long - 1))
    finish = [inside(turned(f["x"], f["z"], f.get("rotation", 0), s, t)) for s, t in ((0, -w), (n, -w), (n, w), (0, w))]
    ring = lambda d: [(d, d), (slope.wide - d, d), (slope.wide - d, slope.long - d), (d, slope.long - d)]
    lines = m.get("runs") or [[[s["x"], s["z"]], [f["x"], f["z"]]] for s in m["starts"]]
    out = b""
    for p in (finish, ring(EDGE + WARN), ring(EDGE)):
        out += struct.pack("<I", len(p)) + b"".join(struct.pack("<3f", x, 0, z) for x, z in p)
    pairs = [(a, b) for line in lines for a, b in zip(line, line[1:])]
    return out + struct.pack("<I", len(pairs)) + b"".join(
        struct.pack("<6f", a[0], 0, a[1], b[0], 0, b[1]) for a, b in pairs)


def ahead(m, slope, s):
    """Which way a start points: a unit vector along the snow."""
    x, z = turned(0, 0, s.get("rotation", 0), 1, 0)
    a, b = slope.height(s["x"], s["z"]), slope.height(s["x"] + 6 * x, s["z"] + 6 * z)
    y = (b - a) / 6 if b is not None else 0
    n = math.sqrt(1 + y * y)
    return x / n, y / n, z / n


def starts(script, m, slope, tools):
    """The level's list of start points with this mountain's in their place."""
    like = next(script[a:b] for a, b in tools.tables(script)
                if tools.field(script[a:b], "Type") == "Normal" and tools.field(script[a:b], "SnowSkate") == "false"
                and tools.field(script[a:b], "IsDebugOnly") == "false")
    name, own, ids = tools.shown(m["name"]) or tools.mountain_id(m), [], []
    for n, s in enumerate(m["starts"]):
        d = ahead(m, slope, s)
        # Seen from behind and above, down the run.
        back = [s["x"] - 16 * d[0], s["z"] - 16 * d[2]]
        y = max(slope.height(*back) or 0, slope.height(s["x"], s["z"])) + 9
        look = (d[0], d[1] - 0.25, d[2])
        far = math.sqrt(sum(v * v for v in look))
        block = like
        put = {"DropLoc": (s["x"], slope.height(s["x"], s["z"]) + 1, s["z"]), "DropDir": d,
               "CamLoc": (back[0], y, back[1]), "CamDir": [v / far for v in look]}
        for key, at in put.items():
            for axis, v in zip("XYZ", at):
                block, k = re.subn(r"\b%s%s = %s" % (key, axis, tools.FLOAT), "%s%s = %.4f" % (key, axis, v), block)
                if k != 1:
                    raise ValueError("a start point of the level has no %s%s" % (key, axis))
        ids.append("Custom%d" % (n + 1))
        block = re.sub(r'\bID = "[^"]*"', 'ID = "%s"' % ids[-1], block)
        block = re.sub(r"\bIndex = \d+", "Index = %d" % n, block)
        own.append(tools.set_name(block, "DisplayName", name if len(m["starts"]) == 1 else "%s %d" % (name, n + 1)))
    if len(tools.tables(script)) < len(own):
        raise ValueError("the level has fewer start points than this mountain")
    left = iter(own)
    return tools.keep_tables(script, lambda _: next(left, None)), ids


def floor_of(level, box):
    """Where the lowest snow goes: about as high as the level's own runs end,
    so that the mountains around fit."""
    return FLOOR if level == "NZ1" else float(round(box[1] + 0.25 * (box[4] - box[1])))


# The light where a level's sky has no sun to go by: clouds, and the moon.
LIGHT = {"LX1": (12000, 16000, -12000), "ML2": (2000, 9000, 12000), "AU2": (3000, 9000, 12000)}


def sun_of(level, script, box):
    """The direction towards the sun, from the level's flare in the sky."""
    found = re.search(r"LensFlare = \{([^}]*)\}", script)
    if not found:
        return LIGHT[level]
    return [float(v) - (a + b) / 2 for v, a, b in zip(found.group(1).split(","), box[:3], box[3:])]


def without_lifts(script):
    """The level's list of objects without its lifts: they ran up its own hill."""
    return re.sub(r'^    \{\r?\n      Type = "LiftChairManager",.*?^    \},?\r?\n', "", script, flags=re.S | re.M)


def level_info(script, slope, box):
    lo, hi = slope.extent()
    # The light of the mountains around is laid over them by their place too.
    dx, dz = G.moved(box, slope.wide / 2, slope.long / 2)
    put = [("MinLevelExt", lo), ("MaxLevelExt", hi)]
    for key in ("MinPanoExt", "MaxPanoExt"):
        found = re.search(r"\b%s = \{([^}]*)\}" % key, script)
        if found:
            x, y, z = (float(v) for v in found.group(1).split(","))
            put.append((key, (x + dx, y, z + dz)))
    for key, v in put:
        script, n = re.subn(r"\b%s = \{[^}]*\}" % key, "%s = {%.3f, %.3f, %.3f}" % (key, *v), script)
        if n != 1:
            raise ValueError("the level's extent was not found")
    return script


def photographers(script, m, slope):
    """Two lists of the same length: the icons in the air, and the people
    under them, who look at the run. The game's own mountains have 18 to 43,
    65 to 115 m apart, 6 to 11 m from their icon; every line without enough
    of the maker's gets some like that."""
    lines = m.get("runs") or [[[s["x"], s["z"]], [m["finish"]["x"], m["finish"]["z"]]] for s in m["starts"]]
    spots = [(p["x"], p["z"]) for p in m.get("photos", [])]
    taken = [(i["x"], i["z"]) for i in m["items"]]
    along = []                                  # every 10 m of the lines, and which way they go
    for line in lines:
        for a, b in zip(line, line[1:]):
            n = max(1, int(math.dist(a, b) / 10))
            along += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n,
                       math.atan2(b[0] - a[0], b[1] - a[1])) for k in range(n)]
    far = lambda x, z, others: min((math.hypot(x - a, z - b) for a, b in others), default=1e9)
    there = [min(along, key=lambda p: (p[0] - x) ** 2 + (p[1] - z) ** 2)[:2] for x, z in spots]
    for x, z, r in along[3:-3] or along:
        if len(spots) >= MAX_PHOTOS:
            break
        if far(x, z, there) < 80:
            continue
        sides = [(x + t * math.cos(r), z - t * math.sin(r)) for t in ((9, -9, 11, -11, 7, -7) if len(spots) % 2 else (-9, 9, -11, 11, -7, 7))]
        sides = [(min(max(a, EDGE), slope.wide - EDGE), min(max(b, EDGE), slope.long - EDGE)) for a, b in sides]
        spots.append(max(sides, key=lambda p: min(6, far(*p, taken), far(*p, [q[:2] for q in along]))))    # clear of things and runs
        there.append((x, z))
    while len(spots) < 8:                       # the game picks some of them each time
        x, z, r = along[len(spots) * (len(along) - 1) // 8]
        side = 9 if len(spots) % 2 else -9
        spots.append((min(max(x + side * math.cos(r), EDGE), slope.wide - EDGE), min(max(z - side * math.sin(r), EDGE), slope.long - EDGE)))
    icons, people = [], []
    for x, z in spots:
        near = min(along, key=lambda p: (p[0] - x) ** 2 + (p[1] - z) ** 2)
        y = slope.height(near[0], near[1])
        icons.append(((near[0], y + 10, near[1]), 90))
        people.append(((x, slope.height(x, z), z), math.degrees(math.atan2(near[0] - x, near[1] - z)) % 360))
    lists = [icons, people]

    def write(_):
        return "ScriptedObjectData = {" + ",".join(
            "{Position = {%.3f, %.3f, %.3f}, Rotation = %.2f}" % (*p, r) for p, r in lists.pop(0)) + "}"
    script, n = re.subn(r"ScriptedObjectData = \{(?:\s*\{\s*Position = \{[^}]*\},\s*Rotation = [-\d.]+\s*\},?)+\s*\}",
                        lambda q: write(q) if lists else q.group(0), script)
    if lists or n != 2:
        raise ValueError("the level's photographers were not found")
    return script


# ---- trees -------------------------------------------------------------------------

def tree_files(m, slope, read):
    """<L>.trees and <L>.treehit for this mountain, and its trees as their
    shadows need them (ground.shade); None where the level has no trees and
    needs none. read(level): that level's two files, None where it has none."""
    own, t = read(m["level"]), m.get("trees")
    if not own and not t:
        return None
    home = T.Forest(*own) if own else None
    if not t:                                   # the level's own have to go: one bush is left, out of sight
        return home.write([(0, 0.0, 1.0, 0.0, slope.lo - 400, 0.0)]) + ([],)
    kind = t["forest"] if t["forest"] != m["level"] else None
    wood = T.Forest(*read(kind)) if kind else home
    clear = [(s["x"], s["z"]) for s in m["starts"]]
    stand = [p for p in T.places(t, forest(t), slope) if all(math.dist((p[3], p[5]), c) > 4 for c in clear)]
    if not stand:
        stand = [(0, 0.0, 1.0, 0.0, slope.lo - 400, 0.0)]
    shadows = [(x, y, z) + tuple(v * size * wood.usual[model] for v in wood.shape[model])
               for model, _, size, x, y, z in stand]
    return wood.write(stand, home.rest if home else None) + (shadows,)


# ---- lifts -------------------------------------------------------------------------

LIFTS = {1: ("MM_LiftChair_Quad", 25), 2: ("LX_Lifts_Gondola", 45)}     # the game's own, metres apart
LIFT_SPEED = 5
LIFT = """{
      Type = "LiftChairManager",
      Name = "LiftChairManager%d",
      TypeSpecificData = {StartNodeName = "REA_Lift%dStart", ObserverProbability = %s, Speed = %d,
        PGFName = "%s", LiftChairSpacing = %d, PathName = "%s_Lifts", ObserverPGFName = "M_Observer_Lift"}
    }"""


def lift_files(script, level, lifts):
    """lifts: (closed line of points, kind) each. The level's script with
    them, and <L>_Lifts.pth: the lines as one numbered graph."""
    nodes, links, roots = [], [], []
    objects = ""
    for n, (line, kind) in enumerate(lifts, 1):
        first = len(nodes)
        nodes += line
        links += [(first + k, first + (k + 1) % len(line)) for k in range(len(line))]
        d = [b - a for a, b in zip(line[0], line[1])]
        far = math.sqrt(sum(v * v for v in d))
        roots.append("{RootName = \"REA_Lift%dStart\", RootNode = %d, RootNodeVector = {%.6f, %.6f, %.6f}}"
                     % (n, first, *(v / far for v in d)))
        model, apart = LIFTS[kind]
        objects += "\n    " + LIFT % (n, n, 0.3 if kind == 1 else 0, LIFT_SPEED, model, apart, level) + ","
    found = re.search(r"ScriptedObjects = \{.*?\bObjects = \{", script, re.S)
    if not found:
        raise ValueError("the level's script has no list of objects")
    path = "Path = {\n  Connections = {%s},\n  DefaultGroups = {[1] = {Connections = {%s}, GroupName = \"%s_Lifts\"}},\n" \
           "  EnterGroups = {},\n  Header = {NumberOfConnections = %d, NumberOfNodes = %d, StartNodes = {%s}},\n" \
           "  LockGroups = {},\n  Nodes = {%s}\n}\n" % (
               ", ".join("{EndNode = %d, StartNode = %d}" % (b, a) for a, b in links),
               ", ".join(str(k) for k in range(len(links))), level, len(links), len(nodes), ", ".join(roots),
               ", ".join("{%.3f, %.3f, %.3f}" % tuple(p) for p in nodes))
    return script[:found.end()] + objects + script[found.end():], path
