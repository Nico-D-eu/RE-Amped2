/*
 * trees.js - the trees on a blank mountain: which forests there are, the
 * brush that plants them, and their text in the file.
 *
 * tools/mods/trees.py puts the real trees there, from the player's own game;
 * the page draws simple ones of about their size. tools/mountain-editor/
 * test.py compares the two.
 */
"use strict";
const Trees = (() => {
  const G = typeof Ground !== "undefined" ? Ground : require("./ground.js");
  const MAX = 5000, RECORD = 6, SIZE = [0.5, 1.5];
  // Per forest, a level's: name, how many models, then for the drawing here:
  // shape, height, half the width, colour.
  const FORESTS = {
    ML1: [["Firs", 4, "fir", 34, 4.2, [0.17, 0.33, 0.22]], ["Snowy firs", 5, "fir", 32, 4.3, [0.62, 0.73, 0.74]], ["Birches", 5, "round", 28, 3.8, [0.60, 0.56, 0.48]], ["Bushes", 2, "bush", 5, 4.9, [0.45, 0.46, 0.38]]],
    LX1: [["Snowy firs", 4, "fir", 41, 5.1, [0.58, 0.69, 0.71]], ["Young firs", 3, "fir", 27, 3.8, [0.20, 0.36, 0.25]], ["Bare trees", 2, "round", 21, 5.3, [0.48, 0.42, 0.36]], ["Bent firs", 2, "fir", 23, 8, [0.24, 0.38, 0.28]]],
    BR2: [["Spruces", 7, "fir", 42, 5.2, [0.16, 0.31, 0.20]], ["Pines", 5, "round", 37, 7.5, [0.24, 0.38, 0.20]], ["Bare oaks", 2, "round", 30, 7.8, [0.50, 0.44, 0.36]], ["Bushes", 2, "bush", 5, 3.9, [0.35, 0.40, 0.25]]],
    BK1: [["Pines", 6, "fir", 35, 5, [0.18, 0.32, 0.20]], ["Snowy firs", 4, "fir", 40, 4.6, [0.62, 0.72, 0.72]], ["Young firs", 2, "fir", 23, 2.6, [0.22, 0.38, 0.26]], ["Bare trees", 2, "round", 21, 5.2, [0.48, 0.42, 0.36]]],
    AU2: [["Gum trees", 5, "round", 46, 8.2, [0.36, 0.44, 0.32]], ["Bushes", 5, "round", 17, 6.5, [0.42, 0.48, 0.34]]],
    HD2: [["Firs", 4, "fir", 22, 3.8, [0.18, 0.33, 0.23]], ["Young firs", 3, "fir", 10, 2.4, [0.24, 0.40, 0.28]]],
  };
  // The skies, with the forest that grows under each.
  const NIGHTS = ["ML2", "AU2"];        // where lamps shine
  const SKIES = {
    NZ1: ["New Zealand", "ML1"], ML1: ["Millicent 1", "ML1"], ML2: ["Millicent 2", "ML1"], LX1: ["Laax 1", "LX1"], LX2: ["Laax 2", "LX1"],
    BR2: ["Bear Mountain 2", "BR2"], BR4: ["Bear Mountain 4", "BR2"], BK1: ["Breckenridge 1", "BK1"], AU2: ["Mt. Buller 2", "AU2"], HD2: ["Mt. Hood 2", "HD2"],
  };
  const MIX = [5, 4, 2, 0.6];           // how many of each kind among mixed trees

  // A tree is [kind, size, x, z] as in the file: size 0 to 255, x and z 0 to
  // 65535 over the ground. A wood is { forest, list }, never changed in place,
  // so that a step of undo only has to keep the old one.
  const at = (land, t) => [t[2] / 65535 * land.wide, t[3] / 65535 * land.long];
  const size = t => SIZE[0] + t[1] / 255 * (SIZE[1] - SIZE[0]);
  const make = (land, kind, k, x, z) => [kind, Math.round(Math.min(1, Math.max(0, (k - SIZE[0]) / (SIZE[1] - SIZE[0]))) * 255), Math.round(x / land.wide * 65535), Math.round(z / land.long * 65535)];

  async function write({ forest, list }) {
    const d = new Uint8Array(list.length * RECORD), v = new DataView(d.buffer);
    list.forEach((t, i) => { d[i * RECORD] = t[0]; d[i * RECORD + 1] = t[1]; v.setUint16(i * RECORD + 2, t[2], true); v.setUint16(i * RECORD + 4, t[3], true); });
    return { forest, count: list.length, places: await G.pack(d) };
  }
  async function read(t) {
    const d = await G.unpack(t.places, t.count * RECORD, "the forest"), v = new DataView(d.buffer), list = [];
    for (let i = 0; i < d.length; i += RECORD) {
      if (d[i] >= FORESTS[t.forest].length) throw new Error("the forest has an unknown kind of tree");
      list.push([d[i], d[i + 1], v.getUint16(i + 2, true), v.getUint16(i + 4, true)]);
    }
    return { forest: t.forest, list };
  }
  function problems(t, only, table, out) {
    if (!table(t)) { out.push("the forest is not a forest"); return; }
    only(t, ["forest", "count", "places"], "the forest");
    if (typeof t.forest !== "string" || !Object.prototype.hasOwnProperty.call(FORESTS, t.forest)) out.push("the forest has to be one of " + Object.keys(FORESTS).join(", "));
    else if (!Number.isInteger(t.count) || t.count < 1 || t.count > MAX) out.push(`the forest has to have 1 to ${MAX} trees`);
    else if (typeof t.places !== "string") out.push("the forest's places are missing");
    else if (!/^[A-Za-z0-9+/]+={0,2}$/.test(t.places)) out.push("the forest can't be read");
  }

  function another(wood, forest) {      // the same trees as another forest's: conifers stay in front
    const from = FORESTS[wood.forest].length, to = FORESTS[forest].length;
    return { forest, list: from === to ? wood.list : wood.list.map(t => [Math.round(t[0] * (to - 1) / (from - 1)), t[1], t[2], t[3]]) };
  }

  // Finds the trees near a place.
  class Near {
    constructor(land, list, cell = 12) { this.land = land; this.cell = cell; this.map = new Map(); for (const t of list) this.add(t); }
    add(t) { const [x, z] = at(this.land, t), k = Math.floor(x / this.cell) * 4096 + Math.floor(z / this.cell); if (!this.map.has(k)) this.map.set(k, []); this.map.get(k).push([x, z, t]); }
    *around(x, z, r) {
      const c = this.cell;
      for (let a = Math.floor((x - r) / c); a <= Math.floor((x + r) / c); a++) for (let b = Math.floor((z - r) / c); b <= Math.floor((z + r) / c); b++)
        for (const q of this.map.get(a * 4096 + b) || []) if (Math.hypot(q[0] - x, q[1] - z) < r) yield q[2];
    }
    free(x, z, r) { for (const _ of this.around(x, z, r)) return false; return true; }
  }
  const gap = density => 24 - 18 * density;        // metres between trees
  function kindOf(forest, kind, random) {          // kind: a number, or "mixed"
    if (kind !== "mixed") return kind;
    const w = MIX.slice(0, FORESTS[forest].length); let r = random() * w.reduce((a, b) => a + b);
    for (let i = 0; i < w.length; i++) if ((r -= w[i]) < 0) return i;
    return 0;
  }
  const grown = (k, random) => k * (0.85 + 0.3 * random());

  // One moment of the brush: the new trees. near: the trees there already.
  function plant(land, forest, near, kind, k, x, z, radius, density, clear, room, random = Math.random) {
    const out = [], space = gap(density), tries = Math.max(1, Math.ceil((radius / space) ** 2 * 0.6));
    for (let i = 0; i < tries && out.length < room; i++) {
      const r = radius * Math.sqrt(random()), a = random() * 2 * Math.PI, px = x + r * Math.cos(a), pz = z + r * Math.sin(a);
      if (!(px > 1 && px < land.wide - 1 && pz > 1 && pz < land.long - 1) || !near.free(px, pz, space) || (clear && !clear(px, pz))) continue;
      const t = make(land, kindOf(forest, kind, random), grown(k, random), px, pz); near.add(t); out.push(t);
    }
    return out;
  }
  // A whole forest at once: denser and thinner patches, clearings, no trees
  // on rock or where it is steeper than they grow.
  function fill(land, forest, kind, k, density, clear, room, random = Math.random) {
    const near = new Near(land, []), space = gap(density) * 0.8, tries = Math.round(land.wide * land.long / space ** 2 * 2.5), out = [];
    for (let i = 0; i < tries; i++) {
      const x = 2 + random() * (land.wide - 4), z = 2 + random() * (land.long - 4), thick = G.rough(x * 0.7 + 400, z * 0.7);
      if (thick < -0.55 || land.surface(x, z) === 3 || Math.hypot(...land.slope(x, z)) > 1 || !near.free(x, z, space * (1.25 - 0.45 * Math.max(-0.5, Math.min(1, thick)))) || !clear(x, z)) continue;
      const t = make(land, kindOf(forest, kind, random), grown(k, random) * (1 + 0.12 * Math.max(-1, Math.min(1, thick))), x, z); near.add(t); out.push(t);
    }
    while (out.length > room) out[Math.floor(random() * out.length)] = out.pop();
    return out;
  }

  // Simple trees to draw, each 1 m high and with 1 m to its side: corners.
  function shapes() {
    const ring = (y, r, n, turn = 0) => Array.from({ length: n }, (_, i) => { const a = (i + turn) / n * 2 * Math.PI; return [Math.cos(a) * r, y, Math.sin(a) * r]; });
    const cone = (y0, y1, r, n) => ring(y0, r, n).flatMap((p, i, q) => [p, [0, y1, 0], q[(i + 1) % n]]);
    const ball = (y0, y1, r, n) => { const m = (y0 + y1) / 2, q = ring(m, r, n); return q.flatMap((p, i) => { const s = q[(i + 1) % n]; return [p, [0, y1, 0], s, p, s, [0, y0, 0]]; }); };
    return { fir: [...cone(0.08, 0.62, 1, 6), ...cone(0.42, 1, 0.62, 6)], round: [...cone(0, 0.6, 0.1, 4), ...ball(0.3, 1, 1, 6)], bush: ball(-0.1, 1, 1, 6) };
  }
  return { MAX, RECORD, FORESTS, SKIES, NIGHTS, Near, at, size, make, write, read, problems, another, plant, fill, gap, shapes };
})();
if (typeof module !== "undefined") module.exports = Trees;
