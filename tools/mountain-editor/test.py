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
import mountain as M  # noqa: E402

NODE = r"""
const fs = require("fs"), M = require(process.argv[2]), job = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const flat = s => [...s.show.flatMap(([t]) => t.flat()), ...s.ride.flat(2), ...s.rails.flat(2)];
const slope = { height: (x, z) => 100 - 0.3 * z + 0.1 * x + 2 * Math.sin(x / 20) * Math.cos(z / 30) };
(async () => {
  const out = { verdicts: job.verdicts.map(m => M.problems(m).length), shapes: [], levels: [], kinds: M.KINDS };
  for (const it of job.shapes) { const s = new M.Shapes(slope); s.add(1, it); out.shapes.push(flat(s)); }
  for (const [file, name, points] of job.levels) {
    const b = fs.readFileSync(file), t = new M.Terrain(await M.unzip(b.buffer.slice(b.byteOffset, b.byteOffset + b.length), name));
    out.levels.push([t.tris.length / 9, points.map(p => t.height(...p))]);
  }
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
        items += [{"kind": kind, "x": 0, "z": 0}, base, {**base, **{k: v[2] * 1.2 for k, v in sizes.items() if k != "curve"}}]
    wrong = list(bad())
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
            "verdicts": [good()] + [m for _, m in wrong], "shapes": items,
            "levels": [[str(p), n + ".pgf", pts] for p, n, _, pts in levels]}), "utf-8")
        subprocess.run(["node", str(d / "run.js"), str(HERE / "mountain.js"), str(d / "job.json"), str(d / "out.json")],
                       check=True)
        out = json.loads((d / "out.json").read_text("utf-8"))
    failed = []

    def check(ok, what):
        if not ok:
            failed.append(what)

    check({k: {a: list(b) for a, b in v.items()} for k, v in M.KINDS.items()} == out["kinds"], "the tables of sizes differ")
    check(M.problems(good()) == [] and out["verdicts"][0] == 0, "a good mountain is refused: %s" % M.problems(good()))
    for (what, m), js in zip(wrong, out["verdicts"][1:]):
        check(M.problems(m), "the tool accepts: " + what)
        check(js, "the page accepts: " + what)
    corners = 0
    for it, js in zip(items, out["shapes"]):
        s = M.Shapes(Slope())
        s.add(1, it)
        py = ([v for t, _, _ in s.show for p in t for v in p] + [v for t in s.ride for p in t for v in p]
              + [v for r in s.rails for p in r for v in p])
        corners += len(py) // 3
        check(len(py) == len(js) and all(abs(a - b) < 1e-6 for a, b in zip(py, js)), "the shapes differ: %s" % it)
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
