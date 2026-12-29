/*
 * mountain.js - what a mountain is: its rules, the level's snow, the shapes.
 *
 * The same rules and shapes as tools/mods/mountain.py, which builds the mod
 * pack; tools/mountain-editor/test.py compares the two. Reads the player's
 * own level file in the browser and sends nothing anywhere.
 */
"use strict";
const Mountain = (() => {
  const G = typeof Ground !== "undefined" ? Ground : require("./ground.js");
  const T = typeof Trees !== "undefined" ? Trees : require("./trees.js");
  const FORMAT = "re-amped2-mountain", VERSION = 1;
  const LEVELS = ["ML1", "ML2", "LX1", "LX2", "BR2", "BR4", "BK1", "AU2", "HD2", "NZ1"];
  const LATER = ["BR1", "BR3", "BK2", "AU1", "HD1"];       // events and lessons: no pro and photo scores
  const RANKS = ["low", "medium", "high"];
  const MAX_ITEMS = 300, MAX_BYTES = 1024 * 1024, SUNK = 0.04, MAX_CORNERS = 65535, MAX_RIDE = 20000;
  const SNOW = "Snow", WOOD = "Wood", METAL = "Metal", MARK = "Mark", EDGE = 0.08;
  const BANNERS = [[2.6, 5], [3.9, 7], [6, 11]], CLOTH = ["ClothRed", "ClothBlue", "ClothGreen", "ClothYellow"];     // how wide a banner is, and in how many bands
  const WALLS = ["Timber", "Barn", "Tarred", "White"], EAVES = 0.6, RISE = 0.5, PORCH = 2;                             // of a cabin
  // smallest, largest, default
  const KINDS = {
    jump: { length: [3, 40, 12], width: [2, 40, 8], height: [0.5, 12, 3], curve: [0, 1, 0.5] },
    tabletop: { length: [8, 80, 30], width: [2, 40, 8], height: [0.5, 12, 3], top: [1, 60, 10] },
    roller: { length: [4, 60, 14], width: [2, 40, 10], height: [0.3, 6, 1.5] },
    quarter: { width: [4, 60, 14], height: [1, 8, 4] },
    halfpipe: { length: [10, 200, 60], width: [8, 40, 16], height: [1, 8, 4] },
    box: { length: [1, 60, 10], width: [0.5, 20, 1.5], height: [0.2, 6, 0.8] },
    rail: { length: [2, 80, 12], height: [0.2, 6, 0.8], endHeight: [0.2, 10, 0.8] },
    gate: { width: [4, 40, 12], height: [3, 10, 5] },
    fence: { length: [2, 200, 20], height: [0.5, 3, 1.2] },
    lift: { length: [60, 2500, 400], height: [6, 20, 9], style: [1, 2, 1] },
    banner: { style: [1, 3, 1], colour: [1, 4, 1], scale: [0.5, 4, 1.5] },
    snowcat: { scale: [0.5, 3, 1] },
    snowmobile: { scale: [0.5, 3, 1] },
    bus: { scale: [0.5, 3, 1] },
    helicopter: { scale: [0.5, 3, 1] },
    cabin: { length: [4, 30, 10], width: [3, 20, 7], height: [2.2, 12, 2.6], colour: [1, 4, 1] },
    lamp: { height: [3, 20, 8], reach: [5, 40, 18], colour: [1, 4, 1] },
  };
  const FOOT = { snowcat: [2.6, -2.6, 3.2], snowmobile: [1.6, -2.2, 5.4], bus: [2, -12, 0.4], helicopter: [1.6, -1.2, 3.4] };      // half the width, rear, front
  const BODY = { snowcat: [[-3.3, 1.2, 2.1, 0, 4.4], [1.2, 3.2, 2.1, 0, 2.6], [3.2, 5.6, 3.1, 0, 1.2]], snowmobile: [[-2.8, 0.6, 1, 0, 2.4], [0.6, 5.6, 1.6, 0, 3.2]],
    bus: [[-16.3, 3.9, 2.3, 0, 5.5]], helicopter: [[-2, 3.6, 1.3, 0, 2.9], [-6.6, -2, 0.35, 1.5, 2.8]] };       // rear, front, half the width, bottom, top
  const LIFE_SIZE = { snowmobile: 0.35 }, STEEPEST = 1.6;
  const TILTED = ["jump", "tabletop", "roller", "quarter", "halfpipe", "box", "rail", ...Object.keys(FOOT)];    // can have a pitch
  const OWN_GROUND = ["lift", "lamp"];
  const WHOLE = ["style", "colour"];           // a choice, not a size
  const MAX_LIFTS = 6, MAX_STARTS = 4, MAX_RUNS = 8, MAX_POINTS = 100, MAX_PHOTOS = 60;
  const MAX_BENDS = 40, MAX_PIPE = 600;       // points of a half-pipe's line, and its metres
  const MAX_RAIL = 150, SHARP = 45;           // metres of a bent rail, and the most it turns at a point, in degrees
  const DEEP = 0.08, LINE = 0.3, DECK = 1.5;  // the foot of piled snow under the snow around; a dyed line; behind a quarter-pipe
  // How hard a jump is, as on a trail sign: the steepest its lip may be, in
  // degrees over the slope, and the highest it may stand, in metres.
  const GRADES = [["Green", 14, 1.2], ["Blue", 22, 2.2], ["Red", 30, 3.6], ["Black", 90, 99]];
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const size = (it, key) => has(it, key) ? it[key] : KINDS[it.kind][key][2];

  function steepness(it) {              // the angle of a jump's lip over the slope, in degrees
    const h = size(it, "height"), rise = it.kind === "jump" ? h / size(it, "length") * (1 + size(it, "curve")) : 1.6 * h / ((size(it, "length") - size(it, "top")) / 2);
    return Math.atan(rise) * 180 / Math.PI + (it.pitch || 0);
  }
  function grade(it) { const a = Math.round(steepness(it) * 1e6) / 1e6, h = size(it, "height"); return GRADES.find(([, steep, high]) => a <= steep && h <= high)[0]; }
  // What a jump of each grade measures when it is placed as one.
  const GRADED = { jump: { Green: { length: 7, width: 8, height: 1.1, curve: 0.4 }, Blue: { length: 9, width: 8, height: 2, curve: 0.6 }, Red: { length: 10, width: 9, height: 3, curve: 0.7 }, Black: { length: 11, width: 10, height: 4.5, curve: 0.8 } },
    tabletop: { Green: { length: 19, width: 8, height: 1, top: 5 }, Blue: { length: 27, width: 9, height: 2, top: 9 }, Red: { length: 34, width: 10, height: 3.2, top: 14 }, Black: { length: 42, width: 12, height: 4.5, top: 20 } } };
  function lip(points, colour) {        // the dyed end of an outline
    const [[s0, h0], [s1, h1]] = points.slice(-2), s = Math.max(s0, s1 - LINE);
    return [s, h0 + (h1 - h0) * (s - s0) / (s1 - s0), s1, h1, colour];
  }
  const eased = t => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };
  // A half-pipe's middle on the level, about every 4 m, and the way to the
  // right of it at each.
  function pipeLine(it) {
    const r = (it.rotation || 0) * Math.PI / 180, fx = Math.sin(r), fz = Math.cos(r), rx = Math.cos(r), rz = -Math.sin(r);
    const line = G.curve([[0, 0], ...(it.points || [[size(it, "length"), 0]])]).map(([s, t]) => [it.x + s * fx + t * rx, it.z + s * fz + t * rz]);
    const rights = line.map((_, k) => { const a = line[Math.max(k - 1, 0)], b = line[Math.min(k + 1, line.length - 1)], d = Math.hypot(a[0] - b[0], a[1] - b[1]) || 1; return [(b[1] - a[1]) / d, 0, -(b[0] - a[0]) / d]; });
    return [line, rights];
  }
  function pipeProblems(it, what, out) {
    const [line, rights] = pipeLine(it), least = KINDS.halfpipe.length[0], far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
    const steps = it.points.map((p, k) => far(p, k ? it.points[k - 1] : [0, 0])), total = line.reduce((n, p, k) => k ? n + far(p, line[k - 1]) : 0, 0);
    if (Math.min(...steps) < 4) out.push(what + ": points of its line are closer than 4 m");
    else if (!(total >= least && total <= MAX_PIPE)) out.push(`${what}: its line has to be ${least} to ${MAX_PIPE} m long`);
    else for (let k = 0; k + 1 < line.length; k++) {
      const [ax, , az] = rights[k], [bx, , bz] = rights[k + 1], turn = Math.atan2(Math.abs(ax * bz - az * bx), ax * bx + az * bz);
      if (turn * (size(it, "width") / 2 + 2) > far(line[k], line[k + 1]) + 1e-6) { out.push(what + ": it turns too sharply for its width"); break; }
    }
  }

  function bendProblems(it, what, out) {
    const p = [[0, 0, size(it, "height")], ...it.points], steps = it.points.map((q, k) => q.map((v, i) => v - p[k][i])), long = steps.map(q => Math.hypot(...q)), least = KINDS.rail.length[0], total = long.reduce((a, b) => a + b, 0);
    if (Math.min(...steps.map(([a, b]) => Math.hypot(a, b))) < 1) out.push(what + ": points of its line are closer than 1 m");
    else if (!(total >= least && total <= MAX_RAIL)) out.push(`${what}: its line has to be ${least} to ${MAX_RAIL} m long`);
    else if (steps.some((a, k) => k + 1 < steps.length && a.reduce((n, v, i) => n + v * steps[k + 1][i], 0) < Math.cos(SHARP * Math.PI / 180) * long[k] * long[k + 1] - 1e-6)) out.push(`${what}: it turns more than ${SHARP} degrees at a point`);
  }

  // A rail of `long` metres in one of these shapes. fall: how far the slope
  // under it goes down a metre.
  const SHAPES = ["Straight", "Curve to the left", "Curve to the right", "S-bend", "Kink", "Rainbow"];
  function shaped(it, shape, long, fall = 0.35) {
    const h = size(it, "height"), at = (s, t, y) => [s, t, Math.min(KINDS.rail.endHeight[1], Math.max(0.2, y))].map(v => Number(v.toFixed(2)));
    delete it.points; delete it.length; delete it.endHeight;
    if (!shape) { it.length = Number(Math.min(80, Math.max(2, long)).toFixed(2)); return it; }
    const n = Math.min(MAX_BENDS, Math.max(shape === 3 ? 8 : 5, Math.ceil(long / 2.5))), along = f => Array.from({ length: n }, (_, k) => f((k + 1) / n));
    if (shape === 4) it.points = [at(long * 0.35, 0, h), at(long * 0.65, 0, h + long * 0.3 * Math.min(0.4, Math.max(0.1, fall))), at(long, 0, h)];       // down, flat, down
    else if (shape === 5) it.points = along(u => at(long * u, 0, h + long * 0.26 * u * (1 - u)));
    else {                              // a bend of 50 degrees, or one of 35 to each side
      let s = 0, t = 0, a = 0; const step = long / n;
      it.points = along(u => { a = shape === 3 ? 35 * Math.sin(2 * Math.PI * (u - 0.5 / n)) : (shape === 1 ? -50 : 50) * (u - 0.5 / n); s += step * Math.cos(a * Math.PI / 180); t += step * Math.sin(a * Math.PI / 180); return at(s, t, h); });
    }
    return it;
  }
  const shapeOf = it => !it.points ? 0 : it.points.length === 3 && !it.points.some(p => p[1]) ? 4 : !it.points.some(p => p[1]) ? 5 : it.points.some(p => p[1] > 0) && it.points[0][1] * it.points[it.points.length - 1][1] <= Math.abs(it.points[0][1]) * 0.5 ? 3 : it.points[0][1] < 0 ? 1 : 2;
  const railLong = it => it.points ? it.points.reduce((n, p, k) => n + Math.hypot(p[0] - (k ? it.points[k - 1][0] : 0), p[1] - (k ? it.points[k - 1][1] : 0)), 0) : size(it, "length");

  function problems(m, anywhere) {     // anywhere: a saved group, not on a mountain yet
    const out = [];
    const number = (v, lo, hi, what) => {
      if (typeof v !== "number" || !isFinite(v)) out.push(`${what} has to be a number`);
      else if (v < lo || v > hi) out.push(`${what} is ${v}, outside ${lo} to ${hi}`);
    };
    const text = (v, most, what) => {
      if (typeof v !== "string" || !v.trim()) out.push(`${what} is missing`);
      else if ([...v].length > most) out.push(`${what} is longer than ${most} characters`);
      else if (/[<>"\\`{}[\]\p{C}\p{Zl}\p{Zp}]/u.test(v)) out.push(`${what} has characters that aren't allowed`);
    };
    const only = (d, keys, what) => {
      for (const k of Object.keys(d).sort()) if (!keys.includes(k)) out.push(`${what} has an unknown field: ${k.slice(0, 40)}`);
    };
    const table = v => v !== null && typeof v === "object" && !Array.isArray(v);
    if (!table(m)) return ["not a mountain file"];
    if (m.format !== FORMAT) return [`not a mountain file ("format" is not "${FORMAT}")`];
    if (m.version !== VERSION) return [`made for version ${String(m.version).slice(0, 10)} of the format; this editor reads version ${VERSION}`];
    const own = has(m, "ground");       // a blank mountain, with a ground of its own
    only(m, ["format", "version", "name", "creator", "credit", "type", "level", "proScores", "photoScores", "items", ...(own ? ["ground", "trees", "starts", "finish", "runs", "photos"] : [])], "the mountain");
    text(m.name, 40, "the mountain name");
    text(m.creator, 40, "the creator");
    if (has(m, "credit")) text(m.credit, 80, "whose heights they are");       // of a real mountain, measured by others
    if (m.type === "event") out.push("events can't be built yet, only regular mountains");
    else if (m.type !== "regular") out.push('the type has to be "regular"');
    if (LATER.includes(m.level)) out.push(`${m.level} is a slope for events or lessons, which mountains can't use yet`);
    else if (!LEVELS.includes(m.level)) out.push("the level has to be one of " + LEVELS.join(", "));
    if (own) blankProblems(m, number, only, table, out);
    for (const [key, what] of [["proScores", "pro score"], ["photoScores", "photo score"]]) {
      const s = m[key];
      if (!table(s)) { out.push(`the ${what}s are missing`); continue; }
      only(s, RANKS, `the ${what}s`);
      const n = out.length;
      for (const r of RANKS) {
        number(s[r], 1, 10000000, `the ${r} ${what}`);
        if (typeof s[r] === "number" && !Number.isInteger(s[r])) out.push(`the ${r} ${what} has to be a whole number`);
      }
      if (out.length === n && !(s.low < s.medium && s.medium < s.high)) out.push(`the ${what}s have to rise from low to high`);
    }
    if (!Array.isArray(m.items) || !(m.items.length || own)) { out.push("nothing is placed on it"); return out; }
    if (m.items.length > MAX_ITEMS) { out.push(`${m.items.length} things are placed; the most is ${MAX_ITEMS}`); return out; }
    m.items.forEach((it, i) => {
      if (!table(it) || typeof it.kind !== "string" || !has(KINDS, it.kind)) { out.push(`item ${i + 1} is of an unknown kind`); return; }
      const what = `item ${i + 1} (${it.kind})`, sizes = KINDS[it.kind];
      only(it, ["kind", "x", "z", "rotation", "lift", ...(TILTED.includes(it.kind) ? ["pitch"] : []), ...(["halfpipe", "rail"].includes(it.kind) ? ["points"] : []), ...Object.keys(sizes)], what);
      number(it.x, -10000, 10000, what + ": x");
      number(it.z, -10000, 10000, what + ": z");
      number(has(it, "rotation") ? it.rotation : 0, -360, 360, what + ": rotation");
      number(has(it, "lift") ? it.lift : 0, -5, 10, what + ": lift");
      number(has(it, "pitch") ? it.pitch : 0, -30, 30, what + ": pitch");
      for (const k in sizes) if (has(it, k)) {
        number(it[k], sizes[k][0], sizes[k][1], `${what}: ${k}`);
        if (WHOLE.includes(k) && typeof it[k] === "number" && !Number.isInteger(it[k])) out.push(`${what}: ${k} has to be a whole number`);
      }
      if (it.kind === "tabletop" && size(it, "top") > size(it, "length") - 4) out.push(what + ": the top has to leave 4 m for the way up and down");
      if (it.kind === "halfpipe" && size(it, "width") < 2 * size(it, "height") + 1) out.push(what + ": too narrow for walls that high");
      if (it.kind === "halfpipe" && has(it, "points")) {
        const p = it.points;
        if (!Array.isArray(p) || !p.length || p.length > MAX_BENDS || !p.every(q => Array.isArray(q) && q.length === 2)) out.push(`${what}: its line has to be 1 to ${MAX_BENDS} points`);
        else {
          for (const v of p.flat()) number(v, -1000, 1000, what + ": a point of its line");
          if (has(it, "length")) out.push(what + ": it has a length and a line");
          if (!out.length) pipeProblems(it, what, out);
        }
      }
      if (it.kind === "rail" && has(it, "points")) {
        const p = it.points, [lo, hi] = sizes.endHeight;
        if (!Array.isArray(p) || !p.length || p.length > MAX_BENDS || !p.every(q => Array.isArray(q) && q.length === 3)) out.push(`${what}: its line has to be 1 to ${MAX_BENDS} points with a height`);
        else {
          for (const q of p) { for (const v of q.slice(0, 2)) number(v, -1000, 1000, what + ": a point of its line"); number(q[2], lo, hi, what + ": the height at a point"); }
          if (has(it, "length") || has(it, "endHeight")) out.push(what + ": it has a length or an end and a line");
          if (!out.length) bendProblems(it, what, out);
        }
      }
    });
    if (m.items.filter(it => table(it) && it.kind === "lift").length > MAX_LIFTS) out.push(`there are more than ${MAX_LIFTS} lifts`);
    for (const kind of OWN_GROUND) if (!own && !anywhere && m.items.some(it => table(it) && it.kind === kind)) out.push(`a ${kind} needs a mountain with its own ground`);      // they take the place of the level's own
    return out;
  }

  // The parts only a blank mountain has. Whether the ground itself can be
  // read, Ground.Land.read finds out.
  function blankProblems(m, number, only, table, out) {
    const g = m.ground;
    if (has(m, "trees")) T.problems(m.trees, only, table, out);
    if (!table(g)) { out.push("the ground is missing"); return; }
    only(g, ["tilesX", "tilesZ", "step", "heights", "surfaces"], "the ground");
    let fine = true;
    for (const k of ["tilesX", "tilesZ"]) if (!Number.isInteger(g[k]) || g[k] < G.TILES[0] || g[k] > G.TILES[1]) { out.push(`the ground's ${k} has to be a whole number from ${G.TILES[0]} to ${G.TILES[1]}`); fine = false; }
    if (fine && g.tilesX * g.tilesZ > G.MAX_TILES) { out.push(`the ground has ${g.tilesX * g.tilesZ} tiles; the most is ${G.MAX_TILES}`); fine = false; }
    if (typeof g.step !== "number" || !(g.step >= G.STEP[0] && g.step <= G.STEP[1])) { out.push(`the ground's step has to be from ${G.STEP[0]} to ${G.STEP[1]}`); fine = false; }
    for (const k of ["heights", "surfaces"]) if (typeof g[k] !== "string") { out.push(`the ground's ${k} are missing`); fine = false; }
      else if (!/^[A-Za-z0-9+/]+={0,2}$/.test(g[k])) { out.push("the ground can't be read"); fine = false; }
    if (!fine) return;
    const wide = g.tilesX * G.TILE * g.step, long = g.tilesZ * G.TILE * g.step;
    const spot = (p, what) => { number(p.x, G.EDGE, wide - G.EDGE, what + ": x"); number(p.z, G.EDGE, long - G.EDGE, what + ": z"); };
    const some = (key, least, most, what) => {
      const v = has(m, key) ? m[key] : [];
      if (!Array.isArray(v) || v.length < least || v.length > most) { out.push(`there have to be ${least} to ${most} ${what}`); return []; }
      return v;
    };
    some("starts", 1, MAX_STARTS, "start points").forEach((s, i) => {
      if (!table(s)) { out.push(`start ${i + 1} is not a start point`); return; }
      only(s, ["x", "z", "rotation"], `start ${i + 1}`); spot(s, `start ${i + 1}`);
      number(has(s, "rotation") ? s.rotation : 0, -360, 360, `start ${i + 1}: rotation`);
    });
    const f = m.finish;
    if (!table(f)) out.push("the finish is missing");
    else {
      only(f, ["x", "z", "rotation", "width", "length"], "the finish"); spot(f, "the finish");
      number(has(f, "rotation") ? f.rotation : 0, -360, 360, "the finish: rotation");
      number(has(f, "width") ? f.width : 60, 10, 400, "the finish: width");
      number(has(f, "length") ? f.length : 40, 10, 400, "the finish: length");
    }
    some("runs", 0, MAX_RUNS, "lines").forEach((line, i) => {
      if (!Array.isArray(line) || line.length < 2 || line.length > MAX_POINTS) { out.push(`line ${i + 1} has to have 2 to ${MAX_POINTS} points`); return; }
      for (const p of line) {
        if (!Array.isArray(p) || p.length !== 2) { out.push(`line ${i + 1} has a broken point`); break; }
        spot({ x: p[0], z: p[1] }, `line ${i + 1}`);
      }
    });
    some("photos", 0, MAX_PHOTOS, "photographers").forEach((p, i) => {
      if (!table(p)) { out.push(`photographer ${i + 1} is not a place`); return; }
      only(p, ["x", "z"], `photographer ${i + 1}`); spot(p, `photographer ${i + 1}`);
    });
  }

  // ---- the level's own file (a ZIP) ----
  async function unzip(buffer, wanted) {
    const d = new DataView(buffer), bytes = new Uint8Array(buffer);
    let e = buffer.byteLength - 22;
    while (e >= 0 && d.getUint32(e, true) !== 0x06054b50) e--;
    if (e < 0) throw new Error("this isn't a level file");
    let at = d.getUint32(e + 16, true);
    for (let n = d.getUint16(e + 10, true); n > 0; n--) {
      if (d.getUint32(at, true) !== 0x02014b50) break;
      const method = d.getUint16(at + 10, true), packed = d.getUint32(at + 20, true), nameLen = d.getUint16(at + 28, true);
      const name = String.fromCharCode(...bytes.subarray(at + 46, at + 46 + nameLen));
      if (name.toLowerCase() === wanted.toLowerCase()) {
        const local = d.getUint32(at + 42, true);
        const from = local + 30 + d.getUint16(local + 26, true) + d.getUint16(local + 28, true);
        const body = bytes.subarray(from, from + packed);
        if (method === 0) return body.slice().buffer;
        if (method !== 8) throw new Error("the level file is packed in a way this page doesn't know");
        return new Response(new Blob([body]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer();
      }
      at += 46 + nameLen + d.getUint16(at + 30, true) + d.getUint16(at + 32, true);
    }
    throw new Error(`there is no ${wanted} in this file`);
  }

  class Terrain {
    // docs/mountains.md, "A level's terrain in <L>.pgf".
    constructor(buffer) {
      const all = new DataView(buffer), M = 0x0FFF0001;
      if (all.getUint32(4, true) !== M || all.getUint32(28, true) !== M) throw new Error("not a level model");
      const g = new DataView(buffer, 32 + 20 * all.getUint32(20, true) + all.getUint32(16, true));
      const u32 = o => g.getUint32(o, true), u16 = o => g.getUint16(o, true), f32 = o => g.getFloat32(o, true);
      const next = o => { while (u32(o) !== M) o += 4; return o; };
      const head = next(4), vb = u32(head + 4), ib = u32(head + 8), verts = next(head + 4) + 4;
      let n = 0;
      const vh = verts + vb;
      while (u32(vh + 12 * n) === 0x00800001) n++;
      const idx = vh + 12 * n, ih = idx + ib, block = ih + 12 * n + 4;
      let cell = -1;
      for (let o = block + 24; o + 80 < g.byteLength; o += 2)
        if (u32(o) === 0 && u32(o + 4) === 28 && u32(o + 72) === 1 && u32(o + 76) === 28) { cell = o - 24; break; }
      if (cell < 0) throw new Error("no terrain found in the level model");
      const ground = [], things = [];
      for (; cell + 72 <= g.byteLength; cell += 72) {
        const v = u32(cell + 24), stride = u32(cell + 28), type = u16(cell + 42), i = u32(cell + 44);
        if (v >= n || stride < 24 || stride > 40 || (type !== 5 && type !== 6)) break;
        if (type !== 6 || i >= n) continue;
        const from = u32(ih + 12 * i + 4), to = i + 1 < n ? u32(ih + 12 * i + 16) : ib;
        const base = verts + u32(vh + 12 * v + 4), out = stride === 28 && u32(cell + 52) & 1 ? ground : things;
        let left = u16(cell + 40);
        for (let k = from; k + 6 <= to && left; k += 2) {
          const a = u16(idx + k), b = u16(idx + k + 2), c = u16(idx + k + 4);
          if (a === b || b === c || a === c) continue;
          for (const q of [a, b, c]) out.push(f32(base + stride * q), f32(base + stride * q + 4), f32(base + stride * q + 8));
          left--;
        }
      }
      this.tris = new Float32Array(ground);
      this.things = new Float32Array(things);
      this.lo = [1e9, 1e9, 1e9]; this.hi = [-1e9, -1e9, -1e9];
      for (let i = 0; i < this.tris.length; i++) {
        const k = i % 3, v = this.tris[i];
        if (v < this.lo[k]) this.lo[k] = v;
        if (v > this.hi[k]) this.hi[k] = v;
      }
      const C = this.cell = 8, w = this.w = Math.ceil((this.hi[0] - this.lo[0]) / C) + 1;
      this.grid = new Map();
      for (let t = 0; t < this.tris.length; t += 9) {
        const p = this.tris, x = [p[t], p[t + 3], p[t + 6]], z = [p[t + 2], p[t + 5], p[t + 8]];
        const x0 = Math.floor((Math.min(...x) - this.lo[0]) / C), x1 = Math.floor((Math.max(...x) - this.lo[0]) / C);
        const z0 = Math.floor((Math.min(...z) - this.lo[2]) / C), z1 = Math.floor((Math.max(...z) - this.lo[2]) / C);
        for (let cz = z0; cz <= z1; cz++) for (let cx = x0; cx <= x1; cx++) {
          const key = cz * w + cx, l = this.grid.get(key);
          if (l) l.push(t); else this.grid.set(key, [t]);
        }
      }
    }
    height(x, z) {
      const cx = Math.floor((x - this.lo[0]) / this.cell), cz = Math.floor((z - this.lo[2]) / this.cell);
      if (cx < 0 || cx >= this.w || cz < 0) return null;
      const p = this.tris;
      let best = null;
      for (const t of this.grid.get(cz * this.w + cx) || []) {
        const ux = p[t + 3] - p[t], uz = p[t + 5] - p[t + 2], vx = p[t + 6] - p[t], vz = p[t + 8] - p[t + 2];
        const d = ux * vz - uz * vx;
        if (Math.abs(d) < 1e-9) continue;
        const px = x - p[t], pz = z - p[t + 2], a = (px * vz - pz * vx) / d, b = (ux * pz - uz * px) / d;
        if (a < -1e-5 || b < -1e-5 || a + b > 1.00002) continue;
        const y = p[t + 1] + a * (p[t + 4] - p[t + 1]) + b * (p[t + 7] - p[t + 1]);
        if (best === null || y > best) best = y;
      }
      return best;
    }
    downhill(x, z) {        // degrees, clockwise from +z
      const h = (a, b) => this.height(x + a, z + b), e = 4;
      const a = h(-e, 0), b = h(e, 0), c = h(0, -e), d = h(0, e);
      if (a === null || b === null || c === null || d === null) return 0;
      return Math.round(Math.atan2(a - b, c - d) * 180 / Math.PI);
    }
  }

  function readRails(buffer) {
    const d = new DataView(buffer), out = [];
    if (d.getUint32(0, true) !== 1 || d.getUint32(8, true) !== buffer.byteLength) return out;
    for (let i = 0; i < d.getUint32(4, true); i++) {
      const o = 12 + 36 * i, n = d.getUint32(o + 20, true), at = 12 + d.getUint32(o + 24, true), line = [];
      for (let k = 0; k < n; k++) line.push([0, 4, 8].map(q => d.getFloat32(at + 12 * k + q, true)));
      out.push(line);
    }
    return out;
  }

  // ---- the shapes: as in mountain.py ----
  // What a rider hears when they run into it, by the game's numbers; 0: the game has a shape of its own for it.
  const SOUNDS = { [SNOW]: 403, [WOOD]: 200, [METAL]: 207, [MARK]: 403 }, MESH = 206, OWN = 0;
  const STEP = 1;                       // metres above the snow: a rider gets on what is lower
  const BALL = 0.8, MIDDLE = 1;         // the rider, for what stops them: a ball this wide, its middle this far over the snow

  // The first of `solid` that a rider whose board follows `points` runs into: the point's place in the list, or -1.
  function stopped(solid, points) {
    const less = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    const all = solid.map(([t]) => {
      const u = less(t[1], t[0]), v = less(t[2], t[0]), n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = Math.hypot(...n) || 1;
      return [t, n.map(q => q / l), ...[0, 2].flatMap(k => [Math.min(t[0][k], t[1][k], t[2][k]) - BALL, Math.max(t[0][k], t[1][k], t[2][k]) + BALL])];
    });
    const near = (p, a, b) => { const e = less(b, a), w = less(p, a), s = Math.max(0, Math.min(1, dot(w, e) / (dot(e, e) || 1))); return Math.hypot(w[0] - s * e[0], w[1] - s * e[1], w[2] - s * e[2]); };
    for (let i = 0; i + 1 < points.length; i++) {
      const p = [points[i][0], points[i][1] + MIDDLE, points[i][2]], d = less(points[i + 1], points[i]);
      for (const [t, n, x0, x1, z0, z1] of all) {
        if (p[0] < x0 || p[0] > x1 || p[2] < z0 || p[2] > z1 || dot(d, n) >= 0) continue;       // or on the way out of it
        const off = dot(less(p, t[0]), n);
        if (off < 0 || off > BALL) continue;
        const f = p.map((q, k) => q - n[k] * off), inside = [0, 1, 2].every(k => { const e = less(t[(k + 1) % 3], t[k]), w = less(f, t[k]); return (e[1] * w[2] - e[2] * w[1]) * n[0] + (e[2] * w[0] - e[0] * w[2]) * n[1] + (e[0] * w[1] - e[1] * w[0]) * n[2] >= 0; });
        if (inside || [0, 1, 2].some(k => near(p, t[k], t[(k + 1) % 3]) < BALL)) return i;
      }
    }
    return -1;
  }

  class Shapes {
    constructor(snow) { this.snow = snow; this.solid = []; this.show = []; this.piled = []; this.ride = []; this.rails = []; this.objects = []; this.lifts = []; this.lamps = []; }
    quad(a, b, c, d, tile, ride, out = [0, 1, 0], solid = null) {
      for (let t of [[a, b, c], [a, c, d]]) {
        const u = [0, 1, 2].map(k => t[1][k] - t[0][k]), v = [0, 1, 2].map(k => t[2][k] - t[0][k]);
        const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
        if (n[0] * out[0] + n[1] * out[1] + n[2] * out[2] < 0) t = [t[0], t[2], t[1]];
        if (tile) this.show.push([t, tile]);
        if (ride) this.ride.push(t);
        if (solid !== null) this.solid.push([t, solid]);
      }
    }
    wall(a, b, c, d, tile, out) {       // a side of something to ride: it stops a rider where it is higher than they step
      this.quad(a, b, c, d, tile, false, out, Math.max(c[1] - b[1], d[1] - a[1]) - 0.5 > STEP ? SOUNDS[tile] : null);
    }
    block(at, [s0, s1, t0, t1, h0, h1], made) {      // what stops a rider: a box in the frame of at(s, t, h)
      const o = at(0, 0, 0), [ahead, right, up] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(p => at(...p).map((v, k) => v - o[k])), less = v => v.map(q => -q);
      for (const [[p, q], [u, v], out] of [[[s0, t0], [s1, t0], less(right)], [[s0, t1], [s1, t1], right], [[s0, t0], [s0, t1], less(ahead)], [[s1, t0], [s1, t1], ahead]])
        this.quad(at(p, q, h0), at(u, v, h0), at(u, v, h1), at(p, q, h1), null, false, out, made);
      this.quad(at(s0, t0, h1), at(s1, t0, h1), at(s1, t1, h1), at(s0, t1, h1), null, false, up, made);
    }
    level(x, y, z) { const [fx, , fz] = this.ahead, [rx, , rz] = this.right; return (s, t, h) => [x + s * fx + t * rx, y + h, z + s * fz + t * rz]; }
    post(foot, top, wide, made) { this.block(this.level(...foot), [-wide, wide, -wide, wide, 0, top - foot[1]], made); }
    place(n, it) {
      const r = (it.rotation || 0) * Math.PI / 180, k = KINDS[it.kind];
      const fx = Math.sin(r), fz = Math.cos(r), rx = Math.cos(r), rz = -Math.sin(r);
      this.ahead = [fx, 0, fz]; this.right = [rx, 0, rz]; this.back = [-fx, 0, -fz]; this.left = [-rx, 0, -rz];
      const length = k.length ? size(it, "length") : it.kind === "quarter" ? size(it, "height") * 1.3 : 0.5, half = k.width ? size(it, "width") / 2 : 0.1;
      const pt = (s, t) => [it.x + s * fx + t * rx, it.z + s * fz + t * rz];
      const at0 = (s, t) => {
        const h = this.snow.height(...pt(s, t));
        if (h === null) throw new Error(`item ${n} (${it.kind}) stands outside the slope`);
        return h;
      };
      for (const s of [0, length / 2, length]) for (const t of [-half, 0, half]) at0(s, t);
      const along = (at0(length, 0) - at0(0, 0)) / length + Math.tan((it.pitch || 0) * Math.PI / 180);
      const across = (at0(0, half) - at0(0, -half) + at0(length, half) - at0(length, -half)) / (4 * half);
      const base = at0(0, 0) - SUNK + (it.lift || 0);
      const at = (s, t, h) => { const [x, z] = pt(s, t); return [x, base + along * s + across * t + h, z]; };
      const ground = (s, t) => { const [x, z] = pt(s, t), h = this.snow.height(x, z); return [x, (h === null ? base : h) - 0.5, z]; };
      return [at, ground, length, half];
    }
    slab(at, ground, length, half, h) {         // a box: planks between two steel edges
      const ts = [-half, EDGE - half, half - EDGE, half];
      for (let i = 0; i < 2; i++) {
        const s0 = length * i / 2, s1 = length * (i + 1) / 2;
        for (let k = 0; k < 3; k++) this.quad(at(s0, ts[k], h), at(s1, ts[k], h), at(s1, ts[k + 1], h), at(s0, ts[k + 1], h), k === 1 ? WOOD : METAL, true);
        for (const [t, out] of [[-half, this.left], [half, this.right]]) this.wall(ground(s0, t), ground(s1, t), at(s1, t, h), at(s0, t, h), WOOD, out);
      }
      for (const [s, out] of [[0, this.back], [length, this.ahead]]) this.wall(ground(s, -half), ground(s, half), at(s, half, h), at(s, -half, h), WOOD, out);
    }
    // Snow that is piled up: it slopes down to the snow around on every side,
    // and is drawn as a part of the slope.
    high(x, z, y) { const h = this.snow.height(x, z); return h === null ? y : h; }
    down(p, out, times, least = 0.5) {  // how far from p the snow around is met, on a slope that falls a metre in `times`
      let d = least;
      for (let i = 0; i < 8; i++) d = Math.min(40, Math.max(least, times * (p[1] - this.high(p[0] + out[0] * d, p[2] + out[2] * d, p[1]))));
      return d;
    }
    bank(p, out) {                      // down the side of a pile from its edge, rounded at the top and at the foot
      const d = this.down(p, out, 1.4), foot = this.high(p[0] + out[0] * d, p[2] + out[2] * d, p[1]) - DEEP;
      return [0.3, 0.65, 1].map(q => [p[0] + out[0] * d * q, p[1] + (foot - p[1]) * q * q * (3 - 2 * q), p[2] + out[2] * d * q]);
    }
    foot(row, out, times = 2) {         // where a pile that ends at `row` meets the snow, towards `out`
      const d = Math.max(...row.map(p => this.down(p, out, times)));
      return row.map(p => { const x = p[0] + out[0] * d, z = p[2] + out[2] * d; return [x, this.high(x, z, p[1]) - DEEP, z]; });
    }
    pile(rows, rights) {                // rows of points from left to right, with banks on both sides
      this.sheet(rows.map((row, k) => { const [rx, , rz] = rights[k]; return [...this.bank(row[0], [-rx, 0, -rz]).reverse(), ...row, ...this.bank(row[row.length - 1], [rx, 0, rz])]; }));
    }
    sheet(grid) {                       // a smooth surface through rows of points, to ride and to see
      const wide = grid[0].length, flat = grid.flat(), sums = flat.map(() => [0, 0, 0]), tris = [];
      for (let i = 0; i + 1 < grid.length; i++) for (let k = 0; k + 1 < wide; k++) {
        const a = i * wide + k, b = a + wide, c = b + 1, d = a + 1;
        for (let t of [[a, b, c], [a, c, d]]) {
          const [p, q, r] = t.map(v => flat[v]), u = [0, 1, 2].map(j => q[j] - p[j]), v = [0, 1, 2].map(j => r[j] - p[j]);
          let n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
          if (n[0] * n[0] + n[1] * n[1] + n[2] * n[2] < 1e-10) continue;
          if (n[1] < 0) { t = [t[0], t[2], t[1]]; n = n.map(w => -w); }
          for (const w of t) for (let j = 0; j < 3; j++) sums[w][j] += n[j];
          tris.push(t);
        }
      }
      const normals = sums.map((n, q) => {              // what lies in the snow is lit as the snow there is
        const [x, y, z] = flat[q], h = this.snow.height(x, z);
        if (h !== null && y < h - DEEP / 2) n = [this.high(x - 1, z, y) - this.high(x + 1, z, y), 2, this.high(x, z - 1, y) - this.high(x, z + 1, y)];
        const l = Math.hypot(...n) || 1; return n.map(v => v / l);
      });
      for (const t of tris) { const tri = t.map(q => flat[q]); this.piled.push([tri, t.map(q => normals[q])]); this.ride.push(tri); }
    }
    dye(a, b, c, d, colour) { this.quad(...[a, b, c, d].map(([x, y, z]) => [x, y + 0.03, z]), colour); }       // a line sprayed on the snow
    across(half) { const cols = Math.max(2, Math.ceil(half / 3)); return Array.from({ length: cols + 1 }, (_, k) => -half + 2 * half * k / cols); }
    heap(at, half, parts, dyed = [], ends = [true, true]) {      // a pile with one outline, `parts` of [s, h] that meet in an edge
      const ts = this.across(half);
      parts.forEach((part, n) => {
        const rows = part.map(([s, h]) => ts.map(t => at(s, t, h)));
        if (n === 0 && ends[0]) rows.unshift(this.foot(rows[0], this.back));
        if (n === parts.length - 1 && ends[1]) rows.push(this.foot(rows[rows.length - 1], this.ahead));
        this.pile(rows, rows.map(() => this.right));
      });
      for (const [s0, h0, s1, h1, colour] of dyed) for (let k = 0; k + 1 < ts.length; k++) this.dye(at(s0, ts[k], h0), at(s1, ts[k], h1), at(s1, ts[k + 1], h1), at(s0, ts[k + 1], h0), colour);
    }
    behind(at, half, s, h) {            // the steep back of a jump, from its lip down to the snow
      const lip = this.across(half).map(t => at(s, t, h)), end = this.foot(lip, this.ahead, 1);
      const rows = [0, 0.3, 0.65, 1].map(q => lip.map((p, i) => p.map((a, j) => a + (end[i][j] - a) * (j === 1 ? 1 - (1 - q) ** 2 : q))));
      this.pile(rows, rows.map(() => this.right));
    }
    // A half-pipe along a line. Its walls rise out of the snow at the start and
    // go down in it at the end.
    // A rail through points, straight between them, at a height over the snow
    // at each, on a post where the last is 4 m behind.
    bent(n, it) {
      const r = (it.rotation || 0) * Math.PI / 180, fx = Math.sin(r), fz = Math.cos(r), rx = Math.cos(r), rz = -Math.sin(r), rise = Math.tan((it.pitch || 0) * Math.PI / 180), top = [], foot = [];
      this.angle = r;
      for (const [s, t, h] of [[0, 0, size(it, "height")], ...it.points]) {
        const x = it.x + s * fx + t * rx, z = it.z + s * fz + t * rz, y = this.snow.height(x, z);
        if (y === null) throw new Error(`item ${n} (rail) stands outside the slope`);
        top.push([x, y - SUNK + (it.lift || 0) + h + rise * s, z]); foot.push([x, y - 0.5, z]);
      }
      this.rails.push(top);
      const rights = top.map((_, k) => { const a = top[Math.max(k - 1, 0)], b = top[Math.min(k + 1, top.length - 1)], d = Math.hypot(b[0] - a[0], b[2] - a[2]) || 1; return [(b[2] - a[2]) / d, 0, -(b[0] - a[0]) / d]; });
      const off = (k, p, q) => [top[k][0] + p * 0.06 * rights[k][0], top[k][1] + q, top[k][2] + p * 0.06 * rights[k][2]];
      for (let k = 0; k + 1 < top.length; k++) {
        const side = rights[k];
        for (const [[p, q], [u, v], out] of [[[-1, 0], [1, 0], [0, 1, 0]], [[1, 0], [1, -0.12], side], [[1, -0.12], [-1, -0.12], [0, -1, 0]], [[-1, -0.12], [-1, 0], side.map(w => -w)]])
          this.quad(off(k, p, q), off(k + 1, p, q), off(k + 1, u, v), off(k, u, v), METAL, false, out);
      }
      let since = 1e9;
      top.forEach((a, k) => {
        if (k) since += Math.hypot(a[0] - top[k - 1][0], a[2] - top[k - 1][2]);
        if (since < 4 && k < top.length - 1) return;
        since = 0;
        const g = foot[k], wx = 0.06 * rights[k][0], wz = 0.06 * rights[k][2];
        for (const [nx, nz] of [[wx, wz], [wz, -wx], [-wx, -wz], [-wz, wx]]) {
          const x0 = nx - nz, x1 = nx + nz, z0 = nz + nx, z1 = nz - nx;
          this.wall([g[0] + x0, g[1], g[2] + z0], [g[0] + x1, g[1], g[2] + z1], [a[0] + x1, a[1] - 0.1, a[2] + z1], [a[0] + x0, a[1] - 0.1, a[2] + z0], METAL, [nx, 0, nz]);
        }
      });
    }
    pipe(n, it) {
      const h = size(it, "height"), half = size(it, "width") / 2, [line, rights] = pipeLine(it), count = line.length, S13 = Math.sin(1.3), C13 = 1 - Math.cos(1.3);
      const fars = [0]; for (let k = 1; k < count; k++) fars.push(fars[k - 1] + Math.hypot(line[k][0] - line[k - 1][0], line[k][1] - line[k - 1][1]));
      if (line.some(([x, z]) => this.snow.height(x, z) === null)) throw new Error(`item ${n} (halfpipe) stands outside the slope`);
      const smooth = v => v.map((q, k) => (v[Math.max(k - 1, 0)] + 2 * q + v[Math.min(k + 1, count - 1)]) / 4), rise = Math.tan((it.pitch || 0) * Math.PI / 180), total = fars[count - 1];
      let base = line.map(([x, z], k) => this.snow.height(x, z) - SUNK + (it.lift || 0) + rise * fars[k]);
      let tilt = line.map(([x, z], k) => { const y = this.snow.height(x, z), [rx, , rz] = rights[k]; return (this.high(x + rx * half, z + rz * half, y) - this.high(x - rx * half, z - rz * half, y)) / (2 * half); });
      for (let i = 0; i < 3; i++) { base = smooth(base); tilt = smooth(tilt); }
      const wall = Math.min(h * 1.2, half - 0.5), ramp = Math.min(2.5 * h + 2, total * 0.4);
      const bowl = [6, 5, 4, 3, 2, 1, 0].map(k => [-half + wall * (1 - Math.sin(1.3 * k / 6) / S13), (1 - Math.cos(1.3 * k / 6)) / C13]);
      bowl.push(...bowl.map(([t, y]) => [-t, y]).reverse());
      let rows = line.map(([x, z], k) => { const [rx, , rz] = rights[k], tall = h * Math.min(eased(fars[k] / ramp), eased((total - fars[k]) / ramp)); return bowl.map(([t, u]) => [x + rx * t, base[k] + tilt[k] * t + tall * u, z + rz * t]); });
      let lift = rows.map(row => Math.max(0, ...row.map(p => this.high(p[0], p[2], -1e9) - SUNK - p[1])));
      for (let i = 0; i < 4; i++) lift = lift.map((v, k) => Math.max(v, (lift[Math.max(k - 1, 0)] + lift[Math.min(k + 1, count - 1)]) / 2));      // no steps in it, and never under the snow
      rows = rows.map((row, k) => row.map(([x, y, z]) => [x, y + lift[k], z]));
      const [first, last] = [rights[0], rights[count - 1]].map(r => [r[2], 0, -r[0]]);       // against the ride
      rows = [this.foot(rows[0], first), ...rows, this.foot(rows[rows.length - 1], last.map(v => -v))];
      const ways = [rights[0], ...rights, rights[count - 1]];
      this.sheet(rows);
      for (const side of [0, bowl.length - 1]) {
        this.sheet(rows.map((row, k) => { const [rx, , rz] = ways[k], out = side ? [rx, 0, rz] : [-rx, 0, -rz]; return [row[side], ...this.bank(row[side], out)]; }));
        for (let k = 1; k + 2 < rows.length; k++) {
          const p = rows[k][side], q = rows[k + 1][side], w = side ? 0.25 : -0.25, [ax, , az] = ways[k], [bx, , bz] = ways[k + 1];
          this.dye(p, q, [q[0] + bx * w, q[1], q[2] + bz * w], [p[0] + ax * w, p[1], p[2] + az * w], "Blue");
        }
      }
    }
    add(n, it) {
      if (it.kind === "halfpipe") { this.pipe(n, it); return; }
      if (it.kind === "rail" && it.points) { this.bent(n, it); return; }
      const [at, ground, length, half] = this.place(n, it), h = KINDS[it.kind].height ? size(it, "height") : 0, S13 = Math.sin(1.3), C13 = 1 - Math.cos(1.3);
      const steps = (c, f) => Array.from({ length: c + 1 }, (_, k) => f(k / c));
      if (it.kind === "jump") {
        const c = size(it, "curve"), pts = steps(6, u => [length * u, h * ((1 - c) * u + c * u * u)]);
        this.heap(at, half, [pts], [lip(pts, grade(it))], [true, false]);
        this.behind(at, half, length, h);
      } else if (it.kind === "tabletop") {
        const up = (length - size(it, "top")) / 2, pts = steps(5, u => [up * u, h * (0.4 * u + 0.6 * u * u)]);
        const deck = [[1, 1], [0.85, 0.9], [0.5, 0.5], [0.15, 0.1], [0, 0]].map(([u, v]) => [length - up * u, h * v]);
        this.heap(at, half, [pts, [[up, h], ...deck]], [lip(pts, grade(it)), [length - up - LINE, h, length - up, h, "Blue"]]);
      } else if (it.kind === "roller") {
        this.heap(at, half, [steps(10, u => [length * u, h * Math.sin(Math.PI * u) ** 2])]);
      } else if (it.kind === "quarter") {
        this.heap(at, half, [steps(8, u => [h * 1.3 * Math.sin(1.3 * u) / S13, h * (1 - Math.cos(1.3 * u)) / C13]), [[length, h], [length + DECK, h]]], [[length, h, length + LINE, h, "Blue"]], [true, false]);
        this.behind(at, half, length + DECK, h);
      } else if (it.kind === "box") {
        this.slab(at, ground, length, half, h);
        for (const t of [-half, half]) this.rails.push([at(0, t, h), at(length, t, h)]);
      } else if (it.kind === "rail") {
        const e = has(it, "endHeight") ? it.endHeight : h, c = Math.max(1, Math.ceil(length / 6));
        const top = steps(c, u => at(length * u, 0, h + (e - h) * u)), r = (it.rotation || 0) * Math.PI / 180;
        this.rails.push(top);
        const wx = 0.06 * Math.cos(r), wz = -0.06 * Math.sin(r), off = (a, p, q) => [a[0] + p * wx, a[1] + q, a[2] + p * wz];
        const faces = [[[-1, 0], [1, 0], [0, 1, 0]], [[1, 0], [1, -0.12], this.right], [[1, -0.12], [-1, -0.12], [0, -1, 0]], [[-1, -0.12], [-1, 0], this.left]];
        for (let i = 0; i < c; i++) for (const [[p, q], [u, v], out] of faces)
          this.quad(off(top[i], p, q), off(top[i + 1], p, q), off(top[i + 1], u, v), off(top[i], u, v), METAL, false, out);
        for (let k = 0; k <= c; k++) {
          const a = top[k], g = ground(length * k / c, 0);
          for (const [nx, nz] of [[wx, wz], [wz, -wx], [-wx, -wz], [-wz, wx]]) {
            const x0 = nx - nz, x1 = nx + nz, z0 = nz + nx, z1 = nz - nx;
            this.wall([g[0] + x0, g[1], g[2] + z0], [g[0] + x1, g[1], g[2] + z1], [a[0] + x1, a[1] - 0.1, a[2] + z1], [a[0] + x0, a[1] - 0.1, a[2] + z0], METAL, [nx, 0, nz]);
          }
        }
      } else if (it.kind === "gate") {
        const a = ground(0, -half), b = ground(0, half), y = Math.max(a[1], b[1]) + 0.5 + h;
        for (const g of [a, b]) { this.bar(g, [g[0], g[1] + 0.5 + h, g[2]], 0.2, 0.2, METAL); this.post(g, g[1] + 0.5 + h, 0.2, SOUNDS[METAL]); }
        this.bar([a[0], y, a[2]], [b[0], y, b[2]], 0.12, 0.5, MARK);
        this.block(this.level(it.x, y, it.z), [-0.12, 0.12, -half, half, -0.5, 0.5], SOUNDS[METAL]);
      } else if (it.kind === "fence") {
        const c = Math.max(1, Math.ceil(length / 4));
        let last = null;
        for (let k = 0; k <= c; k++) {
          const g = ground(length * k / c, 0), mid = [g[0], g[1] + 0.5 + h * 0.6, g[2]];
          this.bar(g, [g[0], g[1] + 0.5 + h, g[2]], 0.04, 0.04, METAL);
          if (last) {
            this.bar(last, mid, 0.01, h * 0.35, MARK);
            const foot = ground(length * (k - 1) / c, 0), high = 0.5 + h;
            for (const out of [this.left, this.right]) this.quad(foot, g, [g[0], g[1] + high, g[2]], [foot[0], foot[1] + high, foot[2]], null, false, out, MESH);
          }
          last = mid;
        }
      } else if (it.kind === "lift") this.lift(it, ground, length, h);
      else if (it.kind === "banner") {
        const [wide, bands] = BANNERS[size(it, "style") - 1], k = size(it, "scale"), feet = [-1, 1].map(t => ground(0, t * (wide / 2 + 0.06) * k));
        for (const g of feet) { this.bar(g, [g[0], g[1] + 0.5 + 2.4 * k, g[2]], 0.05 * k, 0.05 * k, METAL); this.post(g, g[1] + 0.5 + 2.4 * k, 0.05 * k, SOUNDS[METAL]); }
        const cloth = (t, y) => { const q = t / (wide + 0.12) + 0.5, p = feet[0].map((a, i) => a + (feet[1][i] - a) * q); return [p[0], p[1] + 0.5 + y * k + (it.lift || 0), p[2]]; };      // it hangs from post to post
        const edge = (n, y) => cloth(-wide / 2 + wide * n / bands + (y === 1.6 && n > 0 && n < bands ? 0.3 : 0), y);
        for (const out of [this.ahead, this.back]) {
          for (let n = 0; n < bands; n++) for (const [low, high] of [[0.8, 1.6], [1.6, 2.4]])        // arrows, one in the colour, one white
            this.quad(edge(n, low), edge(n + 1, low), edge(n + 1, high), edge(n, high), n % 2 ? "White" : CLOTH[size(it, "colour") - 1], false, out);
          this.quad(cloth(-wide / 2, 0.8), cloth(wide / 2, 0.8), cloth(wide / 2, 2.4), cloth(-wide / 2, 2.4), null, false, out, MESH);
        }
      } else if (it.kind === "cabin") {
        this.cabin(it, ground, length, half, h);
      } else if (it.kind === "lamp") {     // a post, and an arm forward with the light at its end
        const g = ground(0, 0), y = g[1] + 0.5 + h + (it.lift || 0), out = 0.15 * h, end = [g[0] + this.ahead[0] * out, y, g[2] + this.ahead[2] * out];
        this.bar(g, [g[0], y, g[2]], 0.09, 0.09, METAL);
        this.post(g, y, 0.09, SOUNDS[METAL]);
        this.bar([g[0], y, g[2]], end, 0.06, 0.06, METAL);
        this.bar([end[0], y - 0.2, end[2]], [end[0], y + 0.1, end[2]], 0.3, 0.3, METAL);
        this.lamps.push([[end[0], y - 0.25, end[2]], size(it, "reach"), h, size(it, "colour")]);
      } else {
        const g = ground(0, 0), k = size(it, "scale") * (LIFE_SIZE[it.kind] || 1), [y0, nx, nz] = FOOT[it.kind] ? this.stand(it, g[1] + 0.5, k) : [g[1] + 0.5, 0, 0], y = y0 + (it.lift || 0);
        this.objects.push([it.kind, [g[0], y, g[2]], it.rotation || 0, k, nx, nz]);
        if (!BODY[it.kind]) { this.post([g[0], y - 0.5, g[2]], y + 1.8 * k, 0.5 * k, SOUNDS[SNOW]); return; }
        const up = [nx, Math.sqrt(1 - nx * nx - nz * nz), nz];
        const lean = v => { const d = v[0] * nx + v[2] * nz; return [v[0] - nx * d / (1 + up[1]), -d, v[2] - nz * d / (1 + up[1])]; };      // turned as src/mountain.c does
        const ahead = lean(this.ahead), right = lean(this.right), at = (s, t, h) => [g[0], y, g[2]].map((o, i) => o + k * (s * ahead[i] + t * right[i] + h * up[i]));
        for (const [rear, front, wide, low, high] of BODY[it.kind]) this.block(at, [rear, front, -wide, wide, low || -0.5 / k, high], k === 1 ? OWN : SOUNDS[METAL]);
      }
    }
    stand(it, below, k) {               // a vehicle on its four wheels: its height, and x and z of the way up for it
      const [fx, , fz] = this.ahead, [rx, , rz] = this.right, [w, rear, front] = FOOT[it.kind].map(v => v * k), mid = (rear + front) / 2, l = (front - rear) / 2;
      const snow = (s, t) => this.snow.height(it.x + s * fx + t * rx, it.z + s * fz + t * rz) ?? below;
      const a = snow(front, w), b = snow(front, -w), c = snow(rear, w), d = snow(rear, -w);
      let rise = (a + b - c - d) / (4 * l) + Math.tan((it.pitch || 0) * Math.PI / 180), side = (a + c - b - d) / (4 * w);
      const less = Math.min(1, STEEPEST / Math.max(1e-9, Math.hypot(rise, side))); rise *= less; side *= less;
      const n = Math.sqrt(1 + rise * rise + side * side);
      return [Math.max(snow(mid, 0), (a + b + c + d) / 4) - rise * mid, -(rise * fx + side * rx) / n, -(rise * fz + side * rz) / n];
    }
    bar(a, b, wide, high, tile) {       // a straight bar with a rectangle for its section
      const n = Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), d = a.map((p, i) => (b[i] - p) / n), flat = Math.hypot(d[0], d[2]);
      const side = flat > 1e-6 ? [d[2] / flat, 0, -d[0] / flat] : this.right, up = flat > 1e-6 ? [-d[1] * d[0] / flat, flat, -d[1] * d[2] / flat] : this.ahead;
      const at = (p, u, v) => p.map((q, k) => q + side[k] * u * wide + up[k] * v * high), less = v => v.map(q => -q);
      for (const [[u0, v0], [u1, v1], out] of [[[-1, 1], [1, 1], up], [[1, 1], [1, -1], side], [[1, -1], [-1, -1], less(up)], [[-1, -1], [-1, 1], less(side)]])
        this.quad(at(a, u0, v0), at(b, u0, v0), at(b, u1, v1), at(a, u1, v1), tile, false, out);
      for (const [p, out] of [[a, less(d)], [b, d]]) this.quad(at(p, -1, -1), at(p, 1, -1), at(p, 1, 1), at(p, -1, 1), tile, false, out);
    }
    crate(at, [s0, s1, t0, t1, h0, h1], tile) {     // a closed box, as `block`, to be seen
      const p = (s, t, y) => at(s ? s1 : s0, t ? t1 : t0, y ? h1 : h0);
      for (const [a, b, c, d, out] of [[p(0, 0, 0), p(1, 0, 0), p(1, 0, 1), p(0, 0, 1), this.left], [p(0, 1, 0), p(1, 1, 0), p(1, 1, 1), p(0, 1, 1), this.right],
        [p(0, 0, 0), p(0, 1, 0), p(0, 1, 1), p(0, 0, 1), this.back], [p(1, 0, 0), p(1, 1, 0), p(1, 1, 1), p(1, 0, 1), this.ahead],
        [p(0, 0, 1), p(1, 0, 1), p(1, 1, 1), p(0, 1, 1), [0, 1, 0]], [p(0, 0, 0), p(1, 0, 0), p(1, 1, 0), p(0, 1, 0), [0, -1, 0]]]) this.quad(a, b, c, d, tile, false, out);
    }
    roof(at, length, half, h, over, low, high, tile, solid = null) {      // a layer of a roof, `over` past the walls
      const w = half + over, up = [0, 1, 0], down = [0, -1, 0], p = (s, t, y) => at(s ? length + over : -over, t * w, h + RISE * (half - Math.abs(t) * w) + y);
      for (const [t, out] of [[-1, this.left], [1, this.right]]) {
        this.quad(p(0, t, high), p(1, t, high), p(1, 0, high), p(0, 0, high), tile, false, up, solid);
        this.quad(p(0, t, low), p(1, t, low), p(1, 0, low), p(0, 0, low), tile, false, down, solid);
        this.quad(p(0, t, low), p(1, t, low), p(1, t, high), p(0, t, high), tile, false, out, solid);
        for (const s of [0, 1]) this.quad(p(s, t, low), p(s, 0, low), p(s, 0, high), p(s, t, high), tile, false, s ? this.ahead : this.back, solid);
      }
    }
    cabin(it, ground, length, half, h) {        // stone down into the slope, walls, windows, a door and a terrace at the end it looks to, snow on its roof
      const snow = [0, 1, 2].flatMap(s => [-1, 0, 1].map(t => ground(length * s / 2, half * t)[1] + 0.5)), floor = Math.max(...snow) + 0.15 + (it.lift || 0);
      const low = Math.min(...snow, ...[-1, 0, 1].map(t => ground(length + PORCH, half * t)[1] + 0.5)) - 0.6 - floor, at = this.level(it.x, floor, it.z);
      const walls = WALLS[size(it, "colour") - 1], top = h + RISE * half;
      for (const [[s0, t0], [s1, t1], out] of [[[0, -half], [length, -half], this.left], [[0, half], [length, half], this.right], [[0, -half], [0, half], this.back], [[length, -half], [length, half], this.ahead]]) {
        this.quad(at(s0, t0, low), at(s1, t1, low), at(s1, t1, 0), at(s0, t0, 0), "Stone", false, out);
        this.quad(at(s0, t0, 0), at(s1, t1, 0), at(s1, t1, h), at(s0, t0, h), walls, false, out);
      }
      for (const [s, out] of [[0, this.back], [length, this.ahead]]) for (const t of [-half, half]) this.quad(at(s, t, h), at(s, 0, h), at(s, 0, top), at(s, t, h), walls, false, out);
      for (const t of [-half, half]) this.quad(at(0, t, h), at(length, t, h), at(length, 0, top), at(0, 0, top), walls, false, [0, 1, 0]);
      this.roof(at, length, half, h, EAVES, 0, 0.18, "Tarred");
      this.roof(at, length, half, h, EAVES - 0.06, 0.18, 0.5, "Roof");
      this.roof(at, length, half, h, EAVES, 0, 0.5, null, SOUNDS[SNOW]);
      this.crate(at, [length * 0.3 - 0.4, length * 0.3 + 0.4, half * 0.4 - 0.4, half * 0.4 + 0.4, h, top + 0.9], "Stone");
      this.crate(at, [length + 0.01, length + PORCH, -half, half, low, -0.06], WOOD);
      this.block(at, [0, length, -half, half, low, h], SOUNDS[WOOD]);
      this.block(at, [length, length + PORCH, -half, half, low, -0.06], SOUNDS[WOOD]);
      const floors = Math.max(1, Math.floor(h / 2.5)), each = h / floors, tall = Math.min(1.3, each - 1.2), wide = 0.55;
      const pane = (s, t, y, side) => {         // side: across the end walls, or along the others
        for (const [more, out, tile] of [[0.12, 0.05, "White"], [0, 0.09, "Glass"]]) {
          const a = wide + more, b = [y - more, y + tall + more];
          this.crate(at, side ? [s - out, s + out, t - a, t + a, ...b] : [s - a, s + a, t - out, t + out, ...b], tile);
        }
      };
      for (let f = 0; f < floors; f++) {
        const y = f * each + 0.9;
        let n = Math.max(1, Math.floor(length / 2.6));
        for (let j = 0; j < n; j++) for (const t of [-half, half]) pane(length * (j + 0.5) / n, t, y, false);
        n = Math.max(1, Math.floor(half / 1.3));
        for (let j = 0; j < n; j++) { const t = half * (2 * (j + 0.5) / n - 1); pane(0, t, y, true); if (f || Math.abs(t) > 1.25) pane(length, t, y, true); }
      }
      this.crate(at, [length - 0.05, length + 0.06, -0.55, 0.55, 0, 2.05], WOOD);
    }
    lift(it, ground, length, h) {       // masts, a cable each way, a station at both ends; the chairs follow the line
      const n = Math.max(1, Math.ceil(length / 60)), side = 3, snow = s => ground(s, 0)[1] + 0.5;
      const tops = Array.from({ length: n + 1 }, (_, k) => snow(length * k / n) + (k > 0 && k < n ? h : 5.5));
      for (let i = 0; i < 12; i++) for (let k = 0; k < n; k++) for (let q = 1; q < 10; q++) {
        const need = snow(length * (k + q / 10) / n) + 5.5 - (tops[k] + (tops[k + 1] - tops[k]) * q / 10);
        if (need > 0) { if (k || n === 1) tops[k] += need; if (k + 1 < n || n === 1) tops[k + 1] += need; }
      }
      const at = (s, t, y) => { const p = ground(s, t); return [p[0], y, p[2]]; };
      tops.forEach((y, k) => {
        const s = length * k / n, low = ground(s, 0);
        this.bar(low, [low[0], y + 0.4, low[2]], 0.3, 0.3, METAL);
        this.post(low, y + 0.4, 0.3, SOUNDS[METAL]);
        if (k > 0 && k < n) this.bar(at(s, -side - 0.4, y + 0.3), at(s, side + 0.4, y + 0.3), 0.15, 0.15, METAL);
        else this.bar(at(s, -side - 1, y + 1.2), at(s, side + 1, y + 1.2), side + 1, 0.5, MARK);
      });
      for (const t of [-side, side]) for (let k = 0; k < n; k++) this.bar(at(length * k / n, t, tops[k]), at(length * (k + 1) / n, t, tops[k + 1]), 0.03, 0.03, METAL);
      const turn = (s, y, way) => [1, 2, 3, 4, 5, 6, 7].map(k => at(s + way * side * Math.sin(Math.PI * k / 8), way * side * Math.cos(Math.PI * k / 8), y));
      this.lifts.push([[...tops.map((y, k) => at(length * k / n, side, y)), ...turn(length, tops[n], 1),
        ...tops.map((_, k) => at(length * (n - k) / n, -side, tops[n - k])), ...turn(0, tops[0], -1)], size(it, "style")]);
    }
  }
  return { SHAPES, shaped, shapeOf, railLong, FORMAT, VERSION, LEVELS, LATER, RANKS, KINDS, TILTED, FOOT, OWN_GROUND, MAX_ITEMS, WHOLE, MAX_LIFTS, MAX_STARTS, MAX_RUNS, MAX_POINTS, MAX_PHOTOS, MAX_BYTES, MAX_CORNERS, MAX_RIDE, MAX_BENDS, MAX_PIPE, GRADES, GRADED, steepness, grade, pipeLine, problems, size, unzip, Terrain, readRails, Shapes, stopped };
})();
if (typeof module !== "undefined") module.exports = Mountain;
