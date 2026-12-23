"""Do the editor's page and the build tool agree?

    python tools/mountain-editor/test.py

mountain.js draws and checks a mountain; tools/mods/mountain.py checks and
builds it. This gives both the same mountains, good and bad ones, and
compares the verdicts and every corner of every shape. It needs Node.js and
no game files; the levels in game/Levels are compared too if they are there.
"""
import json
import math
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools" / "mods"))
import blank as B  # noqa: E402
import ground as G  # noqa: E402
import lamps as L  # noqa: E402
import mountain as M  # noqa: E402
import trees as T  # noqa: E402

# Straight down at x, with one thing at (100, 100): does it stop the rider?
WAYS = [(it, x, stops) for it, x, stops in (
    ({"kind": "lamp"}, 100, True), ({"kind": "lamp"}, 102, False),
    ({"kind": "gate", "width": 12}, 100, False), ({"kind": "gate", "width": 12}, 106, True),
    ({"kind": "fence", "rotation": 90}, 110, True), ({"kind": "fence", "rotation": 90}, 97, False),
    ({"kind": "banner"}, 100, True), ({"kind": "snowman"}, 100, True), ({"kind": "lift", "length": 100}, 100, True),
    ({"kind": "bus", "rotation": 90}, 90, True), ({"kind": "bus", "rotation": 90, "scale": 0.5}, 110, False),
    ({"kind": "snowmobile"}, 100, True), ({"kind": "snowcat", "scale": 2, "rotation": 180}, 100, True), ({"kind": "helicopter"}, 100, True),
    ({"kind": "box"}, 100, False), ({"kind": "box", "height": 2}, 100, True),
    ({"kind": "rail"}, 100, False), ({"kind": "rail", "height": 2, "endHeight": 2}, 100, True),
    ({"kind": "jump", "rotation": 90, "curve": 0, "length": 20}, 118, True), ({"kind": "jump", "rotation": 90, "curve": 0, "length": 20}, 102, False),
    ({"kind": "jump", "rotation": 180}, 100, True), ({"kind": "quarter", "rotation": 180}, 100, True),
    ({"kind": "halfpipe"}, 100, False), ({"kind": "halfpipe"}, 107.5, True), ({"kind": "halfpipe", "rotation": 90}, 130, True))]

NODE = r"""
const fs = require("fs"), M = require(process.argv[2]), job = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const [G, T, R] = ["ground.js", "trees.js", "groups.js"].map(f => require(require("path").join(require("path").dirname(process.argv[2]), f)));
const flat = s => [...s.show.flatMap(([t]) => t.flat()), ...s.ride.flat(2), ...s.solid.flatMap(([t, made]) => [...t.flat(), made]), ...s.rails.flat(2),
  ...s.objects.flatMap(([, p, turn, k, nx, nz]) => [...p, turn, k, nx, nz]), ...s.lamps.flatMap(([p, ...of]) => [...p, ...of]), ...s.lifts.flatMap(([l, kind]) => [...l.flat(), kind])];
const readable = async m => { if (!m || !m.ground || M.problems(m).length) return 1; try { await G.Land.read(m.ground); if (m.trees) await T.read(m.trees); return 0; } catch { return 1; } };
const slope = { height: (x, z) => 100 - 0.3 * z + 0.1 * x + 2 * Math.sin(x / 20) * Math.cos(z / 30) };
(async () => {
  const out = { verdicts: job.verdicts.map(m => M.problems(m).length), shapes: [], levels: [], kinds: M.KINDS, foot: M.FOOT, nights: T.NIGHTS };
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


def main():
    items = []
    for kind, sizes in M.KINDS.items():
        base = {"kind": kind, "x": 12.5, "z": -40.25, "rotation": 37, "lift": 0.3}
        items += [{"kind": kind, "x": 0, "z": 0}, base, {**base, **{k: v[1] if k in M.WHOLE else v[2] * 1.2 for k, v in sizes.items() if k != "curve"},
                   **({"pitch": -7} if kind in M.TILTED else {})}]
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
        (d / "job.json").write_text(json.dumps({
            "verdicts": [good()] + [m for _, m in wrong] + [blank()], "shapes": items, "ways": [[it, x] for it, x, _ in WAYS], "ground": ground(), "points": check_points, "trees": forest(), "badGroups": list(bad_groups()),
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
    check(M.problems(good()) == [] and out["verdicts"][0] == 0, "a good mountain is refused: %s" % M.problems(good()))
    for (what, m), js in zip(wrong, out["verdicts"][1:]):
        check(M.problems(m), "the tool accepts: " + what)
        check(js, "the page accepts: " + what)
    corners = 0
    for it, js in zip(items, out["shapes"]):
        s = M.Shapes(Slope())
        s.add(1, it)
        py = ([v for t, _, _ in s.show for p in t for v in p] + [v for t in s.ride for p in t for v in p]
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
