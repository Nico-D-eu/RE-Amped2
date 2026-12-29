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
  const MAX_ITEMS = 300, MAX_BYTES = 1024 * 1024, SUNK = 0.04, MAX_CORNERS = 65535;
  const SNOW = "Snow", WOOD = "Wood", METAL = "Metal", MARK = "Mark", EDGE = 0.25;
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
    snowman: { scale: [0.5, 5, 1] },
    lamp: { height: [3, 20, 8], reach: [5, 40, 18], colour: [1, 4, 1] },
  };
  const FOOT = { snowcat: [2.6, -2.6, 3.2], snowmobile: [1.6, -2.2, 5.4], bus: [2, -12, 0.4], helicopter: [1.6, -1.2, 3.4] };      // half the width, rear, front
  const BODY = { snowcat: [[-3.3, 1.2, 2.1, 0, 4.4], [1.2, 3.2, 2.1, 0, 2.6], [3.2, 5.6, 3.1, 0, 1.2]], snowmobile: [[-2.8, 0.6, 1, 0, 2.4], [0.6, 5.6, 1.6, 0, 3.2]],
    bus: [[-16.3, 3.9, 2.3, 0, 5.5]], helicopter: [[-2, 3.6, 1.3, 0, 2.9], [-6.6, -2, 0.35, 1.5, 2.8]] };       // rear, front, half the width, bottom, top
  const LIFE_SIZE = { snowmobile: 0.35 }, STEEPEST = 1.6;
  const TILTED = ["jump", "tabletop", "roller", "quarter", "halfpipe", "box", "rail", ...Object.keys(FOOT)];    // can have a pitch
  const OWN_GROUND = ["lift", "lamp"];
  const WHOLE = ["style", "colour"];           // a choice, not a size
  const MAX_LIFTS = 6, MAX_STARTS = 4, MAX_RUNS = 8, MAX_POINTS = 100, MAX_PHOTOS = 30;
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const size = (it, key) => has(it, key) ? it[key] : KINDS[it.kind][key][2];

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
      only(it, ["kind", "x", "z", "rotation", "lift", ...(TILTED.includes(it.kind) ? ["pitch"] : []), ...Object.keys(sizes)], what);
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
    constructor(snow) { this.snow = snow; this.solid = []; this.show = []; this.ride = []; this.rails = []; this.objects = []; this.lifts = []; this.lamps = []; }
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
    profile(at, ground, points, half, tile, lips = []) {
      const painted = lips.map(e => [e - EDGE, e]);
      for (const [p] of painted)
        for (let k = 0; k + 1 < points.length; k++) {
          const [s0, h0] = points[k], [s1, h1] = points[k + 1];
          if (s0 + 1e-6 < p && p < s1 - 1e-6) { points = [...points.slice(0, k + 1), [p, h0 + (h1 - h0) * (p - s0) / (s1 - s0)], ...points.slice(k + 1)]; break; }
        }
      const inner = lips.length ? half - EDGE : half, cols = Math.max(1, Math.ceil(inner * 2 / 6));
      let ts = Array.from({ length: cols + 1 }, (_, k) => -inner + 2 * inner * k / cols);
      if (lips.length) ts = [-half, ...ts, half];
      for (let i = 0; i + 1 < points.length; i++) {
        const [s0, h0] = points[i], [s1, h1] = points[i + 1];
        if (!(s1 > s0)) continue;
        const band = painted.some(([p, e]) => p - 1e-6 <= s0 && s1 <= e + 1e-6);
        for (let k = 0; k + 1 < ts.length; k++) {
          const edge = lips.length && (k === 0 || k === ts.length - 2);
          this.quad(at(s0, ts[k], h0), at(s1, ts[k], h1), at(s1, ts[k + 1], h1), at(s0, ts[k + 1], h0), band || edge ? MARK : tile, true);
        }
        for (const [t, out] of [[-half, this.left], [half, this.right]]) this.wall(ground(s0, t), ground(s1, t), at(s1, t, h1), at(s0, t, h0), tile, out);
      }
      for (const [[s, h], out] of [[points[0], this.back], [points[points.length - 1], this.ahead]])
        if (h > 0.05) for (let k = 0; k + 1 < ts.length; k++) this.wall(ground(s, ts[k]), ground(s, ts[k + 1]), at(s, ts[k + 1], h), at(s, ts[k], h), tile, out);
    }
    follow(at, bowl, length, rows) {
      let lift = [];
      for (let k = 0; k <= rows; k++) {
        let most = -1e9;
        for (const [t, h] of bowl) { const [x, y, z] = at(length * k / rows, t, h), g = this.snow.height(x, z); if (g !== null) most = Math.max(most, g - y); }
        lift.push(most > -1e9 ? most : 0);
      }
      for (let i = 0; i < 4; i++) lift = lift.map((v, k) => Math.max(v, (lift[Math.max(k - 1, 0)] + lift[Math.min(k + 1, rows)]) / 2));
      return lift;
    }
    add(n, it) {
      const [at, ground, length, half] = this.place(n, it), h = KINDS[it.kind].height ? size(it, "height") : 0, S13 = Math.sin(1.3), C13 = 1 - Math.cos(1.3);
      const steps = (c, f) => Array.from({ length: c + 1 }, (_, k) => f(k / c));
      if (it.kind === "jump") {
        const c = size(it, "curve");
        this.profile(at, ground, steps(8, u => [length * u, h * ((1 - c) * u + c * u * u)]), half, SNOW, [length]);
      } else if (it.kind === "tabletop") {
        const up = (length - size(it, "top")) / 2;
        const pts = steps(6, u => [up * u, h * (0.4 * u + 0.6 * u * u)]);
        for (const u of [1, 0.5, 0]) pts.push([length - up * u, h * u]);
        this.profile(at, ground, pts, half, SNOW, [up]);
      } else if (it.kind === "roller") {
        this.profile(at, ground, steps(12, u => [length * u, h * Math.sin(Math.PI * u) ** 2]), half, SNOW);
      } else if (it.kind === "quarter") {
        this.profile(at, ground, steps(10, u => [h * 1.3 * Math.sin(1.3 * u) / S13, h * (1 - Math.cos(1.3 * u)) / C13]), half, SNOW, [length]);
      } else if (it.kind === "box") {
        this.profile(at, ground, [[0, h], [length / 2, h], [length, h]], half, WOOD);
        for (const t of [-half, half]) this.rails.push([at(0, t, h), at(length, t, h)]);
      } else if (it.kind === "halfpipe") {
        const wall = Math.min(h * 1.2, half - 0.5);
        const cross = steps(8, u => [-half + wall * (1 - Math.sin(1.3 * (1 - u)) / S13), h * (1 - Math.cos(1.3 * (1 - u))) / C13]);
        cross.push(...cross.map(([t, y]) => [-t, y]).reverse());
        const rows = Math.max(1, Math.ceil(length / 5)), lift = this.follow(at, cross, length, rows);
        const pipe = (k, t, y) => at(length * k / rows, t, y + lift[k]);
        for (let k = 0; k < rows; k++) {
          const s0 = length * k / rows, s1 = length * (k + 1) / rows;
          for (let i = 0; i + 1 < cross.length; i++) {
            const [t0, h0] = cross[i], [t1, h1] = cross[i + 1];
            this.quad(pipe(k, t0, h0), pipe(k + 1, t0, h0), pipe(k + 1, t1, h1), pipe(k, t1, h1), i === 0 || i === cross.length - 2 ? MARK : SNOW, true);
          }
          for (const [t, out] of [[-half, this.left], [half, this.right]]) this.wall(ground(s0, t), ground(s1, t), pipe(k + 1, t, h), pipe(k, t, h), SNOW, out);
        }
        for (const [s, k, out] of [[0, 0, this.back], [length, rows, this.ahead]]) for (let i = 0; i + 1 < cross.length; i++) {
          const [t0, h0] = cross[i], [t1, h1] = cross[i + 1];
          this.wall(ground(s, t0), ground(s, t1), pipe(k, t1, h1), pipe(k, t0, h0), SNOW, out);
        }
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
        const wide = [2.6, 3.9, 6][size(it, "style") - 1], k = size(it, "scale");
        for (const t of [-1, 1]) { const g = ground(0, t * (wide / 2 + 0.06) * k); this.bar(g, [g[0], g[1] + 0.5 + 2.4 * k, g[2]], 0.05 * k, 0.05 * k, METAL); this.post(g, g[1] + 0.5 + 2.4 * k, 0.05 * k, SOUNDS[METAL]); }
        const g = ground(0, 0);
        this.block(this.level(g[0], g[1] + 0.5 + (it.lift || 0), g[2]), [-0.05, 0.05, -wide / 2 * k, wide / 2 * k, 0.8 * k, 2.4 * k], MESH);
        this.objects.push([it.kind, [g[0], g[1] + 0.5 + 1.6 * k + (it.lift || 0), g[2]], it.rotation || 0, k, 0, 0]);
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
  return { FORMAT, VERSION, LEVELS, LATER, RANKS, KINDS, TILTED, FOOT, OWN_GROUND, MAX_ITEMS, WHOLE, MAX_LIFTS, MAX_STARTS, MAX_RUNS, MAX_POINTS, MAX_PHOTOS, MAX_BYTES, MAX_CORNERS, problems, size, unzip, Terrain, readRails, Shapes, stopped };
})();
if (typeof module !== "undefined") module.exports = Mountain;
