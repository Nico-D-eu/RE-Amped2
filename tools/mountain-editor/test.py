"""Do the editor's page and the build tool agree?

    python tools/mountain-editor/test.py

mountain.js draws and checks a mountain; tools/mods/mountain.py checks and
builds it. This gives both the same mountains, good and bad ones, and
compares the verdicts and every corner of every shape. It needs Node.js and
no game files; the levels in game/Levels are compared too if they are there.
"""
import json
import math
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "tools" / "mods"), str(HERE)]
import blank as B  # noqa: E402
import ground as G  # noqa: E402
import lamps as L  # noqa: E402
import mountain as M  # noqa: E402
import norway  # noqa: E402
import trees as T  # noqa: E402

# Straight down at x, with one thing at (100, 100): does it stop the rider?
WAYS = [(it, x, stops) for it, x, stops in (
    ({"kind": "lamp"}, 100, True), ({"kind": "lamp"}, 102, False),
    ({"kind": "gate", "width": 12}, 100, False), ({"kind": "gate", "width": 12}, 106, True),
    ({"kind": "fence", "rotation": 90}, 110, True), ({"kind": "fence", "rotation": 90}, 97, False),
    ({"kind": "banner"}, 100, True), ({"kind": "cabin"}, 100, True), ({"kind": "cabin"}, 105.5, False), ({"kind": "lift", "length": 100}, 100, True),
    ({"kind": "bus", "rotation": 90}, 90, True), ({"kind": "bus", "rotation": 90, "scale": 0.5}, 110, False),
    ({"kind": "snowmobile"}, 100, True), ({"kind": "snowcat", "scale": 2, "rotation": 180}, 100, True), ({"kind": "helicopter"}, 100, True),
    ({"kind": "box"}, 100, False), ({"kind": "box", "height": 2}, 100, True),
    ({"kind": "rail"}, 100, False), ({"kind": "rail", "height": 2, "endHeight": 2}, 100, True),
    ({"kind": "jump", "rotation": 90, "curve": 0, "length": 20}, 118, False), ({"kind": "jump", "rotation": 90, "curve": 0, "length": 20}, 102, False),
    ({"kind": "jump", "rotation": 180}, 100, False), ({"kind": "quarter", "rotation": 180}, 100, False),
    ({"kind": "halfpipe"}, 107.5, False), ({"kind": "halfpipe", "rotation": 90}, 130, False))]      # snow slopes down on every side

