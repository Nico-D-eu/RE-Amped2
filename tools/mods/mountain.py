r"""Player-made mountains: from a mountain's JSON file to a mod pack.

    python tools/mods/mountain.py check FILE...
    python tools/mods/mountain.py build FILE... [--project DIR]
    python tools/mods/mountain.py remove ID   [--project DIR]
    python tools/mods/mountain.py menu        [--project DIR]

A mountain (tools/mountain-editor makes them, docs/mountains.md describes
them) says what stands where on one of the game's slopes, who made it and
what its score goals are. It has nothing of the game's in it. `build` puts it
on the player's own copy: it reads the level's snow from game\Levels, sets
the things on it and writes the pack mods\packs\mountain-<id>\:

- mountain.bin: what can be ridden, and what a rider runs into (src/mountain.c);
- loose\Levels\<L>\<L>.res\<L>.rl: the level's rails and the mountain's;
- loose\Levels\<L>\<L>.res\<L>.hp: the same for half- and quarter-pipes;
- loose\Objects\Objects.gfx\REA_<material>_<L>.pgf: what it all looks like,
  this project's own shapes and textures in the game's model format;
- <L>_ScriptedObjectsMap.scm.lua: the level's script, which also places those
  models;
- <L>_Challenges.lua: the mountain's pro and photo scores, the only goals on
  it;
- starts.lua, progress.lua: its start points, under its own name, and a
  career's progress with those and the goals open. The game hands them out in
  the place of the level's (src/mountain.c).

`build` and `remove` end with `menu`, which writes mods\packs\mountains\: the
screens where a player picks original or custom runs, and a mountain.

DIR is a folder with game\ and mods\ in it: this checkout, or an installed
copy of RE-Amped2. The level's scripts are decompiled on the way, which takes
Java and tools/bin/unluac.jar (tools/assets/README.md).

Nothing made here from the game's files goes into git or into a mountain.
"""
import argparse
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blank  # noqa: E402
import ground  # noqa: E402
import lamps  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FORMAT, VERSION = "re-amped2-mountain", 1
LEVELS = ("ML1", "ML2", "LX1", "LX2", "BR2", "BR4", "BK1", "AU2", "HD2", "NZ1")
# The slopes of the game's events and lessons have no pro and photo scores.
LATER = ("BR1", "BR3", "BK2", "AU1", "HD1")
RANKS = ("low", "medium", "high")
MAX_ITEMS, MAX_BYTES = 300, 1024 * 1024
SUNK = 0.04             # metres an element's edge sits under the snow

# Per kind: the sizes it takes, as (smallest, largest, default) in metres
# (curve is a share). The editor's page has the same table.
KINDS = {
    "jump":      {"length": (3, 40, 12), "width": (2, 40, 8), "height": (0.5, 12, 3), "curve": (0, 1, 0.5)},
    "tabletop":  {"length": (8, 80, 30), "width": (2, 40, 8), "height": (0.5, 12, 3), "top": (1, 60, 10)},
    "roller":    {"length": (4, 60, 14), "width": (2, 40, 10), "height": (0.3, 6, 1.5)},
    "quarter":   {"width": (4, 60, 14), "height": (1, 8, 4)},
    "halfpipe":  {"length": (10, 200, 60), "width": (8, 40, 16), "height": (1, 8, 4)},
    "box":       {"length": (1, 60, 10), "width": (0.5, 20, 1.5), "height": (0.2, 6, 0.8)},
    "rail":      {"length": (2, 80, 12), "height": (0.2, 6, 0.8), "endHeight": (0.2, 10, 0.8)},
    "gate":      {"width": (4, 40, 12), "height": (3, 10, 5)},
    "fence":     {"length": (2, 200, 20), "height": (0.5, 3, 1.2)},
    "lift":      {"length": (60, 2500, 400), "height": (6, 20, 9), "style": (1, 2, 1)},
    "banner":    {"style": (1, 3, 1), "colour": (1, 4, 1), "scale": (0.5, 4, 1.5)},
    "snowcat":   {"scale": (0.5, 3, 1)},
    "snowmobile": {"scale": (0.5, 3, 1)},
    "bus":       {"scale": (0.5, 3, 1)},
    "helicopter": {"scale": (0.5, 3, 1)},
    "cabin":     {"length": (4, 30, 10), "width": (3, 20, 7), "height": (2.2, 12, 2.6), "colour": (1, 4, 1)},
    "lamp":      {"height": (3, 20, 8), "reach": (5, 40, 18), "colour": (1, 4, 1)},
}
# Vehicles follow the slope. Where they touch it, in metres of the model: half
# the width, the rear and the front, seen from the model's own middle.
FOOT = {"snowcat": (2.6, -2.6, 3.2), "snowmobile": (1.6, -2.2, 5.4), "bus": (2, -12, 0.4), "helicopter": (1.6, -1.2, 3.4)}
LIFE_SIZE = {"snowmobile": 0.35}        # the game's is 9 m long
# What a rider runs into, as boxes in metres of the model: rear, front, half the
# width, bottom and top. The game has its own shapes for these, but they only
# fit a model in its own size.
OWN = 0                                 # in the place of a material: the game's own shape stops them
BODY = {"snowcat": ((-3.3, 1.2, 2.1, 0, 4.4), (1.2, 3.2, 2.1, 0, 2.6), (3.2, 5.6, 3.1, 0, 1.2)),
        "snowmobile": ((-2.8, 0.6, 1.0, 0, 2.4), (0.6, 5.6, 1.6, 0, 3.2)),
        "bus": ((-16.3, 3.9, 2.3, 0, 5.5),),
        "helicopter": ((-2.0, 3.6, 1.3, 0, 2.9), (-6.6, -2.0, 0.35, 1.5, 2.8))}
STEEPEST = 1.6                          # as a rise a metre; past that they stay as they are there
TILTED = ("jump", "tabletop", "roller", "quarter", "halfpipe", "box", "rail", *FOOT)     # can have a pitch
OWN_GROUND = ("lift", "lamp")           # need a mountain with its own ground
WHOLE = ("style", "colour")             # a choice, not a size
MAX_LIFTS = 6
MAX_BENDS, MAX_PIPE = 40, 600           # points of a half-pipe's line, and its metres
MAX_RAIL, SHARP = 150, 45               # metres of a bent rail, and the most it turns at a point, in degrees
# Things that are models of the game's, by name: the player's copy has them.
MODELS = {"snowcat": "Snow_Cat", "snowmobile": "Snowmobile", "bus": "Bus_Lower", "helicopter": "Helicopter"}
BANNERS = ((2.6, 5), (3.9, 7), (6.0, 11))       # how wide a banner is, and in how many bands


# ---- the file ----------------------------------------------------------------

def problems(m):
    """Everything wrong with a mountain, as sentences. Strict: a file somebody
    else wrote is only data that is known here, and nothing else."""
    out = []

    def bad(text):
        out.append(text)

    def number(v, lo, hi, what):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            bad("%s has to be a number" % what)
        elif not lo <= v <= hi:
            bad("%s is %g, outside %g to %g" % (what, v, lo, hi))

    def text(v, most, what):
        if not isinstance(v, str) or not v.strip():
            bad("%s is missing" % what)
        elif len(v) > most:
            bad("%s is longer than %d characters" % (what, most))
        elif not all(c.isprintable() for c in v) or any(c in '<>"\\`{}[]' for c in v):
            bad("%s has characters that aren't allowed" % what)

    def only(d, keys, what):
        for k in sorted(set(d) - set(keys)):
            bad("%s has an unknown field: %s" % (what, str(k)[:40]))

    if not isinstance(m, dict):
        return ["not a mountain file"]
    if m.get("format") != FORMAT:
        return ['not a mountain file ("format" is not "%s")' % FORMAT]
    if m.get("version") != VERSION:
        return ["made for version %s of the format; this tool reads version %d"
                % (str(m.get("version"))[:10], VERSION)]
    own = "ground" in m             # a blank mountain, with a ground of its own
    only(m, ("format", "version", "name", "creator", "credit", "type", "level", "proScores", "photoScores", "items")
         + (("ground", "trees", "starts", "finish", "runs", "photos") if own else ()), "the mountain")
    text(m.get("name"), 40, "the mountain name")
    text(m.get("creator"), 40, "the creator")
    if "credit" in m:               # of a real mountain, measured by others
        text(m["credit"], 80, "whose heights they are")
    if m.get("type") == "event":
        bad("events can't be built yet, only regular mountains")
    elif m.get("type") != "regular":
        bad('the type has to be "regular"')
    if m.get("level") in LATER:
        bad("%s is a slope for events or lessons, which mountains can't use yet" % m["level"])
    elif m.get("level") not in LEVELS:
        bad("the level has to be one of " + ", ".join(LEVELS))
    elif own and m["level"] not in blank.LEVELS:
        bad("a mountain with its own ground has to be on " + ", ".join(blank.LEVELS))
    if own:
        blank.problems(m, number, only, bad)
    for key, what in (("proScores", "pro score"), ("photoScores", "photo score")):
        s = m.get(key)
        if not isinstance(s, dict):
            bad("the %ss are missing" % what)
            continue
        only(s, RANKS, "the %ss" % what)
        n = len(out)
        for r in RANKS:
            number(s.get(r), 1, 10000000, "the %s %s" % (r, what))
            if isinstance(s.get(r), float) and s[r] % 1:
                bad("the %s %s has to be a whole number" % (r, what))
        if len(out) == n and not s["low"] < s["medium"] < s["high"]:
            bad("the %ss have to rise from low to high" % what)
    items = m.get("items")
    if not isinstance(items, list) or not (items or own):
        bad("nothing is placed on it")
        return out
    if len(items) > MAX_ITEMS:
        bad("%d things are placed; the most is %d" % (len(items), MAX_ITEMS))
        return out
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict) or it.get("kind") not in KINDS:
            bad("item %d is of an unknown kind" % i)
            continue
        what = "item %d (%s)" % (i, it["kind"])
        sizes = KINDS[it["kind"]]
        only(it, ["kind", "x", "z", "rotation", "lift"] + ["pitch"] * (it["kind"] in TILTED)
             + ["points"] * (it["kind"] in ("halfpipe", "rail")) + list(sizes), what)
        number(it.get("x"), -10000, 10000, what + ": x")
        number(it.get("z"), -10000, 10000, what + ": z")
        number(it.get("rotation", 0), -360, 360, what + ": rotation")
        number(it.get("lift", 0), -5, 10, what + ": lift")
        number(it.get("pitch", 0), -30, 30, what + ": pitch")
        for k, (lo, hi, _) in sizes.items():
            if k in it:
                number(it[k], lo, hi, what + ": " + k)
                if k in WHOLE and isinstance(it[k], float) and it[k] % 1:
                    bad("%s: %s has to be a whole number" % (what, k))
        if it["kind"] == "tabletop" and not out and size(it, "top") > size(it, "length") - 4:
            bad(what + ": the top has to leave 4 m for the way up and down")
        if it["kind"] == "halfpipe" and not out and size(it, "width") < 2 * size(it, "height") + 1:
            bad(what + ": too narrow for walls that high")
        if it["kind"] == "halfpipe" and "points" in it:
            p = it["points"]
            if not isinstance(p, list) or not 1 <= len(p) <= MAX_BENDS or not all(isinstance(q, list) and len(q) == 2 for q in p):
                bad(what + ": its line has to be 1 to %d points" % MAX_BENDS)
            else:
                for v in (v for q in p for v in q):
                    number(v, -1000, 1000, what + ": a point of its line")
                if "length" in it:
                    bad(what + ": it has a length and a line")
                if not out:
                    pipe_problems(it, what, bad)
        if it["kind"] == "rail" and "points" in it:
            p = it["points"]
            if not isinstance(p, list) or not 1 <= len(p) <= MAX_BENDS or not all(isinstance(q, list) and len(q) == 3 for q in p):
                bad(what + ": its line has to be 1 to %d points with a height" % MAX_BENDS)
            else:
                for q in p:
                    for v in q[:2]:
                        number(v, -1000, 1000, what + ": a point of its line")
                    number(q[2], *sizes["endHeight"][:2], what + ": the height at a point")
                if "length" in it or "endHeight" in it:
                    bad(what + ": it has a length or an end and a line")
                if not out:
                    bend_problems(it, what, bad)
    if sum(isinstance(it, dict) and it.get("kind") == "lift" for it in items) > MAX_LIFTS:
        bad("there are more than %d lifts" % MAX_LIFTS)
    for kind in OWN_GROUND:             # they take the place of the level's own lifts and lamps
        if not own and any(isinstance(it, dict) and it.get("kind") == kind for it in items):
            bad("a %s needs a mountain with its own ground" % kind)
    return out