NODE = r"""
const fs = require("fs"), M = require(process.argv[2]), job = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const [G, T, R] = ["ground.js", "trees.js", "groups.js"].map(f => require(require("path").join(require("path").dirname(process.argv[2]), f)));
const flat = s => [...s.show.flatMap(([t]) => t.flat()), ...s.piled.flatMap(([t, n]) => [...t.flat(), ...n.flat()]), ...s.ride.flat(2), ...s.solid.flatMap(([t, made]) => [...t.flat(), made]), ...s.rails.flat(2),
  ...s.objects.flatMap(([, p, turn, k, nx, nz]) => [...p, turn, k, nx, nz]), ...s.lamps.flatMap(([p, ...of]) => [...p, ...of]), ...s.lifts.flatMap(([l, kind]) => [...l.flat(), kind])];
const readable = async m => { if (!m || !m.ground || M.problems(m).length) return 1; try { await G.Land.read(m.ground); if (m.trees) await T.read(m.trees); return 0; } catch { return 1; } };
const slope = { height: (x, z) => 100 - 0.3 * z + 0.1 * x + 2 * Math.sin(x / 20) * Math.cos(z / 30) };
(async () => {
  const out = { verdicts: job.verdicts.map(m => M.problems(m).length), shapes: [], levels: [], kinds: M.KINDS, foot: M.FOOT, grades: M.GRADES, graded: Object.entries(M.GRADED).flatMap(([kind, all]) => Object.entries(all).map(([name, it]) => [name, M.grade({ kind, ...it })])), jumps: job.jumps.map(it => M.grade(it)), nights: T.NIGHTS };
  for (const it of job.shapes) { const s = new M.Shapes(slope); s.add(1, it); out.shapes.push(flat(s)); }
  out.stopped = job.ways.map(([it, x]) => {          // a rider who goes straight down past z = 100, at x
    const s = new M.Shapes(slope); s.add(1, { x: 100, z: 100, ...it });
    return M.stopped(s.solid, Array.from({ length: 400 }, (_, k) => [x, slope.height(x, 60 + k / 4), 60 + k / 4]));
  });
  for (const [file, name, points] of job.levels) {
    const b = fs.readFileSync(file), t = new M.Terrain(await M.unzip(b.buffer.slice(b.byteOffset, b.byteOffset + b.length), name));
    out.levels.push([t.tris.length / 9, points.map(p => t.height(...p))]);
  }
  out.verdicts = await Promise.all(job.verdicts.map(async (m, i) => m && m.ground ? readable(m) : out.verdicts[i]));
  // A ground written by the tool, read here, changed by every brush, and written.
  const land = await G.Land.read(job.ground);
  out.read = job.points.map(p => land.height(...p));
  for (const tool of [...Object.keys(G.BRUSHES), 0, 1, 2, 3])
    G.brush(land, tool, 200 + 60 * (typeof tool === "number" ? tool : 1), 190, 45, 0.7, 0.2, { x: 210, z: 180, y: land.height(210, 180), slope: land.slope(210, 180) });
  G.carve(land, [[380, 100], [250, 150], [60, 120]], { width: 20 });
  out.ground = await land.write();
  const again = await G.Land.read(out.ground);
  out.written = job.points.map(p => again.height(...p));
  out.changed = land.h.reduce((n, v, i) => Math.max(n, Math.abs(v - again.h[i])), 0);
  out.begins = [];
  for (const size in G.SIZES) for (const shape in G.SHAPES) { const g = G.begin(size, shape, 28, true); out.begins.push([size + " " + shape, ...g.range(), await g.write()]); }
  // The forests: the table, a wood written there and read here, one planted here.
  out.forests = Object.fromEntries(Object.entries(T.FORESTS).map(([f, kinds]) => [f, kinds.map(k => k.slice(0, 2))])); out.skies = T.SKIES;
  const wood = await T.read(job.trees); out.wood = wood.list; out.woodAt = wood.list.map(t => [...T.at(again, t), T.size(t)]);
  const list = T.fill(again, "BR2", "mixed", 1, 0.9, () => true, 700); out.planted = [list, await T.write({ forest: "BR2", list })];
  let least = 1e9; for (const a of list) for (const b of list) if (a !== b) { const [p, q] = [T.at(again, a), T.at(again, b)]; least = Math.min(least, Math.hypot(p[0] - q[0], p[1] - q[1])); }
  out.least = [list.length, least, T.gap(0.9)];
  out.others = Object.keys(T.FORESTS).map(f => T.another({ forest: "BR2", list }, f)).map(w => [w.forest, Math.max(...w.list.map(t => t[0]))]);
  // Groups: taken and put back, they stand as they stood.
  out.groups = [];
  for (const g of R.check(JSON.parse(R.file(R.READY)))) {
    const there = R.put(g, 210, 140, -77), back = R.put(R.take("again", there, 31), ...R.middle(there), 31);
    out.groups.push([g.name, Math.max(...there.flatMap((it, i) => ["x", "z", "rotation"].map(k => { const d = Math.abs(it[k] - back[i][k]); return k === "rotation" ? Math.min(d, 360 - d) : d; }))), there.map(i => i.rotation)]);
  }
  // Measured heights: every way a file can be packed gives the same mountain.
  const S = require(require("path").join(require("path").dirname(process.argv[2]), "survey.js"));
  const file = f => { const b = new Blob([fs.readFileSync(f)]); b.name = f; return b; };
  out.surveys = [];
  for (const files of job.surveys) {
    try {
      const s = await S.open(files.map(file)), up = await S.uphill(s, job.piece), m = await S.make(s, up, { snow: 0, forest: "HD2" }), f = S.frame(up), twice = await S.make(s, up, { snow: 0, forest: "HD2", steep: 2 });
      out.surveys.push({ tops: s.tops.length, credit: S.credit(s), turn: up.turn, drop: m.drop, low: m.low, steep: [twice.drop / m.drop, Math.max(...job.spots.map(p => { const at = f.from(...p); return Math.abs(twice.land.height(...at) - 2 - 2 * (m.land.height(...at) - 2)); }))], spots: job.spots.map(p => { const [x, z] = f.from(...p); return m.land.height(x, z) + m.low - 2; }),
        trees: m.wood.list.map(t => { const [x, z] = T.at(m.land, t); return [...f.to(x, z), T.size(t) * T.FORESTS.HD2[t[0]][3]]; }), run: m.run, starts: [m.start, m.finish],
        groomed: m.land.s.reduce((n, k) => n + (k === 1), 0) / m.land.s.length,
        wrong: M.problems({ ...job.verdicts[0], level: "NZ1", credit: "© Kartverket", items: [], ground: await m.land.write(), starts: [m.start], finish: m.finish, runs: [m.run], ...(m.wood.list.length ? { trees: await T.write(m.wood) } : {}) }) });
    } catch (e) { out.surveys.push(e.message); }
  }
  out.badGroups = job.badGroups.map(g => { try { R.check(g); return 0; } catch { return 1; } });
  fs.writeFileSync(process.argv[4], JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


class Slope:
    def height(self, x, z):
        return 100 - 0.3 * z + 0.1 * x + 2 * math.sin(x / 20) * math.cos(z / 30)


def good():
    s = {"low": 1000, "medium": 2000, "high": 3000}
    return {"format": M.FORMAT, "version": 1, "name": "Büyük Dağ, 2", "creator": "Ån Rider", "type": "regular",
            "level": "ML1", "proScores": dict(s), "photoScores": dict(s), "items": [{"kind": "jump", "x": 1, "z": 2}]}


def ground():
    c = 2 * G.TILE
    return {"tilesX": 2, "tilesZ": 2, "step": 5, **B.encode(c, [
        200 + 1.1 * (k % (c + 1)) + 9 * math.sin(k // (c + 1) / 7) for k in range((c + 1) * (c + 1))],
        bytes((k // 9) % 4 for k in range(c * c)))}


def forest(n=300, forest="ML1"):
    return {"forest": forest, "count": n, "places": B.pack(b"".join(
        T.RECORD.pack(k % 4, k * 7 % 256, k * 211 % 65536, k * 1999 % 65536) for k in range(n)))}


def bad_groups():
    g = {"name": "Mine", "items": [{"kind": "jump", "x": 1, "z": 2}]}
    for groups in ([{**g, "items": []}], [{**g, "name": "<b>"}], [{**g, "items": [{"kind": "bomb", "x": 0, "z": 0}]}],
                   [{**g, "items": [{"kind": "jump", "x": "1", "z": 2}]}], [{**g, "items": g["items"] * 61}], [5],
                   [{**g, "items": [{"kind": "lift", "x": 0, "z": 0, "script": "x"}]}], [{**g, "items": [{"kind": "lamp", "x": 0, "z": 0, "reach": 900}]}]):
        yield {"format": "re-amped2-groups", "version": 1, "groups": groups}
    yield {"format": "x", "version": 1, "groups": [g]}


def blank():
    return {**good(), "level": "NZ1", "trees": forest(), "items": [], "ground": ground(), "starts": [{"x": 380, "z": 100, "rotation": -90}],
            "finish": {"x": 60, "z": 100}, "runs": [[[380, 100], [60, 100]]], "photos": [{"x": 200, "z": 120}]}


def bad_ground():
    def but(what, **new):
        return "blank: " + what, {**blank(), **new}
    g = ground()
    yield but("on a level for events", level="BR1")
    t = forest()
    for what, new in (("name", {"forest": "NZ1"}), ("a list for a name", {"forest": ["ML1"]}), ("no trees", {"count": 0}), ("too many", {"count": 5001}), ("half a tree", {"count": 2.5}),
                      ("count", {"count": 299}), ("not packed", {"places": "AAAA"}), ("not base64", {"places": "<b>"}), ("a number", {"places": 5}),
                      ("extra", {"model": "x"}), ("kind", {"forest": "AU2"}), ("kind", {"forest": "constructor"})):
        yield but("trees " + what, trees={**t, **new})
    yield but("trees a list", trees=[])
    yield but("no ground", ground=None)
    for what, new in (("tiles", {"tilesX": 1}), ("half a tile", {"tilesX": 2.5}), ("too many tiles", {"tilesX": 13, "tilesZ": 13}),
                      ("step", {"step": 1}), ("extra", {"file": "x"}), ("not text", {"heights": 5}), ("not base64", {"heights": "<b>"}),
                      ("not packed", {"heights": "AAAA"}), ("too short", {"heights": g["surfaces"]}),
                      ("too long", {"surfaces": g["heights"]}), ("surface", {"surfaces": B.pack(bytes([9]) * 6400)})):
        yield but("ground " + what, ground={**g, **new})
    yield but("no start", starts=[])
    yield but("five starts", starts=blank()["starts"] * 5)
    yield but("start outside", starts=[{"x": 401, "z": 1}])
    yield but("start with more", starts=[{"x": 100, "z": 100, "id": "x"}])
    yield but("no finish", finish=None)
    yield but("huge finish", finish={"x": 60, "z": 100, "width": 4000})
    yield but("a line of one point", runs=[[[1, 2]]])
    yield but("a line of names", runs=[[["a", 2], [3, 4]]])
    yield but("photographer", photos=[{"x": 100}])
    yield but("half a style", items=[{"kind": "banner", "x": 90, "z": 90, "style": 1.5}])
    yield but("seven lifts", items=[{"kind": "lift", "x": 90, "z": 90, "length": 60}] * 7)
    yield but("a lamp with a pitch", items=[{"kind": "lamp", "x": 90, "z": 90, "pitch": 5}])
    yield but("a lamp of a fifth colour", items=[{"kind": "lamp", "x": 90, "z": 90, "colour": 5}])
    yield but("a banner with a pitch", items=[{"kind": "banner", "x": 90, "z": 90, "pitch": 5}])


# ---- measured heights ----
EAST, NORTH, WIDE, LONG = 350000, 6800000, 700, 420         # the made-up survey: its top left corner and its size in metres
WOOD = [(e, n, 6 + (e + n) % 13) for e in range(EAST + 30, EAST + WIDE - 30, 23) for n in range(NORTH - LONG + 30, NORTH - 30, 19) if not NORTH - 230 < n < NORTH - 170]      # a run is cut through it


def hill(e, n):
    """Down to the east, and a little to the south."""
    return 900 - 0.25 * (e - EAST) + 0.05 * (n - NORTH) + 4 * math.sin((e - EAST) / 60) * math.cos((n - NORTH) / 45)


def tif(heights, w, h, pack="", bits=32, big=False, end="<", tile=0, ahead=1, epsg=25833, x=EAST, y=NORTH, px=1):
    """A GeoTIFF of heights, in one of the ways they come in."""
    kind, code = (3, {32: "f", 64: "d"}[bits]) if bits != 16 else (2, "h")
    tw, th = (tile, tile) if tile else (w, 50)
    data = []
    for r in range(0, h, th):
        for c in range(0, w, tw):
            rows = [[heights[j * w + i] if i < w and j < h else -32767 for i in range(c, c + tw)] for j in range(r, r + th if tile else min(h, r + th))]
            raw = b""
            for v in rows:
                if ahead == 3:                                  # by weight, the heaviest first, then differences
                    b = struct.pack(">%d%s" % (tw, code), *v)
                    b = bytes(b[i * bits // 8 + k] for k in range(bits // 8) for i in range(tw))
                    raw += bytes((b[i] - (b[i - 1] if i else 0)) & 255 for i in range(len(b)))
                elif ahead == 2:
                    raw += struct.pack(end + "%dH" % tw, *((v[i] - (v[i - 1] if i else 0)) & 65535 for i in range(tw)))
                else:
                    raw += struct.pack("%s%d%s" % (end, tw, code), *v)
            data.append(zlib.compress(raw) if pack == "deflate" else lzw(raw) if pack == "lzw" else raw)
    where = [(322, 3, [tw]), (323, 3, [th])] if tile else [(278, 3, [th])]
    tags = sorted([(256, 3, [w]), (257, 3, [h]), (258, 3, [bits]), (259, 3, [{"": 1, "lzw": 5, "deflate": 8}[pack]]), (277, 3, [1]), (317, 3, [ahead]), (339, 3, [kind]), *where,
                   (324 if tile else 273, 4, [0] * len(data)), (325 if tile else 279, 4, [len(d) for d in data]), (33550, 12, [px, px, 0]), (33922, 12, [0, 0, 0, x, y, 0]),
                   (34735, 3, [1, 1, 0, 2, 1024, 0, 1, 1, 3072, 0, 1, epsg]), (42113, 2, b"-32767\0")])
    head, entry, n, room = (16, 20, "Q", 8) if big else (8, 12, "I", 4)
    at = head + (8 if big else 2) + entry * len(tags) + room
    sizes = {3: 2, 4: 4, 12: 8, 2: 1}
    rest = at + sum(len(v) * sizes[t] + 7 & ~7 for _, t, v in tags if len(v) * sizes[t] > room)
    places = [rest + sum(map(len, data[:i])) for i in range(len(data))]
    ifd = tail = b""
    for tag, t, v in tags:
        v = places if tag in (273, 324) else v
        d = v if t == 2 else struct.pack("%s%d%s" % (end, len(v), {3: "H", 4: "I", 12: "d"}[t]), *v)
        if len(d) > room:
            d, tail = struct.pack(end + n, at + len(tail)), tail + d + b"\0" * (-len(d) % 8)
        ifd += struct.pack(end + "HH" + n, tag, t, len(v)) + d.ljust(room, b"\0")
    mark = b"II" if end == "<" else b"MM"
    first = mark + (struct.pack(end + "HHHQ", 43, 8, 0, 16) if big else struct.pack(end + "HI", 42, 8))
    return first + struct.pack(end + ("Q" if big else "H"), len(tags)) + ifd + b"\0" * room + tail + b"".join(data)


def lzw(raw):
    """Packs as TIFF's LZW does."""
    out, bits, n, table, wide, s = bytearray(), 0, 0, None, 9, b""

    def put(code):
        nonlocal bits, n
        bits, n = bits << wide | code, n + wide
        while n >= 8:
            n -= 8
            out.append(bits >> n & 255)
            bits &= (1 << n) - 1
    put(256)
    table = {bytes([i]): i for i in range(256)}
    for b in raw:
        t = s + bytes([b])
        if t in table:
            s = t
            continue
        put(table[s])
        table[t] = len(table) + 2
        size = len(table) + 2
        wide = 9 if size < 512 else 10 if size < 1024 else 11 if size < 2048 else 12
        if size == 4094:
            put(256)
            table, wide = {bytes([i]): i for i in range(256)}, 9
        s = bytes([b])
    put(table[s])
    size = len(table) + 3
    wide = 9 if size < 512 else 10 if size < 1024 else 11 if size < 2048 else 12
    put(257)
    if n:
        out.append(bits << 8 - n & 255)
    return bytes(out)