def pipe_problems(it, what, bad):
    line, rights = pipe_line(it)
    steps = [math.dist(a, b) for a, b in zip([(0, 0)] + it["points"], it["points"])]
    total = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
    if min(steps) < 4:
        bad(what + ": points of its line are closer than 4 m")
    elif not KINDS["halfpipe"]["length"][0] <= total <= MAX_PIPE:
        bad(what + ": its line has to be %d to %d m long" % (KINDS["halfpipe"]["length"][0], MAX_PIPE))
    else:
        for k in range(len(line) - 1):
            (ax, _, az), (bx, _, bz) = rights[k], rights[k + 1]
            turn = math.atan2(abs(ax * bz - az * bx), ax * bx + az * bz)
            if turn * (size(it, "width") / 2 + 2) > math.dist(line[k], line[k + 1]) + 1e-6:
                bad(what + ": it turns too sharply for its width")
                break


def bend_problems(it, what, bad):
    p = [(0, 0, size(it, "height")), *it["points"]]
    steps = [[v - u for u, v in zip(a, b)] for a, b in zip(p, p[1:])]
    long = [math.sqrt(a * a + b * b + c * c) for a, b, c in steps]
    if min(math.hypot(a, b) for a, b, _ in steps) < 1:
        bad(what + ": points of its line are closer than 1 m")
    elif not KINDS["rail"]["length"][0] <= sum(long) <= MAX_RAIL:
        bad(what + ": its line has to be %d to %d m long" % (KINDS["rail"]["length"][0], MAX_RAIL))
    elif any(sum(u * v for u, v in zip(a, b)) < math.cos(math.radians(SHARP)) * m * n - 1e-6
             for a, b, m, n in zip(steps, steps[1:], long, long[1:])):
        bad(what + ": it turns more than %d degrees at a point" % SHARP)


def size(it, key):
    return float(it.get(key, KINDS[it["kind"]][key][2]))