def surveys(d):
    """(what it is, its files, is it good)"""
    ground = [hill(EAST + i % WIDE + 0.5, NORTH - i // WIDE - 0.5) for i in range(WIDE * LONG)]
    top = ground[:]
    for e, n, y in WOOD:                # a cone each
        for a in range(-3, 4):
            for b in range(-3, 4):
                i = (NORTH - n + b) * WIDE + e - EAST + a
                top[i] = max(top[i], ground[i] + y * (1 - math.hypot(a, b) / 4))
    for i in range(20):                 # and a house
        top[380 * WIDE + 40 + i % 5 * 1:380 * WIDE + 52] = [ground[380 * WIDE + 40] + 6] * 12
    west = [v for r in range(LONG) for v in ground[r * WIDE:r * WIDE + 400]]
    east = [v for r in range(LONG) for v in ground[r * WIDE + 390:(r + 1) * WIDE]]
    holes = ground[:]
    for r in range(100, 300):
        holes[r * WIDE + 200:r * WIDE + 500] = [-32767] * 300
    n = [0]

    def file(*a, **k):
        n[0] += 1
        p = d / ("%d.tif" % n[0])
        p.write_bytes(tif(*a, **k))
        return str(p)
    tops = file(top, WIDE, LONG, "lzw", tile=128)
    own = d / "norway.tif"
    norway.write(own, __import__("array").array("f", ground), EAST, NORTH, WIDE, LONG)
    yield "plain", [file(ground, WIDE, LONG)], True
    yield "with its tops", [tops, file(ground, WIDE, LONG, "deflate")], True
    yield "norway.py's", [str(own), tops], True
    yield "LZW in tiles", [file(ground, WIDE, LONG, "lzw", tile=128)], True
    yield "LZW in strips", [file(ground, WIDE, LONG, "lzw")], True
    yield "64 bits, big end first", [file(ground, WIDE, LONG, "deflate", bits=64, end=">")], True
    yield "BigTIFF", [file(ground, WIDE, LONG, big=True, tile=64)], True
    yield "differences of numbers with decimals", [file(ground, WIDE, LONG, "deflate", ahead=3, tile=128)], True
    yield "the same, 64 bits", [file(ground, WIDE, LONG, "lzw", bits=64, ahead=3)], True
    yield "whole metres", [file([round(v) for v in ground], WIDE, LONG, "lzw", bits=16, ahead=2)], True
    yield "two files side by side", [file(west, 400, LONG), file(east, WIDE - 390, LONG, x=EAST + 390)], True
    yield "a hole", [file(holes, WIDE, LONG)], False
    yield "elsewhere", [file(ground, WIDE, LONG, x=0)], False
    yield "two grids", [tops, file(ground, WIDE, LONG, epsg=25832)], False
    for what, data in (("cut short", (d / "1.tif").read_bytes()[:90000]), ("no header", (d / "1.tif").read_bytes()[:12]), ("not a TIFF", b"x" * 5000), ("nothing", b"")):
        p = d / (what + ".tif")
        p.write_bytes(data)
        yield what, [str(p)], False


def trees_on_a_level():
    return {**good(), "trees": forest()}


def lift_on_a_level():
    return {**good(), "items": [{"kind": "lift", "x": 90, "z": 90}]}


def bad():
    """(what is wrong, a mountain with that wrong)"""
    def but(what, **new):
        return what, {**good(), **new}
    item = good()["items"][0]
    yield from ((str(v), v) for v in (None, 5, "x", [], {}))
    yield but("format", format="x")
    yield but("version", version=2)
    yield but("extra field", script="os.exit()")
    yield but("no name", name=" ")
    yield but("long name", name="x" * 41)
    yield but("markup in the name", name="<b>hi</b>")
    yield but("quote in the name", name='a" .. os.exit() .. "')
    yield but("newline in the name", name="a\nb")
    yield but("creator a number", creator=7)
    yield but("credit empty", credit="")
    yield but("credit with markup", credit="<a>")
    yield but("credit too long", credit="x" * 81)
    yield but("event", type="event")
    yield but("level", level="../ML1")
    yield but("scores fall", proScores={"low": 3, "medium": 2, "high": 1})
    yield but("score missing", photoScores={"low": 3, "medium": 5})
    yield but("score text", proScores={"low": "1", "medium": 2, "high": 3})
    yield but("score broken", proScores={"low": 1.5, "medium": 2, "high": 3})
    yield but("score true", proScores={"low": True, "medium": 2, "high": 3})
    yield but("no items", items=[])
    yield but("items not a list", items={})
    yield but("too many", items=[item] * 301)
    for what, new in (("kind", {"kind": "bomb"}), ("kind name", {"kind": "constructor"}), ("no x", {"x": None}),
                      ("far away", {"x": 1e6}), ("extra", {"model": "x.pgf"}), ("too high", {"height": 13}),
                      ("rotation", {"rotation": "90"}), ("lift", {"lift": 11}), ("other's size", {"top": 5})):
        yield but("item " + what, items=[{**item, **new}])
    yield but("tabletop", items=[{"kind": "tabletop", "x": 0, "z": 0, "length": 10, "top": 8}])
    yield but("halfpipe", items=[{"kind": "halfpipe", "x": 0, "z": 0, "width": 8, "height": 6}])
    pipe = {"kind": "halfpipe", "x": 0, "z": 0}
    for what, points in (("no points", []), ("a point of one", [[5]]), ("text", [["a", 1]]), ("not a list", 5), ("a number", [5, 6]), ("too short", [[6, 0]]), ("too long", [[300, 0], [700, 0]]),
                         ("points too close", [[20, 0], [22, 0], [50, 0]]), ("a sharp turn", [[20, 0], [20, 20]]), ("back again", [[40, 0], [0, 1]]), ("41 points", [[5 * k, 0] for k in range(1, 42)])):
        yield but("pipe: " + what, items=[{**pipe, "points": points}])
    yield but("pipe with a length and a line", items=[{**pipe, "length": 60, "points": [[60, 0]]}])
    rail = {"kind": "rail", "x": 0, "z": 0}
    for what, points in (("no points", []), ("without a height", [[10, 0]]), ("text", [["a", 1, 1]]), ("not a list", 5), ("too high", [[10, 0, 11]]), ("too low", [[10, 0, 0]]), ("too long", [[151, 0, 1]]),
                         ("too short", [[1.5, 0, 0.8]]), ("too close", [[10, 0, 1], [10.5, 0, 1]]), ("a sharp turn", [[10, 0, 1], [12, 5, 1]]), ("a sharp drop", [[10, 0, 5], [12, 0, 1]]), ("41 points", [[2 * k, 0, 1] for k in range(1, 42)])):
        yield but("bent rail: " + what, items=[{**rail, "points": points}])
    yield but("bent rail with a length", items=[{**rail, "length": 10, "points": [[10, 0, 1]]}])
    yield but("bent rail with an end", items=[{**rail, "endHeight": 1, "points": [[10, 0, 1]]}])
    yield but("a line for a jump", items=[{**item, "points": [[60, 0]]}])


def main():
    items = []
    for kind, sizes in M.KINDS.items():
        base = {"kind": kind, "x": 12.5, "z": -40.25, "rotation": 37, "lift": 0.3}
        items += [{"kind": kind, "x": 0, "z": 0}, base, {**base, **{k: v[1] if k in M.WHOLE else v[2] * 1.2 for k, v in sizes.items() if k != "curve"},
                   **({"pitch": -7} if kind in M.TILTED else {})}]
    pipe = {"kind": "halfpipe", "x": 5, "z": 9, "rotation": -30, "width": 14, "height": 4, "points": [[40, 0], [80, 15], [130, -5]]}
    bent = {"kind": "rail", "x": 5, "z": 9, "rotation": 25, "height": 0.7, "points": [[4, 0.5, 0.8], [8, 2, 1.5], [11, 4, 0.6], [30, 12, 2]]}
    items += [bent, {**bent, "pitch": -5, "lift": 0.4, "points": [[12, 0, 0.5]]}]
    items += [pipe, {**pipe, "pitch": 4, "lift": 0.5, "points": [[12, 0]]}]
    jumps = [{"kind": k, "x": 0, "z": 0, "length": l, "height": h / 4, "pitch": p, **({"curve": c / 4} if k == "jump" else {"top": l / 3})}
             for k in ("jump", "tabletop") for l in (9, 15, 24) for h in range(2, 20, 2) for c in (0, 2, 4) for p in (0, 5)]
    items += jumps[::9]
    wrong = list(bad()) + list(bad_ground()) + [("a lift on a level", lift_on_a_level()), ("a lamp on a level", {**good(), "items": [{"kind": "lamp", "x": 90, "z": 90}]}), ("trees on a level", trees_on_a_level())]
    check_points = [[x * 7.3 + 1, z * 6.1 + 2] for x in range(54) for z in range(64)]
    levels = []
    for name in M.LEVELS + M.LATER:
        p = ROOT / "game" / "Levels" / name / (name + ".gfx")
        if p.exists():
            with zipfile.ZipFile(p) as z:
                t = M.Terrain(z.read(M.entry(z, name + ".pgf")))
            pts = [[t.box[0] + (t.box[3] - t.box[0]) * a / 20, t.box[2] + (t.box[5] - t.box[2]) * b / 20]
                   for a in range(1, 20) for b in range(1, 20)]
            levels.append((p, name, t, pts))
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "run.js").write_text(NODE, "utf-8")
        real = list(surveys(d))
        # The frame is given the wrong way round: the top of the run has to turn west.
        piece, spots = {"x": EAST + 350, "y": NORTH - 210, "turn": 95, "tilesX": 5, "tilesZ": 2, "step": 2.5}, [[EAST + 350 + a, NORTH - 210 + b] for a in range(-200, 201, 40) for b in range(-60, 61, 30)]
        (d / "job.json").write_text(json.dumps({
            "surveys": [files for _, files, _ in real], "piece": piece, "spots": spots,
            "verdicts": [good()] + [m for _, m in wrong] + [blank()], "shapes": items, "jumps": jumps, "ways": [[it, x] for it, x, _ in WAYS], "ground": ground(), "points": check_points, "trees": forest(), "badGroups": list(bad_groups()),
            "levels": [[str(p), n + ".pgf", pts] for p, n, _, pts in levels]}), "utf-8")
        subprocess.run(["node", str(d / "run.js"), str(HERE / "mountain.js"), str(d / "job.json"), str(d / "out.json")],
                       check=True)
        out = json.loads((d / "out.json").read_text("utf-8"))
    failed = []

    def check(ok, what):
        if not ok:
            failed.append(what)

    check({k: {a: list(b) for a, b in v.items()} for k, v in M.KINDS.items()} == out["kinds"], "the tables of sizes differ")
    check({k: list(v) for k, v in M.FOOT.items()} == out["foot"] and list(L.NIGHTS) == out["nights"], "the wheels or the nights differ")
    check([list(g) for g in M.GRADES] == out["grades"] and [M.grade(it) for it in jumps] == out["jumps"], "the grades of jumps differ")
    check(len(set(out["jumps"])) == 4 and all(a == b for a, b in out["graded"]), "a jump placed as one grade is another: %s" % out["graded"])
    for one in (pipe, {**pipe, "points": [[M.MAX_PIPE / 2, 0], [M.MAX_PIPE, 0]]}):
        check(M.problems({**good(), "items": [one]}) == [], "a good pipe is refused: %s" % M.problems({**good(), "items": [one]}))
    for it in items:                    # piled snow ends in the snow around, on every side
        s = M.Shapes(Slope())
        s.add(1, it)
        ends = {}
        for t, _, _ in s.piled:
            for a, b in zip(t, (*t[1:], t[0])):
                if a[::2] != b[::2]:
                    ends[tuple(sorted((a, b)))] = ends.get(tuple(sorted((a, b))), 0) + 1
        high = max([p[1] - Slope().height(p[0], p[2]) for edge, n in ends.items() if n == 1 for p in edge], default=0)
        check(high < 1e-6 or it["kind"] in ("jump", "tabletop", "quarter", "halfpipe"), "%s has an open edge %.2f m over the snow" % (it, high))
        if it["kind"] in ("jump", "tabletop", "quarter", "halfpipe"):       # these are of two pieces or three, which meet
            loose = [p for edge, n in ends.items() if n == 1 for p in edge]
            check(all(p[1] < Slope().height(p[0], p[2]) + 1e-6 or loose.count(p) >= 4 or it["kind"] == "halfpipe" for p in loose), "%s has an open edge" % it)
    check(M.problems(good()) == [] and out["verdicts"][0] == 0, "a good mountain is refused: %s" % M.problems(good()))
    for (what, m), js in zip(wrong, out["verdicts"][1:]):
        check(M.problems(m), "the tool accepts: " + what)
        check(js, "the page accepts: " + what)
    corners = 0
    for it, js in zip(items, out["shapes"]):
        s = M.Shapes(Slope())
        s.add(1, it)
        py = ([v for t, _, _ in s.show for p in t for v in p] + [v for t, n, _ in s.piled for p in (*t, *n) for v in p] + [v for t in s.ride for p in t for v in p]
              + [v for t, made in s.solid for v in [q for p in t for q in p] + [made]]
              + [v for r in s.rails for p in r for v in p]
              + [v for _, p, turn, k, nx, nz in s.objects for v in (*p, turn, k, nx, nz)]
              + [v for p, *of in s.lamps for v in (*p, *of)]
              + [v for line, kind in s.lifts for v in [q for p in line for q in p] + [kind]])
        corners += len(py) // 3
        check(len(py) == len(js) and all(abs(a - b) < 1e-6 for a, b in zip(py, js)), "the shapes differ: %s" % it)
    for (it, x, stops), i in zip(WAYS, out["stopped"]):
        check((i >= 0) == stops, "a rider at x = %g is %sstopped by %s" % (x, "" if i >= 0 else "not ", it))
    check(M.problems(blank()) == [] and out["verdicts"][-1] == 0, "a good blank mountain is refused: %s" % M.problems(blank()))
    for what, text, heights in (("read", ground(), out["read"]), ("written", out["ground"], out["written"])):
        slope = B.Slope(text)
        check(all(abs(slope.height(*p) - B.FLOOR - h) < 0.001 for p, h in zip(check_points, heights)), "the ground differs: " + what)
    check(out["changed"] <= B.UNIT * 0.51, "a ground loses %g m when it is saved" % out["changed"])
    for name, lo, hi, text in out["begins"]:
        s = B.Slope(text)
        check(lo > 1 and hi < 1300 and abs(s.hi - B.FLOOR - hi) < 0.02, "the first shape %s: %g to %g m" % (name, lo, hi))
    check({f: [[n, len(models)] for n, models in kinds] for f, kinds in T.FORESTS.items()} == out["forests"], "the tables of trees differ")
    check(set(out["skies"]) == set(B.LEVELS) == set(M.LEVELS) and all(f in T.FORESTS for _, f in out["skies"].values()), "the skies differ")
    records = [list(r) for r in T.RECORD.iter_unpack(B.forest(forest()))]
    check(records == out["wood"], "a forest is read differently")
    slope = B.Slope(ground())
    for (_, _, size, x, _, z), js in zip(T.places(forest(), B.forest(forest()), slope), out["woodAt"]):
        check(max(abs(x - js[0]), abs(z - js[1]), abs(size - js[2])) < 1e-6, "a tree stands elsewhere: %s" % js)
    check([list(r) for r in T.RECORD.iter_unpack(B.forest(out["planted"][1]))] == out["planted"][0], "a planted forest is written differently")
    n, least, gap = out["least"]
    check(n > 200 and least > 0.55 * gap, "%d trees planted, the nearest %g m apart" % (n, least))
    check(all(k < len(T.FORESTS[f]) for f, k in out["others"]), "another forest's kinds")
    check(all(off < 0.2 for _, off, _ in out["groups"]), "a group comes back differently: %s" % out["groups"])
    for (what, _, good_one), js in zip(real, out["surveys"]):
        if not good_one or isinstance(js, str):
            check(not good_one and isinstance(js, str) and "undefined" not in js, "measured heights, %s: %s" % (what, js if isinstance(js, str) else "taken"))
            continue
        off = max(abs(hill(*p) - y) for p, y in zip(spots, js["spots"]))
        check(off < (0.7 if what == "whole metres" else 0.12), "measured heights, %s: %.2f m off" % (what, off))
        check(js["turn"] == 275 and js["wrong"] == [] and js["credit"] == "© Kartverket", "measured heights, %s: %s" % (what, [js["turn"], js["wrong"], js["credit"]]))
        check(js["starts"][0]["x"] > 400 and js["starts"][1]["x"] < 120, "measured heights, %s: starts at %s" % (what, js["starts"]))
        if js["tops"]:
            near = [min(WOOD, key=lambda t: math.hypot(t[0] + 0.5 - e, t[1] - 0.5 - n)) for e, n, _ in js["trees"]]
            check(len(near) > 100 and all(math.hypot(t[0] + 0.5 - e, t[1] - 0.5 - n) < 1.1 and (abs(t[2] - y) < 0.6 or not 5 < t[2] < 33) for t, (e, n, y) in zip(near, js["trees"])), "measured heights, %s: the trees stand elsewhere" % what)
            check(abs(js["steep"][0] - 2) < 0.01 and js["steep"][1] < 0.1, "measured heights, %s: twice as steep is off, %s" % (what, js["steep"]))
            check(0.3 < js["groomed"] < 0.8, "measured heights, %s: %.2f groomed" % (what, js["groomed"]))
    check(all(out["badGroups"]), "the page takes a bad group: %s" % out["badGroups"])
    for (_, name, t, pts), (count, heights) in zip(levels, out["levels"]):
        check(count == len(t.tris), "%s: %d triangles here, %d on the page" % (name, len(t.tris), count))
        for p, js in zip(pts, heights):
            py = t.height(*p)
            check((py is None) == (js is None) and (py is None or abs(py - js) < 0.01), "%s: heights differ at %s" % (name, p))
    for f in sorted((ROOT / "content" / "mountains").glob("*.json")):       # the ones that ship
        try:
            check(f.stem == M.mountain_id(M.load(f)), "%s: the file has to be named %s.json" % (f.name, M.mountain_id(M.load(f))))
        except ValueError as e:
            check(False, "%s: %s" % (f.name, e))
    for f in failed[:20]:
        print("FAILED", f)
    print("%d bad mountains, %d shapes (%d corners), %d levels: %s"
          % (len(wrong), len(items), corners, len(levels), "%d failed" % len(failed) if failed else "all agree"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