def load(path):
    raw = Path(path).read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError("larger than %d KB" % (MAX_BYTES // 1024))
    try:
        m = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
        raise ValueError("not a JSON file (%s)" % e)
    wrong = problems(m)
    if wrong:
        raise ValueError("\n  ".join(wrong))
    return m


def mountain_id(m):
    return re.sub(r"[^a-z0-9]+", "-", m["name"].lower()).strip("-")[:40] or "unnamed"


# ---- the level's snow ----------------------------------------------------------

class Terrain:
    """The ground of a level, from its .pgf (docs/mountains.md)."""
    CELL = 8.0

    def __init__(self, data):
        mark = struct.pack("<I", 0x0FFF0001)
        _, m0, _, geom, tex, count, _, m1 = struct.unpack_from("<8I", data, 0)
        if m0 != 0x0FFF0001 or m1 != m0:
            raise ValueError("not a level model")
        g = data[32 + 20 * count + tex:]
        i = g.index(mark, 4)
        while i % 4:
            i = g.index(mark, i + 1)
        vb, ib = struct.unpack_from("<2I", g, i + 4)
        verts = g.index(mark, i + 4) + 4
        n, o = 0, verts + vb
        while struct.unpack_from("<I", g, o + 12 * n)[0] == 0x00800001:
            n += 1
        v_off = [struct.unpack_from("<I", g, o + 12 * k + 4)[0] for k in range(n)]
        idx = o + 12 * n
        o = idx + ib
        i_off = [struct.unpack_from("<I", g, o + 12 * k + 4)[0] for k in range(n)]
        block = g[o + 12 * n + 4:]
        first = self._cells(block)
        self.tris, self.grid = [], {}
        at, lo, hi = first, [1e9] * 3, [-1e9] * 3
        while at + 72 <= len(block):
            c = struct.unpack_from("<6f12I", block, at)
            at += 72
            if not (c[7] in (24, 28, 32, 36, 40) and c[6] < n and (c[10] >> 16) in (5, 6)):
                break
            if c[7] != 28 or not c[13] & 1 or c[10] >> 16 != 6:
                continue
            for k in range(3):
                lo[k], hi[k] = min(lo[k], c[k]), max(hi[k], c[k + 3])
            # The cell's count is of triangles, the ones that turn a strip's
            # corner without area left out; the indices are the whole buffer.
            end = i_off[c[11] + 1] if c[11] + 1 < n else ib
            ids = struct.unpack_from("<%dH" % ((end - i_off[c[11]]) // 2), g, idx + i_off[c[11]])
            base, left = verts + v_off[c[6]], c[10] & 0xFFFF
            for a, b, d in zip(ids, ids[1:], ids[2:]):
                if left and a != b and b != d and a != d:
                    self._add(*(struct.unpack_from("<3f", g, base + 28 * q) for q in (a, b, d)))
                    left -= 1
            if left:
                raise ValueError("a piece of the level's terrain is not as expected")
        # The box the game knows the level by is the first node of its tree:
        # the first box that holds every cell.
        self.box = self._root(block, lo, hi)

    @staticmethod
    def _cells(block):
        sig = struct.pack("<2I", 0, 28)
        i = block.find(sig)
        while i >= 0:
            if i >= 24 and i + 80 <= len(block) and struct.unpack_from("<2I", block, i + 72) == (1, 28):
                return i - 24
            i = block.find(sig, i + 1)
        raise ValueError("no terrain found in the level model")

    @staticmethod
    def _root(block, lo, hi):
        for i in range(0, len(block) - 40, 2):
            if block[i + 24:i + 28] not in (b"\0\0\0\0", b"\1\0\0\0", b"\2\0\0\0"):
                continue
            b = struct.unpack_from("<6f", block, i)
            if all(b[k] <= lo[k] + 0.01 and b[k + 3] >= hi[k] - 0.01 and abs(b[k]) < 1e5 and abs(b[k + 3]) < 1e5
                   for k in range(3)):
                return b
        raise ValueError("the level's collision tree was not found")

    def _add(self, a, b, c):
        t = len(self.tris)
        self.tris.append((a, b, c))
        C = self.CELL
        for x in range(int(min(a[0], b[0], c[0]) // C), int(max(a[0], b[0], c[0]) // C) + 1):
            for z in range(int(min(a[2], b[2], c[2]) // C), int(max(a[2], b[2], c[2]) // C) + 1):
                self.grid.setdefault((x, z), []).append(t)

    def height(self, x, z):
        best = None
        for t in self.grid.get((int(x // self.CELL), int(z // self.CELL)), ()):
            a, b, c = self.tris[t]
            ux, uz, vx, vz = b[0] - a[0], b[2] - a[2], c[0] - a[0], c[2] - a[2]
            d = ux * vz - uz * vx
            if abs(d) < 1e-9:
                continue
            px, pz = x - a[0], z - a[2]
            p, q = (px * vz - pz * vx) / d, (ux * pz - uz * px) / d
            if p < -1e-5 or q < -1e-5 or p + q > 1.00002:
                continue
            y = a[1] + p * (b[1] - a[1]) + q * (c[1] - a[1])
            if best is None or y > best:
                best = y
        return best


# ---- the shapes ------------------------------------------------------------------

SNOW, WOOD, METAL, MARK = "Snow", "Wood", "Metal", "Mark"
EDGE = 0.08             # metres of a box's steel edges
# What a rider hears when they run into it, by the numbers of the game's materials
SOUNDS = {SNOW: 403, WOOD: 200, METAL: 207, MARK: 403}
MESH = 206
STEP = 1.0              # metres above the snow: a rider gets on what is lower (MTN_STEP in src/mountain.c)
MAX_RIDE, MAX_SOLID = 20000, 60000      # as in src/mountain.c
DEEP = 0.08             # metres the foot of piled snow lies under the snow around
LINE = 0.3              # metres of a lip that are dyed
DECK = 1.5              # metres to stand on behind a quarter-pipe
# How hard a jump is, as on a trail sign: the steepest its lip may be, in
# degrees over the slope, and the highest it may stand, in metres.
GRADES = (("Green", 14, 1.2), ("Blue", 22, 2.2), ("Red", 30, 3.6), ("Black", 90, 99))
DYES = {"Green": (30, 140, 70), "Blue": (40, 95, 200), "Red": (205, 35, 40), "Black": (30, 30, 36)}
CLOTH = ("ClothRed", "ClothBlue", "ClothGreen", "ClothYellow")
WALLS = ("Timber", "Barn", "Tarred", "White")   # of a cabin, by its colour
PLAIN = {"ClothRed": (196, 30, 36), "ClothBlue": (30, 80, 180), "ClothGreen": (28, 130, 66), "ClothYellow": (240, 184, 30),
         "Timber": (134, 88, 52), "Barn": (142, 40, 32), "Tarred": (64, 52, 46), "White": (228, 230, 232),
         "Glass": (44, 60, 80), "Stone": (128, 126, 122), "Roof": None}     # the snow on a roof is the level's
NIGHT_ROOF = (190, 203, 238)            # but at night the light on things is brown, and only this looks like snow
EAVES, RISE, PORCH = 0.6, 0.5, 2.0      # a cabin's roof: how far out, how steep; the terrace before the door


def steepness(it):
    """The angle of a jump's lip over the slope, in degrees."""
    h = size(it, "height")
    if it["kind"] == "jump":
        rise = h / size(it, "length") * (1 + size(it, "curve"))
    else:
        rise = 1.6 * h / ((size(it, "length") - size(it, "top")) / 2)
    return math.degrees(math.atan(rise)) + it.get("pitch", 0)


def grade(it):
    """The colour of a jump or tabletop."""
    a, h = round(steepness(it), 6), size(it, "height")
    return next(name for name, steep, high in GRADES if a <= steep and h <= high)


def lip(points, colour):
    """The dyed end of an outline."""
    (s0, h0), (s1, h1) = points[-2:]
    s = max(s0, s1 - LINE)
    return s, h0 + (h1 - h0) * (s - s0) / (s1 - s0), s1, h1, colour


def eased(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def curve(points, every=4.0):
    """A smooth line through points, as in the editor's ground.js."""
    p, out = [points[0], *points, points[-1]], []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        n = max(1, math.floor(math.dist(b, c) / every + 0.5))
        for t in (k / n for k in range(n)):
            out.append(tuple(0.5 * (2 * b[i] + (c[i] - a[i]) * t + (2 * a[i] - 5 * b[i] + 4 * c[i] - d[i]) * t * t
                                    + (3 * b[i] - a[i] - 3 * c[i] + d[i]) * t * t * t) for i in (0, 1)))
    return out + [tuple(points[-1])]


def pipe_line(it):
    """A half-pipe's middle on the level, about every 4 m, and the way to the
    right of it at each."""
    r = math.radians(it.get("rotation", 0))
    fx, fz, rx, rz = math.sin(r), math.cos(r), math.cos(r), -math.sin(r)
    points = [(0.0, 0.0), *it.get("points", [(size(it, "length"), 0.0)])]
    line = [(it["x"] + s * fx + t * rx, it["z"] + s * fz + t * rz) for s, t in curve(points)]
    rights = []
    for k in range(len(line)):
        a, b = line[max(k - 1, 0)], line[min(k + 1, len(line) - 1)]
        d = math.dist(a, b) or 1.0
        rights.append(((b[1] - a[1]) / d, 0, -(b[0] - a[0]) / d))
    return line, rights


class Shapes:
    """What a mountain is made of: triangles to ride, to see and to run into, rails."""

    def __init__(self, snow):
        self.snow = snow
        self.ride, self.show, self.rails = [], [], []
        self.pipes = []         # (outline, a flag for each of its edges, one side only), see add_pipes
        self.solid = []         # (triangle, what it is made of), counter-clockwise from the outside
        # The game's models: (name, place, turn, scale, x and z of the way up); lines of lifts; lamps
        self.objects, self.lifts, self.lamps = [], [], []
        self.piled = []         # snow to ride: (triangle, its corners' normals and pulls), see ground.dress
        self.angle = 0.0        # of the element being made: its texture lies along it

    def quad(self, a, b, c, d, tile, ride=False, out=(0, 1, 0), solid=None):
        """Two triangles that face `out`: the game shows and lights one side,
        and a rider is stopped on that side. solid: what they are made of,
        if they stop anyone. tile None: not to be seen."""
        for t in ((a, b, c), (a, c, d)):
            n = cross(*t)
            if sum(p * q for p, q in zip(n, out)) < 0:
                t = (t[0], t[2], t[1])
            if tile:
                self.show.append((t, tile, self.angle))
            if ride:
                self.ride.append(t)
            if solid is not None:
                self.solid.append((t, solid))

    def wall(self, a, b, c, d, tile, out):
        """A side of something to ride: a and b half a metre under the snow, c
        above b, d above a. It stops a rider where it is higher than they step."""
        high = max(c[1] - b[1], d[1] - a[1]) - 0.5 > STEP
        self.quad(a, b, c, d, tile, False, out, SOUNDS[tile] if high else None)

    def block(self, at, box, made):
        """What stops a rider: a box, (s0, s1, t0, t1, h0, h1) in the frame of
        at(s, t, h)."""
        s0, s1, t0, t1, h0, h1 = box
        o = at(0, 0, 0)
        ahead, right, up = ([b - a for a, b in zip(o, at(*one))] for one in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
        less = lambda v: [-q for q in v]
        for (p, q), (u, v), out in (((s0, t0), (s1, t0), less(right)), ((s0, t1), (s1, t1), right),
                                    ((s0, t0), (s0, t1), less(ahead)), ((s1, t0), (s1, t1), ahead)):
            self.quad(at(p, q, h0), at(u, v, h0), at(u, v, h1), at(p, q, h1), None, False, out, made)
        self.quad(at(s0, t0, h1), at(s1, t0, h1), at(s1, t1, h1), at(s0, t1, h1), None, False, up, made)

    def post(self, foot, top, wide, made):
        """What stops a rider: an upright post, square, from foot to top."""
        (fx, _, fz), (rx, _, rz) = self.ahead, self.right
        at = lambda s, t, h: (foot[0] + s * fx + t * rx, foot[1] + h, foot[2] + s * fz + t * rz)
        self.block(at, (-wide, wide, -wide, wide, 0, top - foot[1]), made)

    def place(self, n, it):
        """The element's own frame on the snow: at(s, t, h) in level coordinates,
        s forward, t to the right, h above a plane laid on the slope."""
        x, z, r = it["x"], it["z"], math.radians(it.get("rotation", 0))
        fx, fz, rx, rz = math.sin(r), math.cos(r), math.cos(r), -math.sin(r)
        self.angle, self.ahead, self.right = r, (fx, 0, fz), (rx, 0, rz)
        kind = it["kind"]
        length = size(it, "length") if "length" in KINDS[kind] else size(it, "height") * 1.3 if kind == "quarter" else 0.5
        half = size(it, "width") / 2 if "width" in KINDS[kind] else 0.1
        pt = lambda s, t: (x + s * fx + t * rx, z + s * fz + t * rz)
        y = {}
        for s in (0, length / 2, length):
            for t in (-half, 0, half):
                h = self.snow.height(*pt(s, t))
                if h is None:
                    raise ValueError("item %d (%s) stands outside the slope" % (n, kind))
                y[s, t] = h
        along = (y[length, 0] - y[0, 0]) / length + math.tan(math.radians(it.get("pitch", 0)))
        across = (y[0, half] - y[0, -half] + y[length, half] - y[length, -half]) / (4 * half)
        base = y[0, 0] - SUNK + it.get("lift", 0)

        def at(s, t, h):
            px, pz = pt(s, t)
            return (px, base + along * s + across * t + h, pz)

        def ground(s, t):
            px, pz = pt(s, t)
            h = self.snow.height(px, pz)
            return (px, (h if h is not None else base) - 0.5, pz)
        return at, ground, length, half

    def slab(self, at, ground, length, half, h):
        """A box: planks between two steel edges."""
        ts = (-half, EDGE - half, half - EDGE, half)
        back, left = [-v for v in self.ahead], [-v for v in self.right]
        for s0, s1 in ((0, length / 2), (length / 2, length)):
            for k in range(3):
                self.quad(at(s0, ts[k], h), at(s1, ts[k], h), at(s1, ts[k + 1], h), at(s0, ts[k + 1], h),
                          WOOD if k == 1 else METAL, True)
            for t, out in ((-half, left), (half, self.right)):
                self.wall(ground(s0, t), ground(s1, t), at(s1, t, h), at(s0, t, h), WOOD, out)
        for s, out in ((0, back), (length, self.ahead)):
            self.wall(ground(s, -half), ground(s, half), at(s, half, h), at(s, -half, h), WOOD, out)

    # Snow that is piled up: it slopes down to the snow around on every side,
    # and is drawn as a part of the slope (ground.dress).
    def high(self, x, z, y):
        """The snow at x, z, or y beside the slope."""
        h = self.snow.height(x, z)
        return y if h is None else h

    def down(self, p, out, times, least=0.5):
        """How far from p the snow around is met, on a slope that falls a
        metre in `times` metres, in the direction `out`."""
        d = least
        for _ in range(8):
            d = min(40.0, max(least, times * (p[1] - self.high(p[0] + out[0] * d, p[2] + out[2] * d, p[1]))))
        return d

    def bank(self, p, out):
        """Points down the side of a pile from its edge p, rounded at the top
        and at the foot."""
        d = self.down(p, out, 1.4)
        x, z = p[0] + out[0] * d, p[2] + out[2] * d
        foot = self.high(x, z, p[1]) - DEEP
        return [(p[0] + out[0] * d * q, p[1] + (foot - p[1]) * q * q * (3 - 2 * q), p[2] + out[2] * d * q)
                for q in (0.3, 0.65, 1.0)]

    def foot(self, row, out, times=2.0):
        """The row where a pile that ends at `row` meets the snow, towards `out`."""
        d = max(self.down(p, out, times) for p in row)
        return [(p[0] + out[0] * d, self.high(p[0] + out[0] * d, p[2] + out[2] * d, p[1]) - DEEP, p[2] + out[2] * d) for p in row]

    def pile(self, rows, rights):
        """Rows of points from left to right, each with the way to its right:
        with banks on both sides."""
        grid = []
        for row, (rx, _, rz) in zip(rows, rights):
            left, right = self.bank(row[0], (-rx, 0, -rz)), self.bank(row[-1], (rx, 0, rz))
            grid.append(left[::-1] + list(row) + right)
        self.sheet(grid)

    def sheet(self, grid, pull=None):
        """A smooth surface through rows of points, to ride and to see. What
        lies in the snow is lit as the snow there is. pull: how far each
        point's texture is moved along x and z, so that walls don't stretch it."""
        wide = len(grid[0])
        sums, tris = [[0.0, 0.0, 0.0] for _ in range(len(grid) * wide)], []
        for i in range(len(grid) - 1):
            for k in range(wide - 1):
                a, b, c, d = i * wide + k, (i + 1) * wide + k, (i + 1) * wide + k + 1, i * wide + k + 1
                for t in ((a, b, c), (a, c, d)):
                    p = [grid[q // wide][q % wide] for q in t]
                    n = cross(*p)
                    if sum(v * v for v in n) < 1e-10:
                        continue
                    if n[1] < 0:
                        t, n = (t[0], t[2], t[1]), [-v for v in n]
                    for q in t:
                        for j in range(3):
                            sums[q][j] += n[j]
                    tris.append(t)
        normals = []
        for q, n in enumerate(sums):
            x, y, z = grid[q // wide][q % wide]
            h = self.snow.height(x, z)
            if h is not None and y < h - DEEP / 2:
                n = [self.high(x - 1, z, y) - self.high(x + 1, z, y), 2.0, self.high(x, z - 1, y) - self.high(x, z + 1, y)]
            size = math.sqrt(sum(v * v for v in n)) or 1.0
            normals.append([v / size for v in n])
        for t in tris:
            tri = tuple(grid[q // wide][q % wide] for q in t)
            self.piled.append((tri, tuple(normals[q] for q in t),
                               tuple(pull[q // wide][q % wide] if pull else (0.0, 0.0) for q in t)))
            self.ride.append(tri)

    def dye(self, a, b, c, d, colour):
        """A line sprayed on the snow, as parks do on a lip."""
        self.quad(*((x, y + 0.03, z) for x, y, z in (a, b, c, d)), colour)

    def heap(self, at, half, parts, dyed=(), ends=(True, True)):
        """A pile with one outline, `parts` of (s, h) that meet in an edge.
        dyed: (s0, h0, s1, h1, colour); ends: where it runs out into the snow."""
        cols = max(2, math.ceil(half / 3))
        ts = [-half + 2 * half * k / cols for k in range(cols + 1)]
        back = [-v for v in self.ahead]
        for n, part in enumerate(parts):
            rows = [[at(s, t, h) for t in ts] for s, h in part]
            if n == 0 and ends[0]:
                rows.insert(0, self.foot(rows[0], back))
            if n == len(parts) - 1 and ends[1]:
                rows.append(self.foot(rows[-1], self.ahead))
            self.pile(rows, [self.right] * len(rows))
        for s0, h0, s1, h1, colour in dyed:
            for t0, t1 in zip(ts, ts[1:]):
                self.dye(at(s0, t0, h0), at(s1, t0, h1), at(s1, t1, h1), at(s0, t1, h0), colour)

    def behind(self, at, half, s, h):
        """The steep back of a jump, from its lip at s, h: down to the snow."""
        cols = max(2, math.ceil(half / 3))
        lip = [at(s, -half + 2 * half * k / cols, h) for k in range(cols + 1)]
        end = self.foot(lip, self.ahead, 1.0)
        rows = [[tuple(a + (b - a) * (q if j != 1 else 1 - (1 - q) ** 2) for j, (a, b) in enumerate(zip(p, e)))
                 for p, e in zip(lip, end)] for q in (0, 0.3, 0.65, 1)]
        self.pile(rows, [self.right] * len(rows))

    def pipe(self, n, it):
        """A half-pipe along a line. Its walls rise out of the snow at the
        start and go down in it at the end."""
        h, half = size(it, "height"), size(it, "width") / 2
        line, rights = pipe_line(it)
        count, total = len(line), sum(math.dist(a, b) for a, b in zip(line, line[1:]))
        for x, z in line:
            if self.snow.height(x, z) is None:
                raise ValueError("item %d (halfpipe) stands outside the slope" % n)
        smooth = lambda v: [(v[max(k - 1, 0)] + 2 * v[k] + v[min(k + 1, len(v) - 1)]) / 4 for k in range(len(v))]
        base, tilt, far = [], [], 0.0
        rise = math.tan(math.radians(it.get("pitch", 0)))
        for k, ((x, z), (rx, _, rz)) in enumerate(zip(line, rights)):
            y = self.snow.height(x, z)
            far += math.dist(line[k - 1], line[k]) if k else 0
            base.append(y - SUNK + it.get("lift", 0) + rise * far)
            tilt.append((self.high(x + rx * half, z + rz * half, y) - self.high(x - rx * half, z - rz * half, y)) / (2 * half))
        for _ in range(3):
            base, tilt = smooth(base), smooth(tilt)
        wall, ramp = min(h * 1.2, half - 0.5), min(2.5 * h + 2, total * 0.4)
        bowl = [(-half + wall * (1 - math.sin(a) / math.sin(1.3)), (1 - math.cos(a)) / (1 - math.cos(1.3)))
                for a in (1.3 * k / 6 for k in range(6, -1, -1))]
        bowl += [(-t, y) for t, y in reversed(bowl)]
        rows, high, far = [], [], 0.0
        for k, ((x, z), (rx, _, rz)) in enumerate(zip(line, rights)):
            far += math.dist(line[k - 1], line[k]) if k else 0
            tall = h * min(eased(far / ramp), eased((total - far) / ramp))
            high.append(tall >= 0.5 * h)
            rows.append([(x + rx * t, base[k] + tilt[k] * t + tall * u, z + rz * t) for t, u in bowl])
        lift = [max(0.0, *(self.high(*p[::2], -1e9) - SUNK - p[1] for p in row)) for row in rows]
        for _ in range(4):                  # no steps in it, and never under the snow
            lift = [max(v, (lift[max(k - 1, 0)] + lift[min(k + 1, count - 1)]) / 2) for k, v in enumerate(lift)]
        rows = [[(x, y + up, z) for x, y, z in row] for row, up in zip(rows, lift)]
        edge = [row for row, ok in zip(rows, high) if ok]
        if len(edge) > 1:                   # the game keeps a rider in it between these lips
            sides = [1] * (len(edge) - 1) + [0]
            self.pipes.append(([row[0] for row in edge] + [row[-1] for row in reversed(edge)], sides * 2, False))
        first, last = ((rights[k][2], 0, -rights[k][0]) for k in (0, -1))       # against the ride
        rows = [self.foot(rows[0], first)] + rows + [self.foot(rows[-1], [-v for v in last])]
        rights = [rights[0]] + rights + [rights[-1]]
        pull, mid = [], len(bowl) // 2
        for row, (rx, _, rz) in zip(rows, rights):
            more = [0.0] * len(row)
            for step in (1, -1):
                k = mid
                while 0 <= k + step < len(row):
                    p, q = row[k], row[k + step]
                    more[k + step] = more[k] + step * (math.dist(p, q) - math.dist(p[::2], q[::2]))
                    k += step
            pull.append([(rx * v, rz * v) for v in more])
        self.sheet(rows, pull)
        for side in (0, -1):
            banks = []
            for row, (rx, _, rz) in zip(rows, rights):
                out = (rx, 0, rz) if side else (-rx, 0, -rz)
                banks.append([row[side]] + self.bank(row[side], out))
            self.sheet(banks)
            for a, b, (ax, _, az), (bx, _, bz) in list(zip(rows, rows[1:], rights, rights[1:]))[1:-1]:
                k = 0.25 if side else -0.25
                p, q = a[side], b[side]
                self.dye(p, q, (q[0] + bx * k, q[1], q[2] + bz * k), (p[0] + ax * k, p[1], p[2] + az * k), "Blue")

    def bent(self, n, it):
        """A rail through points, straight between them, at a height over the
        snow at each, on a post where the last is 4 m behind."""
        r, lift = math.radians(it.get("rotation", 0)), it.get("lift", 0)
        fx, fz, rx, rz = math.sin(r), math.cos(r), math.cos(r), -math.sin(r)
        self.angle, rise = r, math.tan(math.radians(it.get("pitch", 0)))
        top, foot = [], []
        for s, t, h in [(0, 0, size(it, "height")), *it["points"]]:
            x, z = it["x"] + s * fx + t * rx, it["z"] + s * fz + t * rz
            y = self.snow.height(x, z)
            if y is None:
                raise ValueError("item %d (rail) stands outside the slope" % n)
            top.append((x, y - SUNK + lift + h + rise * s, z))
            foot.append((x, y - 0.5, z))
        self.rail(top)
        rights = []
        for k in range(len(top)):
            a, b = top[max(k - 1, 0)], top[min(k + 1, len(top) - 1)]
            d = math.hypot(b[0] - a[0], b[2] - a[2]) or 1.0
            rights.append(((b[2] - a[2]) / d, 0, -(b[0] - a[0]) / d))
        off = lambda k, p, q: (top[k][0] + p * 0.06 * rights[k][0], top[k][1] + q, top[k][2] + p * 0.06 * rights[k][2])
        for k in range(len(top) - 1):
            side = rights[k]
            for (p, q), (u, v), out in (((-1, 0), (1, 0), (0, 1, 0)), ((1, 0), (1, -0.12), side),
                                        ((1, -0.12), (-1, -0.12), (0, -1, 0)), ((-1, -0.12), (-1, 0), [-w for w in side])):
                self.quad(off(k, p, q), off(k + 1, p, q), off(k + 1, u, v), off(k, u, v), METAL, False, out)
        since = 1e9
        for k, (a, g) in enumerate(zip(top, foot)):
            since += math.hypot(a[0] - top[k - 1][0], a[2] - top[k - 1][2]) if k else 0
            if since < 4 and k < len(top) - 1:
                continue
            since = 0.0
            wx, wz = 0.06 * rights[k][0], 0.06 * rights[k][2]
            for nx, nz in ((wx, wz), (wz, -wx), (-wx, -wz), (-wz, wx)):
                x0, x1, z0, z1 = nx - nz, nx + nz, nz + nx, nz - nx
                self.wall((g[0] + x0, g[1], g[2] + z0), (g[0] + x1, g[1], g[2] + z1),
                          (a[0] + x1, a[1] - 0.1, a[2] + z1), (a[0] + x0, a[1] - 0.1, a[2] + z0), METAL, (nx, 0, nz))

    def add(self, n, it):
        kind = it["kind"]
        if kind == "halfpipe":
            return self.pipe(n, it)
        if kind == "rail" and "points" in it:
            return self.bent(n, it)
        at, ground, length, half = self.place(n, it)
        h = size(it, "height") if "height" in KINDS[kind] else 0
        if kind == "jump":
            c = size(it, "curve")
            pts = [(length * u, h * ((1 - c) * u + c * u * u)) for u in (k / 6 for k in range(7))]
            self.heap(at, half, [pts], [lip(pts, grade(it))], (True, False))
            self.behind(at, half, length, h)
        elif kind == "tabletop":
            up = (length - size(it, "top")) / 2
            pts = [(up * u, h * (0.4 * u + 0.6 * u * u)) for u in (k / 5 for k in range(6))]
            deck = [(length - up * u, h * v) for u, v in ((1, 1), (0.85, 0.9), (0.5, 0.5), (0.15, 0.1), (0, 0))]
            self.heap(at, half, [pts, [(up, h)] + deck], [lip(pts, grade(it)), (length - up - LINE, h, length - up, h, "Blue")])
        elif kind == "roller":
            pts = [(length * u, h * math.sin(math.pi * u) ** 2) for u in (k / 10 for k in range(11))]
            self.heap(at, half, [pts])
        elif kind == "quarter":
            pts = [(h * 1.3 * math.sin(a) / math.sin(1.3), h * (1 - math.cos(a)) / (1 - math.cos(1.3)))
                   for a in (1.3 * k / 8 for k in range(9))]
            self.heap(at, half, [pts, [(length, h), (length + DECK, h)]], [(length, h, length + LINE, h, "Blue")], (True, False))
            self.behind(at, half, length + DECK, h)
            self.pipes.append(([at(length, -half, h), at(length, half, h), at(-h, half, 0), at(-h, -half, 0)], [1, 0, 0, 0], True))
        elif kind == "box":
            self.slab(at, ground, length, half, h)
            for t in (-half, half):         # both edges can be ground
                self.rail([at(0, t, h), at(length, t, h)])
        elif kind == "rail":
            e = size(it, "endHeight") if "endHeight" in it else h
            steps = max(1, math.ceil(length / 6))
            top = [at(length * k / steps, 0, h + (e - h) * k / steps) for k in range(steps + 1)]
            self.rail(top)
            r = math.radians(it.get("rotation", 0))
            wx, wz = 0.06 * math.cos(r), -0.06 * math.sin(r)
            side = lambda k: [k * v for v in self.right]
            faces = (((-1, 0), (1, 0), (0, 1, 0)), ((1, 0), (1, -0.12), side(1)),
                     ((1, -0.12), (-1, -0.12), (0, -1, 0)), ((-1, -0.12), (-1, 0), side(-1)))
            for a, b in zip(top, top[1:]):
                for (p, q), (u, v), out in faces:
                    self.quad((a[0] + p * wx, a[1] + q, a[2] + p * wz), (b[0] + p * wx, b[1] + q, b[2] + p * wz),
                              (b[0] + u * wx, b[1] + v, b[2] + u * wz), (a[0] + u * wx, a[1] + v, a[2] + u * wz),
                              METAL, False, out)
            for k in range(steps + 1):          # posts, four sides
                a, g = top[k], ground(length * k / steps, 0)
                for nx, nz in ((wx, wz), (wz, -wx), (-wx, -wz), (-wz, wx)):
                    x0, x1, z0, z1 = nx - nz, nx + nz, nz + nx, nz - nx
                    self.wall((g[0] + x0, g[1], g[2] + z0), (g[0] + x1, g[1], g[2] + z1),
                              (a[0] + x1, a[1] - 0.1, a[2] + z1), (a[0] + x0, a[1] - 0.1, a[2] + z0),
                              METAL, (nx, 0, nz))
        elif kind == "gate":
            tops = []
            for t in (-half, half):
                g = ground(0, t)
                tops.append(g[1])
                self.bar(g, (g[0], g[1] + 0.5 + h, g[2]), 0.2, 0.2, METAL)
                self.post(g, g[1] + 0.5 + h, 0.2, SOUNDS[METAL])
            y = max(tops) + 0.5 + h
            a, b = ground(0, -half), ground(0, half)
            self.bar((a[0], y, a[2]), (b[0], y, b[2]), 0.12, 0.5, MARK)
            over = lambda s, t, v: (it["x"] + s * self.ahead[0] + t * self.right[0], y + v, it["z"] + s * self.ahead[2] + t * self.right[2])
            self.block(over, (-0.12, 0.12, -half, half, -0.5, 0.5), SOUNDS[METAL])
        elif kind == "fence":
            steps = max(1, math.ceil(length / 4))
            last = None
            for k in range(steps + 1):
                g = ground(length * k / steps, 0)
                self.bar(g, (g[0], g[1] + 0.5 + h, g[2]), 0.04, 0.04, METAL)
                mid = (g[0], g[1] + 0.5 + h * 0.6, g[2])
                if last:
                    self.bar(last, mid, 0.01, h * 0.35, MARK)
                    foot, high = ground(length * (k - 1) / steps, 0), 0.5 + h
                    for side in (-1, 1):
                        out = [side * v for v in self.right]
                        self.quad(foot, g, (g[0], g[1] + high, g[2]), (foot[0], foot[1] + high, foot[2]), None, False, out, MESH)
                last = mid
        elif kind == "lift":
            self.lift(it, ground, length, h)
        elif kind == "banner":
            (wide, bands), k = BANNERS[int(size(it, "style")) - 1], size(it, "scale")
            feet = [ground(0, t * (wide / 2 + 0.06) * k) for t in (-1, 1)]
            for g in feet:
                self.bar(g, (g[0], g[1] + 0.5 + 2.4 * k, g[2]), 0.05 * k, 0.05 * k, METAL)
                self.post(g, g[1] + 0.5 + 2.4 * k, 0.05 * k, SOUNDS[METAL])

            def cloth(t, h):                    # it hangs from post to post, however they stand
                q = t / (wide + 0.12) + 0.5
                x, y, z = (a + (b - a) * q for a, b in zip(*feet))
                return x, y + 0.5 + h * k + it.get("lift", 0), z
            edge = lambda n, h: cloth(-wide / 2 + wide * n / bands + (0.3 if h == 1.6 and 0 < n < bands else 0), h)
            for out in (self.ahead, [-v for v in self.ahead]):
                for n in range(bands):          # arrows, one in the colour, one white
                    for low, high in ((0.8, 1.6), (1.6, 2.4)):
                        self.quad(edge(n, low), edge(n + 1, low), edge(n + 1, high), edge(n, high),
                                  "White" if n % 2 else CLOTH[int(size(it, "colour")) - 1], False, out)
                self.quad(cloth(-wide / 2, 0.8), cloth(wide / 2, 0.8), cloth(wide / 2, 2.4), cloth(-wide / 2, 2.4), None, False, out, MESH)
        elif kind == "cabin":
            self.cabin(it, ground, length, half, h)
        elif kind == "lamp":                    # a post, and an arm forward with the light at its end
            g = ground(0, 0)
            y, out = g[1] + 0.5 + h + it.get("lift", 0), 0.15 * h
            end = (g[0] + self.ahead[0] * out, y, g[2] + self.ahead[2] * out)
            self.bar(g, (g[0], y, g[2]), 0.09, 0.09, METAL)
            self.post(g, y, 0.09, SOUNDS[METAL])
            self.bar((g[0], y, g[2]), end, 0.06, 0.06, METAL)
            self.bar((end[0], y - 0.2, end[2]), (end[0], y + 0.1, end[2]), 0.3, 0.3, METAL)
            self.lamps.append(((end[0], y - 0.25, end[2]), size(it, "reach"), h, int(size(it, "colour"))))
        else:
            g = ground(0, 0)
            k = size(it, "scale") * LIFE_SIZE.get(kind, 1)
            y, nx, nz = self.stand(it, g[1] + 0.5, k) if kind in FOOT else (g[1] + 0.5, 0, 0)
            y += it.get("lift", 0)
            self.objects.append((MODELS[kind], (g[0], y, g[2]), it.get("rotation", 0), k, nx, nz))
            if kind not in BODY:
                self.post((g[0], y - 0.5, g[2]), y + 1.8 * k, 0.5 * k, SOUNDS[SNOW])
            up = (nx, math.sqrt(1 - nx * nx - nz * nz), nz)
            ahead, right = (self.lean(v, up) for v in (self.ahead, self.right))
            at = lambda s, t, h: tuple(o + k * (s * a + t * b + h * c) for o, a, b, c in zip((g[0], y, g[2]), ahead, right, up))
            for rear, front, half, low, high in BODY.get(kind, ()):
                self.block(at, (rear, front, -half, half, low or -0.5 / k, high), OWN if k == 1 else SOUNDS[METAL])

    @staticmethod
    def lean(v, up):
        """A level direction, turned as the game's side turns a vehicle for the
        way up to be `up` (amped2_mountain_tilt)."""
        d = v[0] * up[0] + v[2] * up[2]
        return v[0] - up[0] * d / (1 + up[1]), -d, v[2] - up[2] * d / (1 + up[1])

    def stand(self, it, below, k):
        """A vehicle on its four wheels: how high its place is, and x and z of
        the way up for it. below: the snow there; k: its scale."""
        (fx, _, fz), (rx, _, rz) = self.ahead, self.right
        w, rear, front = (v * k for v in FOOT[it["kind"]])
        mid, l = (rear + front) / 2, (front - rear) / 2

        def snow(s, t):
            h = self.snow.height(it["x"] + s * fx + t * rx, it["z"] + s * fz + t * rz)
            return below if h is None else h
        a, b, c, d = snow(front, w), snow(front, -w), snow(rear, w), snow(rear, -w)
        rise = (a + b - c - d) / (4 * l) + math.tan(math.radians(it.get("pitch", 0)))
        side = (a + c - b - d) / (4 * w)
        less = min(1, STEEPEST / max(1e-9, math.hypot(rise, side)))
        rise, side = rise * less, side * less
        n = math.sqrt(1 + rise * rise + side * side)
        y = max(snow(mid, 0), (a + b + c + d) / 4) - rise * mid
        return y, -(rise * fx + side * rx) / n, -(rise * fz + side * rz) / n

    def bar(self, a, b, wide, high, tile):
        """A straight bar from a to b, with a rectangle for its section."""
        n = math.dist(a, b)
        d = [(q - p) / n for p, q in zip(a, b)]
        flat = math.hypot(d[0], d[2])
        side = (d[2] / flat, 0, -d[0] / flat) if flat > 1e-6 else self.right
        up = (-d[1] * d[0] / flat, flat, -d[1] * d[2] / flat) if flat > 1e-6 else self.ahead
        at = lambda p, u, v: tuple(p[k] + side[k] * u * wide + up[k] * v * high for k in range(3))
        less = lambda v: [-q for q in v]
        for (u0, v0), (u1, v1), out in (((-1, 1), (1, 1), up), ((1, 1), (1, -1), side),
                                        ((1, -1), (-1, -1), less(up)), ((-1, -1), (-1, 1), less(side))):
            self.quad(at(a, u0, v0), at(b, u0, v0), at(b, u1, v1), at(a, u1, v1), tile, False, out)
        for p, out in ((a, less(d)), (b, d)):
            self.quad(at(p, -1, -1), at(p, 1, -1), at(p, 1, 1), at(p, -1, 1), tile, False, out)

    def crate(self, at, box, tile):
        """A closed box, as `block`, to be seen."""
        s0, s1, t0, t1, h0, h1 = box
        less = lambda v: [-q for q in v]
        p = lambda s, t, h: at((s0, s1)[s], (t0, t1)[t], (h0, h1)[h])
        for a, b, c, d, out in ((p(0, 0, 0), p(1, 0, 0), p(1, 0, 1), p(0, 0, 1), less(self.right)), (p(0, 1, 0), p(1, 1, 0), p(1, 1, 1), p(0, 1, 1), self.right),
                                (p(0, 0, 0), p(0, 1, 0), p(0, 1, 1), p(0, 0, 1), less(self.ahead)), (p(1, 0, 0), p(1, 1, 0), p(1, 1, 1), p(1, 0, 1), self.ahead),
                                (p(0, 0, 1), p(1, 0, 1), p(1, 1, 1), p(0, 1, 1), (0, 1, 0)), (p(0, 0, 0), p(1, 0, 0), p(1, 1, 0), p(0, 1, 0), (0, -1, 0))):
            self.quad(a, b, c, d, tile, False, out)

    def roof(self, at, length, half, h, over, low, high, tile, solid=None):
        """A layer of a roof from low to high over its slopes, `over` past the walls."""
        w, up, down = half + over, (0, 1, 0), (0, -1, 0)
        p = lambda s, t, y: at((-over, length + over)[s], t * w, h + RISE * (half - abs(t) * w) + y)
        for t in (-1, 1):
            out = [t * v for v in self.right]
            self.quad(p(0, t, high), p(1, t, high), p(1, 0, high), p(0, 0, high), tile, False, up, solid)
            self.quad(p(0, t, low), p(1, t, low), p(1, 0, low), p(0, 0, low), tile, False, down, solid)
            self.quad(p(0, t, low), p(1, t, low), p(1, t, high), p(0, t, high), tile, False, out, solid)
            for s in (0, 1):
                self.quad(p(s, t, low), p(s, 0, low), p(s, 0, high), p(s, t, high), tile, False, self.ahead if s else [-v for v in self.ahead], solid)

    def cabin(self, it, ground, length, half, h):
        """A house: stone down into the slope, walls, windows on every floor, a
        door and a terrace at the end it looks to, snow on its roof."""
        snow = [ground(length * s / 2, half * t)[1] + 0.5 for s in range(3) for t in (-1, 0, 1)]
        floor = max(snow) + 0.15 + it.get("lift", 0)
        low = min(snow + [ground(length + PORCH, half * t)[1] + 0.5 for t in (-1, 0, 1)]) - 0.6 - floor
        (fx, _, fz), (rx, _, rz) = self.ahead, self.right
        at = lambda s, t, y: (it["x"] + s * fx + t * rx, floor + y, it["z"] + s * fz + t * rz)
        back, left, walls, top = [-v for v in self.ahead], [-v for v in self.right], WALLS[int(size(it, "colour")) - 1], h + RISE * half
        for (s0, t0), (s1, t1), out in (((0, -half), (length, -half), left), ((0, half), (length, half), self.right),
                                        ((0, -half), (0, half), back), ((length, -half), (length, half), self.ahead)):
            self.quad(at(s0, t0, low), at(s1, t1, low), at(s1, t1, 0), at(s0, t0, 0), "Stone", False, out)
            self.quad(at(s0, t0, 0), at(s1, t1, 0), at(s1, t1, h), at(s0, t0, h), walls, False, out)
        for s, out in ((0, back), (length, self.ahead)):        # the gables, in halves
            for t in (-half, half):
                self.quad(at(s, t, h), at(s, 0, h), at(s, 0, top), at(s, t, h), walls, False, out)
        for t in (-half, half):                 # under the roof
            self.quad(at(0, t, h), at(length, t, h), at(length, 0, top), at(0, 0, top), walls, False, (0, 1, 0))
        self.roof(at, length, half, h, EAVES, 0, 0.18, "Tarred")
        self.roof(at, length, half, h, EAVES - 0.06, 0.18, 0.5, "Roof")
        self.roof(at, length, half, h, EAVES, 0, 0.5, None, SOUNDS[SNOW])
        self.crate(at, (length * 0.3 - 0.4, length * 0.3 + 0.4, half * 0.4 - 0.4, half * 0.4 + 0.4, h, top + 0.9), "Stone")
        self.crate(at, (length + 0.01, length + PORCH, -half, half, low, -0.06), WOOD)
        self.block(at, (0, length, -half, half, low, h), SOUNDS[WOOD])
        self.block(at, (length, length + PORCH, -half, half, low, -0.06), SOUNDS[WOOD])
        floors = max(1, math.floor(h / 2.5))
        each = h / floors
        tall, wide = min(1.3, each - 1.2), 0.55

        def pane(s, t, y, side):                # side: across the end walls, or along the others
            for more, out, tile in ((0.12, 0.05, "White"), (0, 0.09, "Glass")):
                a, b = wide + more, (y - more, y + tall + more)
                self.crate(at, (s - out, s + out, t - a, t + a, *b) if side else (s - a, s + a, t - out, t + out, *b), tile)
        for f in range(floors):
            y = f * each + 0.9
            n = max(1, math.floor(length / 2.6))
            for j in range(n):
                for t in (-half, half):
                    pane(length * (j + 0.5) / n, t, y, False)
            n = max(1, math.floor(half / 1.3))
            for j in range(n):
                t = half * (2 * (j + 0.5) / n - 1)
                pane(0, t, y, True)
                if f or abs(t) > 1.25:
                    pane(length, t, y, True)
        self.crate(at, (length - 0.05, length + 0.06, -0.55, 0.55, 0, 2.05), WOOD)

    def lift(self, it, ground, length, h):
        """A lift: masts, a cable each way 3 m to the side, a station at both
        ends. Its chairs follow the line, once round."""
        n, side = max(1, math.ceil(length / 60)), 3.0
        snow = lambda s: ground(s, 0)[1] + 0.5
        tops = [snow(length * k / n) + (h if 0 < k < n else 5.5) for k in range(n + 1)]
        for _ in range(12):                     # nowhere closer to the snow than this
            for k in range(n):
                for q in range(1, 10):
                    need = snow(length * (k + q / 10) / n) + 5.5 - (tops[k] + (tops[k + 1] - tops[k]) * q / 10)
                    if need > 0:
                        if k or n == 1:
                            tops[k] += need
                        if k + 1 < n or n == 1:
                            tops[k + 1] += need
        at = lambda s, t, y: (*(p := ground(s, t))[:1], y, p[2])
        for k, y in enumerate(tops):
            s = length * k / n
            low = ground(s, 0)
            self.bar(low, (low[0], y + 0.4, low[2]), 0.3, 0.3, METAL)
            self.post(low, y + 0.4, 0.3, SOUNDS[METAL])
            if 0 < k < n:
                self.bar(at(s, -side - 0.4, y + 0.3), at(s, side + 0.4, y + 0.3), 0.15, 0.15, METAL)
            else:                               # the station: a roof over the wheel
                self.bar(at(s, -side - 1, y + 1.2), at(s, side + 1, y + 1.2), side + 1, 0.5, MARK)
        for t in (-side, side):
            for k in range(n):
                self.bar(at(length * k / n, t, tops[k]), at(length * (k + 1) / n, t, tops[k + 1]), 0.03, 0.03, METAL)
        line = [at(length * k / n, side, y) for k, y in enumerate(tops)]
        turn = lambda s, y, way: [at(s + way * side * math.sin(a), way * side * math.cos(a), y)
                                  for a in (math.pi * k / 8 for k in range(1, 8))]
        line += turn(length, tops[n], 1)
        line += [at(length * k / n, -side, tops[k]) for k in range(n, -1, -1)]
        line += turn(0, tops[0], -1)
        self.lifts.append((line, int(size(it, "style"))))

    def rail(self, points):
        self.rails.append(points)


# ---- the game's formats ------------------------------------------------------------

def add_rails(data, rails, material=300):
    """A level's .rl with more rails at its end."""
    ver, count, total = struct.unpack_from("<3I", data, 0)
    if ver != 1 or total != len(data):
        raise ValueError("not a rail file this tool knows")
    head = [list(struct.unpack_from("<I4f4I", data, 12 + 36 * i)) for i in range(count)]
    body = data[12 + 36 * count:]
    grown = 36 * len(rails)
    for h in head:
        h[6], h[7], h[8] = h[6] + grown, h[7] + grown, h[8] + grown
    at = 36 * (count + len(rails)) + len(body)
    tail = b""
    for p in rails:
        lo, hi = [min(q[k] for q in p) for k in range(3)], [max(q[k] for q in p) for k in range(3)]
        mid = [(a + b) / 2 for a, b in zip(lo, hi)]
        dirs, ups = [], []
        for a, b in zip(p, p[1:]):
            n = math.dist(a, b)
            f = [(v - u) / n for u, v in zip(a, b)]
            flat = math.hypot(f[0], f[2]) or 1.0
            dirs.append(f)
            ups.append([-f[1] * f[0] / flat, flat, -f[1] * f[2] / flat])
        a = at + len(tail)
        b = a + 12 * len(p)
        head.append([material, *mid, max(math.dist(mid, q) for q in p), len(p), a, b, b + 12 * len(dirs)])
        tail += b"".join(struct.pack("<3f", *q) for q in list(p) + dirs + ups)
    out = b"".join(struct.pack("<I4f4I", *h) for h in head) + body + tail
    return struct.pack("<3I", 1, len(head), 12 + len(out)) + out


def add_pipes(data, pipes):
    """A level's .hp (docs/mountains.md) with more half- and quarter-pipes at
    its end. Without them a rider who goes up a wall flies out over it: the
    game brings one back over the snow between the lips only where it knows
    of a pipe."""
    ver, count, total = struct.unpack_from("<3I", data, 0)
    if ver != 1 or total != len(data):
        raise ValueError("not a half-pipe file this tool knows")
    size_of = 41
    head = [list(struct.unpack_from("<4f3I3fB", data, 12 + size_of * i)) for i in range(count)]
    body = data[12 + size_of * count:]
    for h in head:
        h[5], h[6] = h[5] + size_of * len(pipes), h[6] + size_of * len(pipes)
    at, tail = size_of * (count + len(pipes)) + len(body), b""
    for points, lips, one_side in pipes:
        turn = sum(a[0] * b[2] - b[0] * a[2] for a, b in zip(points, points[1:] + points[:1]))
        if turn > 0:                        # the game's all go round the same way
            points, lips = points[::-1], lips[-2::-1] + lips[-1:]
        lo, hi = [min(q[k] for q in points) for k in range(3)], [max(q[k] for q in points) for k in range(3)]
        mid = [(a + b) / 2 for a, b in zip(lo, hi)]
        first = lips.index(1)               # along that lip, uphill; the game's files have x the other way
        last = first
        while last + 1 < len(lips) and lips[last + 1]:
            last += 1
        a, b = points[first], points[(last + 1) % len(points)]
        way = [q - p for p, q in zip(a, b)] if b[1] >= a[1] else [p - q for p, q in zip(a, b)]
        n = at + len(tail)
        head.append([*mid, max(math.dist(mid, q) for q in points) + 8, len(points), n, n + 12 * len(points),
                     -way[0], way[1], way[2], int(one_side)])
        tail += b"".join(struct.pack("<3f", *q) for q in points) + bytes(lips)
    out = b"".join(struct.pack("<4f3I3fB", *h) for h in head) + body + tail
    return struct.pack("<3I", 1, len(head), 12 + len(out)) + out


# The colour placed snow is drawn in, by level. The game lights models apart
# from the slope: white snow stands out on it, and its light stops at white.
# Each is the slope's colour beside a grey strip over the strip's light, both
# measured in pictures of the running game (docs/DEVELOPING.md).
SNOW_COLOUR = {
    "ML1": (252, 252, 248), "ML2": (147, 150, 135), "LX1": (178, 172, 178), "LX2": (225, 222, 216),
    "BR2": (241, 211, 158), "BR4": (194, 196, 200), "BK1": (255, 228, 178), "AU2": (136, 121, 128),
    "HD2": (180, 183, 165), "NZ1": (182, 206, 203),
}
# The same on a mountain with ground of its own, which ground.py lights: beside
# a jump in the sun, or in the moon's light.
OWN_SNOW = {
    "ML1": (255, 255, 252), "ML2": (177, 168, 152), "LX1": (183, 172, 175), "LX2": (219, 215, 207),
    "BR2": (173, 162, 166), "BR4": (162, 160, 169), "BK1": (255, 255, 244), "AU2": (175, 150, 154),
    "HD2": (161, 161, 151), "NZ1": (235, 255, 255),
}


def texture(tile, snow):
    """256x256 DXT1 with 9 levels, drawn here, repeating every 4 m: packed
    snow, planks, steel, or the orange and white of course markers. snow is
    the colour of the snow around."""
    def colour(x, y):
        grain = ((x * 7919 + y * 104729 + x * y * 31) % 97) / 96.0
        if tile == SNOW:
            v = 0.98 + 0.05 * grain - (0.03 if y % 32 < 2 else 0)
            return [c * v for c in snow]
        if tile == WOOD:
            v = (0.8 + 0.15 * grain) * (0.5 if x % 32 < 2 else 1.0)
            return 186 * v, 134 * v, 84 * v
        if tile == METAL:
            v = 140 + 25 * grain
            return v, v, v + 8
        if tile in DYES:                        # sprayed: the snow shows through
            v = 0.42 + 0.38 * grain
            return [c * v + s * (1 - v) for c, s in zip(DYES[tile], snow)]
        if tile in PLAIN:                       # x along, y up
            v = 0.9 + 0.1 * grain
            if tile == "Timber":                # logs
                v *= 0.55 + 0.45 * min(1, (y % 20) / 6)
            elif tile in ("Barn", "Tarred"):    # boards
                v *= 0.65 if x % 12 < 2 else 1
            elif tile == "Glass":               # the sky in it
                v *= 1 + 0.6 * ((x + 2 * y) % 128 < 40)
            elif tile == "Stone":
                v = (0.7 + 0.35 * ((x + y // 24 % 2 * 20) // 40 * 37 % 11 / 10)) * (0.6 if y % 24 < 2 or (x + y // 24 % 2 * 20) % 40 < 2 else 1) * v
            return [c * v for c in PLAIN[tile] or snow]
        return (232, 96, 24) if y % 64 < 32 else snow

    def to565(c):
        r, g, b = (min(255, max(0, int(v))) for v in c)
        return r >> 3 << 11 | g >> 2 << 5 | b >> 3

    out, side = b"", 256
    while side:
        step = 256 // side
        for by in range(0, max(side, 4), 4):
            for bx in range(0, max(side, 4), 4):
                px = []
                for y in range(4):
                    for x in range(4):
                        X, Y = min(bx + x, side - 1) * step + step // 2, min(by + y, side - 1) * step + step // 2
                        px.append(colour(X, Y))
                lum = [sum(p) for p in px]
                a, b = to565(px[lum.index(max(lum))]), to565(px[lum.index(min(lum))])
                if a < b:
                    a, b = b, a
                bits, hi, lo = 0, max(lum), min(lum)
                if a != b:
                    for i, l in enumerate(lum):
                        bits |= (0, 2, 3, 1)[min(3, int((hi - l) / (hi - lo + 1e-6) * 3.999))] << (2 * i)
                out += struct.pack("<2HI", a, b, bits)
        side //= 2
    return out


def model(template, shapes, centre, tile, level, own=False):
    """All that is of one material as a model: the template's records (a
    one-mesh, one-texture model from the player's Objects.gfx) round this
    mountain's own vertices. One texture a model, repeating, because the game
    shifts this one's texture a little: tiles of a shared one would show."""
    mark = struct.pack("<I", 0x0FFF0001)
    head = struct.unpack_from("<8I", template, 0)
    tex = texture(tile, NIGHT_ROOF if tile == "Roof" and level in lamps.NIGHTS else (OWN_SNOW if own else SNOW_COLOUR)[level])
    geom = template[52 + head[4]:]
    i = geom.index(mark, 4)
    vb = struct.unpack_from("<I", geom, i + 4)[0]
    verts = geom.index(mark, i + 4) + 4

    # Which way round the game's own triangles go, from the template.
    a, b, c = struct.unpack_from("<3H", geom, verts + vb + 12)
    pv = [struct.unpack_from("<3fI", geom, verts + 24 * k) for k in (a, b, c)]
    turned = sum(x * y for x, y in zip(cross(pv[0], pv[1], pv[2]), unpack_normal(pv[0][3]))) < 0

    vdata = []
    for tri, angle in shapes:
        n = cross(*tri)
        length = math.sqrt(sum(v * v for v in n))
        if length < 1e-9:
            continue
        n = [v / length for v in n]
        fx, fz = math.sin(angle), math.cos(angle)
        for p in (tri if not turned else (tri[0], tri[2], tri[1])):
            q = [a - b for a, b in zip(p, centre)]
            along, side = q[0] * fx + q[2] * fz, q[0] * fz - q[2] * fx
            if abs(n[1]) < 0.5:                 # upright: its height goes up the picture
                along, side = q[1], along if abs(n[0] * fx + n[2] * fz) < 0.7 else side
            vdata.append(struct.pack("<3fI2f", *q, pack_normal(n), side / 4, along / 4))
    return remade(template, vdata, tex, max(math.dist(p, centre) for tri, _ in shapes for p in tri), 0xAA, 0xFE)


def glow_model(template, triangles, centre, colour):
    """The halos and beams of all lamps of one colour, on the game's additive
    material: the template is the beam over a pro's challenge."""
    vdata = [struct.pack("<3fI2f", *(p[k] - centre[k] for k in range(3)), 0xFFFFFFFF, p[3], p[4])
             for tri in triangles for p in tri]
    radius = max(math.dist(p[:3], centre) for tri in triangles for p in tri)
    return remade(template, vdata, lamps.glow_texture(colour), radius, 0xEA, 0x13E)


def remade(template, vdata, tex, radius, triangles_at, corners_at):
    """A one-mesh, one-texture model of the game's with other corners (three a
    triangle) and another picture. The last two: where its records count them."""
    mark = struct.pack("<I", 0x0FFF0001)
    head = list(struct.unpack_from("<8I", template, 0))
    if head[5] != 1 or head[4] != len(tex):
        raise ValueError("the template model is not the one this tool knows")
    geom = template[52 + head[4]:]
    i = geom.index(mark, 4)
    vb, ib = struct.unpack_from("<2I", geom, i + 4)
    verts = geom.index(mark, i + 4) + 4
    rest = bytearray(geom[verts + vb + 12 + ib:])
    if struct.unpack_from("<I", rest, triangles_at)[0] * 6 != ib or struct.unpack_from("<I", rest, corners_at)[0] * 24 != vb:
        raise ValueError("the template model is not the one this tool knows")
    count = len(vdata)
    if count > 65535:
        raise ValueError("too many shapes for one model (%d corners, the most is 65535)" % count)
    idx = struct.pack("<%dH" % count, *range(count)) + (b"\0\0" if count % 2 else b"")
    vdata = b"".join(vdata)
    struct.pack_into("<4f", rest, 0x12, 0, 0, 0, radius)
    struct.pack_into("<I", rest, triangles_at, count // 3)
    struct.pack_into("<I", rest, corners_at, count)
    front = bytearray(geom[:verts])
    struct.pack_into("<2I", front, i + 4, len(vdata), len(idx))
    new = bytes(front) + vdata + geom[verts + vb:verts + vb + 12] + idx + bytes(rest)
    grown = len(new) - len(geom)
    head[2] += grown
    head[3] += grown
    return struct.pack("<8I", *head) + template[32:52] + tex + new


def cross(a, b, c):
    u, v = [q - p for p, q in zip(a[:3], b[:3])], [q - p for p, q in zip(a[:3], c[:3])]
    return [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]


def pack_normal(n):
    x, y, z = int(round(n[0] * 1023)), int(round(n[1] * 1023)), int(round(n[2] * 511))
    return (x & 0x7FF) | (y & 0x7FF) << 11 | (z & 0x3FF) << 22


def unpack_normal(v):
    s = lambda q, bits: q - (1 << bits) if q >> (bits - 1) else q
    return s(v & 0x7FF, 11) / 1023, s(v >> 11 & 0x7FF, 11) / 1023, s(v >> 22, 10) / 511


OBJECT = """{
      Type = "ScriptedObjectInstance",
      Name = "%(name)s",
      TypeSpecificData = {
        PGFName = "%(model)s",
        MainAniName = "",
        Pos = {%(x).3f, %(y).3f, %(z).3f},
        YRotation = %(turn).2f,
        ObjectScale = %(scale).3f,
        AlwaysUpdate = 0,
        ResetOnReset = 0,
        ScriptName = "DoNothing",
        Variables = {
          [1] = {VariableGroupScript = "Default"}
        },
        Parent = {Type = "None", Name = "", PositionID = 0},
        Triggers = {},
        Effects = {},
        Props = {}
      }
    }"""


def place_object(script, name, centre, model=None, turn=0, scale=1):
    found = re.search(r"ScriptedObjects = \{.*?\bObjects = \{", script, re.S)
    if not found:
        raise ValueError("the level's script has no list of objects")
    at = found.end()
    rest = script[at:]
    comma = "" if re.match(r"\s*\}", rest) else ","
    return script[:at] + "\n    " + OBJECT % {
        "name": name, "x": centre[0], "y": centre[1], "z": centre[2], "model": model or name, "turn": turn, "scale": scale} \
        + comma + rest


def set_goals(script, m):
    for ident, scores in (("HighScore", m["proScores"]), ("MediaScore", m["photoScores"])):
        for n, rank in enumerate(RANKS, 1):
            i = script.index('ID = "%s%d"' % (ident, n))
            j = script.index("Parts = {", i)
            k = re.compile(r"Value = -?[\d.]+").search(script, j)
            if not k or k.start() > script.index("Evaluator", j):
                raise ValueError("no value for %s%d in the level's challenges" % (ident, n))
            script = script[:k.start()] + "Value = %d" % scores[rank] + script[k.end():]
    return script


# The goals a mountain keeps from the level's list: its own scores, the records
# and the game's rule against repeating a trick. Sponsors, photo shoots, pros,
# the legend and the level's tricks, gaps and snowmen belong to the disc's runs.
KEPT_GOALS = re.compile(r"((High|Media)Score[123]|Record(HS|MS)|TrickDecay)$")
FLOAT = r"-?\d+(?:\.\d+)?"


def tables(script):
    """The entries of a script's one list, as (start, end) with the comma: the
    decompiler indents every entry by two spaces."""
    return [m.span() for m in re.finditer(r"^  \{\r?\n.*?^  \},?\r?\n", script, re.S | re.M)]


def keep_tables(script, change):
    """The script with change(entry) in place of each entry; None drops it."""
    out, at, kept = [], 0, []
    for a, b in tables(script):
        out.append(script[at:a])
        at = b
        new = change(script[a:b])
        if new is not None:
            kept.append(len(out))
            out.append(new.rstrip().rstrip(",") + ",\n")
    out.append(script[at:])
    if not kept:
        raise ValueError("nothing left of a script of the level")
    out[kept[-1]] = out[kept[-1]].rstrip().rstrip(",") + "\n"
    return "".join(out)


def field(block, key):
    m = re.search(r'\b%s = L?"?([^",\r\n]*)' % key, block)
    return m.group(1) if m else ""


def set_name(script, key, text):
    new, n = re.subn(r'\b%s = L"[^"]*"' % key, lambda _: '%s = L"%s"' % (key, text), script, count=1)
    if not n:
        raise ValueError("the level has no %s" % key)
    return new


def set_runs(script, m, height):
    """The level's start points, down to the ones above this mountain's pieces,
    under the mountain's name: each piece counts for the closest start that is
    higher up. height(x, z) is the snow's."""
    starts = []
    for a, b in tables(script):
        block = script[a:b]
        if field(block, "Type") == "Normal" and field(block, "SnowSkate") == "false":
            at = [float(re.search(r"\bDropLoc%s = (%s)" % (c, FLOAT), block).group(1)) for c in "XYZ"]
            if field(block, "IsDebugOnly") == "false":
                starts.append((int(field(block, "Index")), field(block, "ID"), at))
    if not starts:
        raise ValueError("the level has no start points")
    used = set()
    for it in m["items"]:
        y = height(it["x"], it["z"])
        above = [s for s in starts if y is None or s[2][1] > y] or starts
        used.add(min(above, key=lambda s: math.hypot(s[2][0] - it["x"], s[2][2] - it["z"]))[1])
    order = [s[1] for s in sorted(starts) if s[1] in used]
    name = shown(m["name"]) or mountain_id(m)

    def change(block):
        ident = field(block, "ID")
        if ident not in used or field(block, "Type") != "Normal":
            return None
        # An ID of its own: the level's string table has names for the others.
        n = order.index(ident)
        block = block.replace('ID = "%s"' % ident, 'ID = "%s"' % ids[n])
        # Counted from 0: the screen of start points opens on that one.
        block = re.sub(r"\bIndex = \d+", "Index = %d" % n, block)
        return set_name(block, "DisplayName", name if len(order) == 1 else "%s %d" % (name, n + 1))

    ids = ["Custom%d" % (n + 1) for n in range(len(order))]
    return keep_tables(script, change), ids


def own_goal(block, starts):
    """A goal of the level's for the mountain's own starts (a goal names the
    ones it counts from)."""
    return re.sub(r"\bDropPoints = \{[^}]*\}",
                  "DropPoints = {%s}" % ", ".join('"%s"' % s for s in starts), block)


def progress(script, used):
    """What a career holds for the level, new, and only for what is left: the
    starts and the goals open from the beginning."""
    entries = dict((m.group(1), m.group(0)) for m in
                   re.finditer(r"^  (\w+) = \{(?:[^\r\n]*\},?\r?$|.*?^  \},?\r?$)", script, re.S | re.M))
    out = ['  %s = {State = "Available", StateOnComplete = "Improve"}' % ident for ident in sorted(used)]
    # The last of the three opens the record, as on the game's own runs: it is
    # shown in their place, and without it a finished mountain has no scores.
    for ident, record in [("%sScore%d" % (g, n), '"Record%sS"' % g[0] if n == 3 else "")
                          for g in ("High", "Media") for n in (1, 2, 3)]:
        out.append('  %s = {State = "Available", StateOnComplete = "Complete", ActivateWhenUnlocked = "AT_ONCE",'
                   ' LockedByChallenge = {}, LockedByRank = 0, UnlockChallenge = {%s},'
                   ' Parts = {{State = "Available", StateOnComplete = "Complete"}}}' % (ident, record))
        entries.pop(ident, None)
    out += [e.rstrip().rstrip(",") for ident, e in entries.items() if KEPT_GOALS.match(ident)]
    return "Progress = {\n" + ",\n".join(out) + "\n}\n"


# ---- the pack -----------------------------------------------------------------------

def entry(z, wanted):
    for n in z.namelist():
        if n.replace("\\", "/").lower() == wanted.lower():
            return n
    raise ValueError("the level has no %s" % wanted)


def trees_of(project, level):
    """A level's trees and their trunks, from the player's copy."""
    with zipfile.ZipFile(project / "game" / "Levels" / level / (level + ".res")) as z:
        try:
            return z.read(entry(z, level + ".trees")), z.read(entry(z, level + ".treehit"))
        except ValueError:
            return None


def packs_in_use(project):
    """The other mod packs, as the game reads them (mods.json), and the
    developer challenges, which an install lists only later."""
    listed = project / "mods" / "mods.json"
    packs = json.loads(listed.read_text("utf-8")).get("packs", []) if listed.exists() else []
    if "dev-challenges" not in packs:
        packs.append("dev-challenges")
    return [project / "mods" / "packs" / p for p in packs if not p.startswith("mountain")]


def decompile(data):
    """A level's script as text. The game ships them compiled."""
    sys.path.insert(0, str(ROOT / "tools" / "assets"))
    import lua50beta
    if not lua50beta.is_beta_chunk(data):
        return data.decode("latin-1")
    jar = ROOT / "tools" / "bin" / "unluac.jar"
    if sys.platform != "android" and not jar.exists():
        raise ValueError("tools/bin/unluac.jar is missing (tools/assets/README.md says where to get it)")
    with tempfile.TemporaryDirectory() as folder:
        chunk = Path(folder) / "script.luac"
        chunk.write_bytes(lua50beta.beta_to_final(data))
        r = subprocess.run(lua50beta.unluac_command(jar, chunk),
                           capture_output=True, text=True, encoding="latin-1")
    if r.returncode or not r.stdout.strip():
        raise ValueError("a script of the level couldn't be decompiled: " + (r.stderr.strip() or "no output"))
    return lua50beta.restore_wide_literals(r.stdout)


def script_of(project, archive, z, name):
    """The script `name`, from the first pack in use that brings its own (the
    developer challenges add theirs to a level's list), else the game's."""
    for pack in packs_in_use(project):
        folder = pack / "loose" / archive
        if folder.is_dir():
            for p in folder.iterdir():
                if p.name.lower() == name.lower():
                    return decompile(p.read_bytes())
    return decompile(z.read(name))


# ---- the menu -----------------------------------------------------------------------

# Two Xbox Live screens nothing in the port opens (src/recomp_manual.c,
# amped2_pushmenu, has the same names).
CHOICE, LIST = "XBox_Live_PlayerStatus", "XBox_Live_FriendStatus"


def shown(text):
    """A name in the characters the game's fonts have."""
    flat = "".join(c for c in unicodedata.normalize("NFKC", text)
                   if " " <= c <= "\xff" and not "\x7f" <= c <= "\xa0" and c not in '"\\')
    return " ".join(flat.split())


def menu(project):
    """The pack mods/packs/mountains: the screen between RIDE! and Level
    Select, ORIGINAL RUNS or CUSTOM CREATED RUNS, and the list of the
    mountains installed. The game uses it whenever a mountain is there."""
    import dev_challenge
    out = project / "mods" / "packs" / "mountains"
    shutil.rmtree(out, ignore_errors=True)
    found = []
    for p in (project / "mods" / "packs").glob("mountain-*/mountain.json"):
        if (p.parent / "mountain.bin").exists():
            found.append((p.parent.name[len("mountain-"):], json.loads(p.read_text("utf-8"))))
    if not found:
        return
    found.sort(key=lambda f: (LEVELS.index(f[1]["level"]), f[1]["name"].lower()))
    like, like_help = "Career_ChangeGear", "Career_ChangeGear_Help"
    strings = {
        "Mountains_Original": (like, "ORIGINAL RUNS"),
        "Mountains_Original_Help": (like_help, "Ride the mountains that came with the game."),
        "Mountains_Custom": (like, "CUSTOM CREATED RUNS"),
        "Mountains_Custom_Help": (like_help, "Ride runs built by players. The skill points you earn count."),
        "Mountains_Title": (like, "CUSTOM CREATED RUNS")}
    items = []
    for n, (ident, m) in enumerate(found, 1):
        key = "Mountains_%d" % n
        strings[key] = (like, shown(m["name"]).upper() or ident.upper())
        strings[key + "_Help"] = (like_help, "By %s, %s. Pro score %s, photo score %s." % (
            shown(m["creator"]) or "unknown", "heights " + shown(m["credit"]) if shown(m.get("credit", "")) else "on the slope of " + dev_challenge.MOUNTAINS[m["level"]],
            format(m["proScores"]["high"], ","), format(m["photoScores"]["high"], ",")))
        items.append(("$" + key, key, key + "_Help", [
            "$FlyButton", 'StartMountain("%s")' % ident, 'SetActiveControl("")', "FlyEverythingOff()",
            "WaitForFlyEverythingOff()", "Yield()", "Yield()", "LaunchGame()"]))
    choice = [("$" + key, key, key + "_Help", ["$FlyButton", 'PushMenu("%s")' % to])
              for key, to in (("Mountains_Original", "OriginalRuns"), ("Mountains_Custom", LIST))]
    game, base = project / "game", "GuiPackages/Base.rui"
    files = {}
    for screen, its in ((CHOICE, choice), (LIST, items)):
        files.update(dev_challenge.scene_files(game, its, screen, "player-made mountains (tools/mods/mountain.py)"))
    # A string table is one file: ours is the one in use, with these added.
    built = project / "mods" / "build" / "game" / base
    files.update(dev_challenge.string_tables(built if built.exists() else game / base, strings,
                                             [p / "loose" / base for p in packs_in_use(project)]))
    for name, data in files.items():
        p = out / "loose" / base / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    print("CUSTOM CREATED RUNS lists %d mountain(s)" % len(items))


MAX_PARTS = 24


def parts(show, owner, lit):
    """The triangles by material, each a model of its own: {(tile, spot):
    [(triangle, angle)]}. The game lights an object as a whole, by the lamps
    that reach its place. So with lamps about, what stands near each other is
    a model too; what is long, and the lamps' own posts, stay out of it (spot
    None)."""
    side = 40
    while True:
        out = {}
        for tile in (SNOW, WOOD, METAL, MARK, *DYES, *PLAIN):
            for (tri, of, angle), it in zip(show, owner):
                if of == tile:
                    far = not lit or it["kind"] in ("lift", "fence", "lamp")
                    spot = None if far else (int(it["x"] // side), int(it["z"] // side))
                    out.setdefault((tile, spot), []).append((tri, angle))
        if len(out) <= MAX_PARTS:
            return out
        side *= 2


def build(project, m):
    level, ident = m["level"], mountain_id(m)
    pack = "mountain-" + ident
    out = project / "mods" / "packs" / pack
    folder = project / "game" / "Levels" / level
    own, new = "ground" in m, {}
    gfx, res = ("Levels/%s/%s.%s/" % (level, level, kind) for kind in ("gfx", "res"))
    with zipfile.ZipFile(folder / (level + ".gfx")) as z:
        name = entry(z, level + ".pgf")
        data = z.read(name)
        if own:
            box = ground.Hit(ground.Model(data).hit).node(0)[:6]        # the level's own, before
            snow = blank.Slope(m["ground"], blank.floor_of(level, box))
            made = snow.ground()
            data = ground.replace(data, made)
            snow.box = ground.Hit(ground.Model(data).hit).node(0)[:6]
            light = entry(z, "Lightmap.xpr"), z.read(entry(z, "Lightmap.xpr"))
        else:
            snow = Terrain(data)
    shapes, owner = Shapes(snow), []            # owner: which thing each triangle is of
    for n, it in enumerate(m["items"], 1):
        shapes.add(n, it)
        owner += [it] * (len(shapes.show) - len(owner))
    shapes.solid = [one for one in shapes.solid if one[1] != OWN]
    if own or shapes.piled:
        new[gfx + name] = ground.dress(data, shapes.piled)
    if len(shapes.ride) > MAX_RIDE or len(shapes.solid) > MAX_SOLID:
        raise ValueError("too much on one mountain: %d surfaces to ride (the most is %d), %d solid ones (%d)"
                         % (len(shapes.ride), MAX_RIDE, len(shapes.solid), MAX_SOLID))
    night = own and level in lamps.NIGHTS
    lit = [lamps.Lamp(*one) for one in shapes.lamps] if night else []
    with zipfile.ZipFile(folder / (level + ".res")) as z:
        rails_name, pipes_name = entry(z, level + ".rl"), entry(z, level + ".hp")
        pipes = struct.pack("<3I", 1, 0, 12) if own else z.read(pipes_name)
        rails = struct.pack("<3I", 1, 0, 12) if own else z.read(rails_name)
        map_name = entry(z, level + "_ScriptedObjectsMap.scm.lua")
        goals_name = entry(z, level + "_Challenges.lua")
        where = "Levels/%s/%s.res" % (level, level)
        script = script_of(project, where, z, map_name)
        goals = set_goals(script_of(project, where, z, goals_name), m)
        points = decompile(z.read(entry(z, level + "_DropPoints.lua")))
        runs, starts = blank.starts(points, m, snow, sys.modules[__name__]) if own else set_runs(points, m, snow.height)
        if own:
            info = decompile(z.read(entry(z, "LevelInfo.lua")))
            lo, hi = snow.extent()
            script, wood = blank.without_lifts(script), blank.tree_files(m, snow, lambda name: trees_of(project, name))
            if wood:
                new[res + level + ".trees"], new[res + level + ".treehit"] = wood[:2]
            new[gfx + light[0]] = ground.shade(light[1], made, (lo[0], lo[2], hi[0], hi[2]),
                                               blank.sun_of(level, info, box), wood[2] if wood else (), lit, shapes.piled)
            if night:
                new[res + entry(z, "DynamicLights.CFG")] = lamps.config(lit, (hi[0], lo[1] - 1000, hi[2]))
            media = entry(z, "MediaObjectsMap.scm.lua")
            new.update({res + entry(z, "LevelInfo.lua"): blank.level_info(info, snow, box).encode("latin-1"),
                        res + entry(z, level + ".bnd"): blank.boundary(m, snow),
                        res + media: blank.photographers(decompile(z.read(media)), m, snow).encode("latin-1")})
            if any(n.lower() == "blowingsnow.lua" for n in z.namelist()):       # it blows only in some levels
                new[res + entry(z, "BlowingSnow.lua")] = b"BlowingSnow = {\n  Emitters = {}\n}\n"
        goals = keep_tables(goals, lambda b: own_goal(b, starts) if KEPT_GOALS.match(field(b, "ID")) else None)
        new_career = progress(decompile(z.read(entry(z, level + "_Progress.lua"))), starts)
    with zipfile.ZipFile(project / "game" / "Objects" / "Objects.gfx") as z:
        template, beam = z.read(entry(z, "CapitaArt.pgf")), z.read(entry(z, "ProChallengeBeam.PGF"))
    models = {}
    middle = lambda points: [(min(p[k] for p in points) + max(p[k] for p in points)) / 2 for k in range(3)]
    for (tile, spot), part in parts(shapes.show, owner, bool(lit)).items():
        centre = middle([p for tri, _ in part for p in tri])
        if lit and spot is None:
            centre[1] -= 500                    # out of the lamps' reach
        elif lit:
            centre = lamps.stand_for(lit, [middle(tri) for tri, _ in part], centre, snow.height)
        name = "REA_%s_%s" % (tile, level) + ("_%d_%d" % spot if spot else "")
        models["Objects/Objects.gfx/%s.pgf" % name] = model(template, part, centre, tile, level, own)
        script = place_object(script, name, centre)
    for colour in sorted({one[3] for one in shapes.lamps} if lit else ()):
        part = [t for place, reach, high, of in shapes.lamps if of == colour for t in lamps.glow(place, reach, high)]
        centre, name = middle([p for tri in part for p in tri]), "REA_Glow%d_%s" % (colour, level)
        models["Objects/Objects.gfx/%s.pgf" % name] = glow_model(beam, part, centre, colour)
        script = place_object(script, name, centre)
    for n, (name, at, turn, scale, nx, nz) in enumerate(shapes.objects, 1):
        up = "_T%.4f_%.4f" % (nx, nz) if abs(nx) + abs(nz) > 0.002 else ""      # read by src/mountain.c
        script = place_object(script, "REA_%d%s" % (n, up), at, name, turn, scale)
    if shapes.lifts:
        script, new[res + level + "_Lifts.pth"] = blank.lift_files(script, level, shapes.lifts)
    if own or shapes.pipes:
        new[res + pipes_name] = add_pipes(pipes, shapes.pipes)
    new.update({res + rails_name: add_rails(rails, shapes.rails), res + map_name: script.encode("latin-1"),
                res + goals_name: goals.encode("latin-1"), **models})
    shutil.rmtree(out, ignore_errors=True)
    for path, data in new.items():
        p = out / "loose" / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data.encode("latin-1") if isinstance(data, str) else data)
    (out / "starts.lua").write_bytes(runs.encode("latin-1"))
    (out / "progress.lua").write_bytes(new_career.encode("latin-1"))
    sized = [p for name, p, _, k, *_ in shapes.objects if k != 1 and name in [MODELS[kind] for kind in BODY]]
    (out / "mountain.bin").write_bytes(
        b"A2MT" + struct.pack("<I4s44s6fI", 2, level.encode(), (shown(m["name"]) or ident).encode("latin-1"),
                              *snow.box, len(shapes.ride))
        + b"".join(struct.pack("<9f", *a, *b, *c) for a, b, c in shapes.ride)
        + struct.pack("<I", len(shapes.solid))
        + b"".join(struct.pack("<9fI", *a, *b, *c, made) for (a, b, c), made in shapes.solid)
        + struct.pack("<I", len(sized)) + b"".join(struct.pack("<3f", *p) for p in sized))
    (out / "mountain.json").write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", "utf-8")
    print("%s by %s on %s: %d things, %d surfaces to ride, %d solid, %d rails, %d start(s) -> mods/packs/%s"
          % (m["name"], m["creator"], level, len(m["items"]), len(shapes.ride), len(shapes.solid),
             len(shapes.rails), len(starts), pack))


OWN_README = """Your own mountains
==================

Put the mountains you saved in the mountain editor here (the .json files), or
those a friend sent you. Then run "Add my mountains" in the folder above (on
Linux add-my-mountains.sh). They are in the game under Ride!, Custom created
runs.

To take one out, delete its file here and run it again.

The editor is "Mountain editor.html" in the folder above. Its Guide button
explains everything.
"""


def mine(project, files):
    """The player's own: every mountain in my-mountains/, and `files`, which
    are copied there first. A pack made here has a file `mine` in it, and goes
    again once its mountain does. The packs of the release stay as they are."""
    folder, packs, bad = project / "my-mountains", project / "mods" / "packs", 0
    folder.mkdir(exist_ok=True)
    (folder / "README.txt").write_text(OWN_README, "utf-8")
    if not (project / "mods" / "build" / "game").is_dir():
        print("The game was installed without the RE-Amped2 menus, where the mountains are picked.\n"
              "Run the installer again with the menus ticked, then this.")
        return 1
    sys.path.insert(0, str(ROOT / "tools" / "assets"))
    import lua50beta
    if not lua50beta.has_java():
        print("This needs Java, and it wasn't found. Run the RE-Amped2 installer again: it can fetch it.")
        return 1
    ships = lambda ident: (packs / ("mountain-" + ident)).exists() and not (packs / ("mountain-" + ident) / "mine").exists()
    for f in map(Path, files):
        try:
            m = load(f)
            to = folder / (mountain_id(m) + ".json")
            if ships(mountain_id(m)):
                raise ValueError("RE-Amped2 comes with a mountain called %s. Give this one another name in the editor." % m["name"])
            if not to.exists():
                shutil.copyfile(f, to)
            elif not to.samefile(f):
                if load(to)["creator"] != m["creator"]:     # not a newer version of it
                    raise ValueError("my-mountains has another %s, by %s. Give one of them another name in the editor."
                                     % (m["name"], load(to)["creator"]))
                shutil.copyfile(f, to)
        except (OSError, ValueError) as e:
            bad += 1
            print("%s can't be used:\n  %s" % (f.name, e))
    wanted = {}
    for f in sorted(folder.glob("*.json"), key=lambda f: f.stat().st_mtime):    # of two with one name, the newer
        try:
            m = load(f)
            wanted[mountain_id(m)] = m
        except (OSError, ValueError) as e:
            bad += 1
            print("my-mountains/%s can't be used:\n  %s" % (f.name, e))
    for ident, m in wanted.items():
        pack = packs / ("mountain-" + ident)
        if ships(ident):        # perhaps this very one, sent in and accepted
            print("%s comes with RE-Amped2 now, so the one in my-mountains is left out." % m["name"])
            continue
        try:
            build(project, m)
            (pack / "mine").write_text("made from my-mountains\n", "utf-8")
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
            bad += 1
            print("%s: %s" % (m["name"], e))
    if not bad:                 # a file that can't be read may be one of these
        for mark in packs.glob("mountain-*/mine"):
            if mark.parent.name[len("mountain-"):] not in wanted:
                shutil.rmtree(mark.parent, ignore_errors=True)
                print("Taken out: " + mark.parent.name[len("mountain-"):])
    menu(project)
    if not wanted:
        print("There are no mountains in the my-mountains folder. Make one with the mountain editor.")
    elif not bad:
        print("Done. Start the game, choose Ride!, then Custom created runs.")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description="Player-made mountains (docs/mountains.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check", help="is the file a good mountain?")
    p.add_argument("files", nargs="+")
    p = sub.add_parser("build", help="make the mod pack from the player's own game files")
    p.add_argument("files", nargs="+")
    p.add_argument("--project", type=Path, default=ROOT)
    p = sub.add_parser("remove", help="take a mountain out again")
    p.add_argument("id")
    p.add_argument("--project", type=Path, default=ROOT)
    p = sub.add_parser("menu", help="make the menu's list of the installed mountains again")
    p.add_argument("--project", type=Path, default=ROOT)
    p = sub.add_parser("mine", help="add the player's own, from my-mountains/ (and FILES, copied there)")
    p.add_argument("files", nargs="*")
    p.add_argument("--project", type=Path, default=ROOT)
    a = ap.parse_args()
    if a.cmd == "mine":
        return mine(a.project, a.files)
    if a.cmd == "check":
        failed = 0
        for f in a.files:
            try:
                m = load(f)
                print("%s: ok, %s by %s on %s, %d things" % (f, m["name"], m["creator"], m["level"], len(m["items"])))
            except (OSError, ValueError) as e:
                failed += 1
                print("%s:\n  %s" % (f, e))
        return 1 if failed else 0
    if a.cmd == "remove":
        if not re.fullmatch(r"[a-z0-9-]+", a.id):
            sys.exit("no such mountain")
        shutil.rmtree(a.project / "mods" / "packs" / ("mountain-" + a.id), ignore_errors=True)
        menu(a.project)
        return 0
    if a.cmd == "menu":
        menu(a.project)
        return 0
    failed = 0
    for f in a.files:
        try:
            build(a.project, load(f))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
            failed += 1
            print("%s: %s" % (f, e), file=sys.stderr)
    menu(a.project)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
