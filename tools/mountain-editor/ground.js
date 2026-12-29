/*
 * ground.js - a blank mountain's own ground: the grid, the brushes that shape
 * it, the runs carved in it, and a ride down it worked out beforehand.
 *
 * tools/mods/blank.py reads the same grid and builds it into the game;
 * tools/mountain-editor/test.py compares the two.
 */
"use strict";
const Ground = (() => {
  const TILE = 40, UNIT = 0.02, TOP = 65535 * UNIT;
  const STEP = [2.5, 6], TILES = [2, 13], MAX_TILES = 39, EDGE = 6;
  const SURFACES = ["Powder", "Groomed", "Ice", "Rock"];
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const ease = t => t <= 0 ? 0 : t >= 1 ? 1 : t * t * (3 - 2 * t);

  // ---- the file's text ----
  async function through(bytes, stream) {
    return new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer());
  }
  async function pack(bytes) {
    const d = await through(bytes, new CompressionStream("deflate"));
    let s = "";
    for (let i = 0; i < d.length; i += 8192) s += String.fromCharCode(...d.subarray(i, i + 8192));
    return btoa(s);
  }
  async function unpack(text, size, what = "the ground") {
    let out;
    try { out = await through(Uint8Array.from(atob(text), c => c.charCodeAt(0)), new DecompressionStream("deflate")); }
    catch { throw new Error(what + " can't be read"); }
    if (out.length !== size) throw new Error(what + " isn't complete");
    return out;
  }

  class Land {
    constructor(tilesX, tilesZ, step) {
      this.tilesX = tilesX; this.tilesZ = tilesZ; this.step = step;
      this.cols = tilesX * TILE; this.rows = tilesZ * TILE; this.w = this.cols + 1;
      this.wide = this.cols * step; this.long = this.rows * step;
      this.h = new Float32Array(this.w * (this.rows + 1));
      this.s = new Uint8Array(this.cols * this.rows);
    }
    height(x, z) {
      const c = x / this.step, r = z / this.step;
      if (!(c >= 0 && c <= this.cols && r >= 0 && r <= this.rows)) return null;
      const a = Math.min(Math.floor(c), this.cols - 1), b = Math.min(Math.floor(r), this.rows - 1);
      const u = c - a, v = r - b, w = this.w, i = b * w + a, h = this.h;
      if (v >= u) return h[i] + (h[i + w] - h[i]) * v + (h[i + w + 1] - h[i + w]) * u;     // the two triangles of a quad
      return h[i] + (h[i + 1] - h[i]) * u + (h[i + w + 1] - h[i + 1]) * v;
    }
    surface(x, z) {
      const a = clamp(Math.floor(x / this.step), 0, this.cols - 1), b = clamp(Math.floor(z / this.step), 0, this.rows - 1);
      return this.s[b * this.cols + a];
    }
    slope(x, z) {               // metres down a metre, along x and z
      const e = this.step, at = (a, b) => this.height(clamp(x + a, 0, this.wide), clamp(z + b, 0, this.long));
      return [(at(-e, 0) - at(e, 0)) / (2 * e), (at(0, -e) - at(0, e)) / (2 * e)];
    }
    downhill(x, z) {
      const [a, b] = this.slope(x, z);
      return a || b ? Math.round(Math.atan2(a, b) * 180 / Math.PI) : -90;
    }
    range() {
      let lo = 1e9, hi = -1e9;
      for (const v of this.h) { if (v < lo) lo = v; if (v > hi) hi = v; }
      return [lo, hi];
    }

    // What the file holds: each height as what it adds to a plane through its
    // three neighbours, which packs well.
    async write() {
      const d = new Uint8Array(this.h.length * 2), v = new DataView(d.buffer), w = this.w;
      const q = Int32Array.from(this.h, y => Math.round(clamp(y, 0, TOP) / UNIT));
      for (let i = 0; i < q.length; i++) {
        const c = i % w, up = i >= w;
        v.setUint16(2 * i, (q[i] - (c ? q[i - 1] : 0) - (up ? q[i - w] : 0) + (c && up ? q[i - w - 1] : 0)) & 0xFFFF, true);
      }
      return { tilesX: this.tilesX, tilesZ: this.tilesZ, step: this.step, heights: await pack(d), surfaces: await pack(this.s) };
    }
    static async read(g) {
      const land = new Land(g.tilesX, g.tilesZ, g.step), w = land.w;
      const v = new DataView((await unpack(g.heights, land.h.length * 2)).buffer), q = new Uint16Array(land.h.length);
      for (let i = 0; i < q.length; i++) {
        const c = i % w, up = i >= w;
        q[i] = v.getUint16(2 * i, true) + (c ? q[i - 1] : 0) + (up ? q[i - w] : 0) - (c && up ? q[i - w - 1] : 0);
        land.h[i] = q[i] * UNIT;
      }
      land.s = await unpack(g.surfaces, land.s.length);
      if (land.s.some(k => k >= SURFACES.length)) throw new Error("the ground has an unknown surface");
      return land;
    }

    // A rectangle of points [c0, r0, c1, r1], ends included, for undo.
    rect(x0, z0, x1, z1) {
      const f = (v, n) => clamp(Math.floor(v / this.step), 0, n), g = (v, n) => clamp(Math.ceil(v / this.step), 0, n);
      return [f(x0, this.cols), f(z0, this.rows), g(x1, this.cols), g(z1, this.rows)];
    }
    cut([c0, r0, c1, r1]) {
      const h = [], s = [];
      for (let r = r0; r <= r1; r++) h.push(this.h.slice(r * this.w + c0, r * this.w + c1 + 1));
      for (let r = r0; r < r1; r++) s.push(this.s.slice(r * this.cols + c0, r * this.cols + c1));
      return { rect: [c0, r0, c1, r1], h, s };
    }
    paste({ rect: [c0, r0], h, s }) {
      h.forEach((l, k) => this.h.set(l, (r0 + k) * this.w + c0));
      s.forEach((l, k) => this.s.set(l, (r0 + k) * this.cols + c0));
    }
  }

  // ---- noise that is the same every time ----
  function spot(a, b) { let n = Math.imul(a, 374761393) + Math.imul(b, 668265263) | 0; n = Math.imul(n ^ n >>> 13, 1274126177); return ((n ^ n >>> 16) >>> 0) / 4294967295 * 2 - 1; }
  function noise(x, z) {
    const a = Math.floor(x), b = Math.floor(z), u = ease(x - a), v = ease(z - b);
    return (spot(a, b) * (1 - u) + spot(a + 1, b) * u) * (1 - v) + (spot(a, b + 1) * (1 - u) + spot(a + 1, b + 1) * u) * v;
  }
  const rough = (x, z) => noise(x / 90, z / 90) + 0.5 * noise(x / 38 + 7, z / 38) + 0.22 * noise(x / 15, z / 15 + 3);

  // ---- a mountain to begin with ----
  const SIZES = { small: ["Small, 800 x 800 m", 5, 5, 4], medium: ["Medium, 1000 x 1000 m", 5, 5, 5], large: ["Large, 1260 x 1260 m", 6, 6, 5.25], long: ["Long, 1980 x 880 m", 9, 4, 5.5] };
  const SHAPES = { slope: "Even slope", valley: "Valley", bowl: "Bowl", ridge: "Ridge", peak: "Peak", flat: "Flat" };
  function begin(size, shape, degrees, uneven) {
    const [, tx, tz, step] = SIZES[size], land = new Land(tx, tz, step), W = land.wide, L = land.long, k = Math.tan(degrees * Math.PI / 180);
    const top = W - 70, foot = 130;             // the start's shelf, and where it runs out
    const fall = x => {                         // the height along the hill, without corners in it
      const run = d => d <= 0 ? 0 : d < foot ? d * d / (2 * foot) : d - foot / 2;
      const y = k * run(Math.min(x, top) - 60);
      return y + (x > top ? k * 0.25 * (x - top) : 0);
    };
    for (let r = 0; r <= land.rows; r++) for (let c = 0; c <= land.cols; c++) {
      const x = c * step, z = r * step, q = (z - L / 2) / (L / 2), a = Math.abs(q);
      let y = shape === "flat" ? 40 : fall(x);
      if (shape === "valley") y += L * 0.14 * ease((a - 0.12) / 0.88) * (0.4 + 0.6 * x / W);
      else if (shape === "bowl") y += L * 0.22 * ease((a - 0.2) / 0.8) + 60 * ease((x - W * 0.75) / (W * 0.25)) * a;
      else if (shape === "ridge") y -= L * 0.16 * ease((a - 0.08) / 0.92) * ease(x / (W * 0.35));
      else if (shape === "peak") { const far = Math.hypot(W - 90 - x, (z - L / 2) * 1.1); y = fall(clamp(W - 90 - far * 0.93, 0, W)); }
      if (uneven) y += rough(x, z) * 5 * ease((x - 60) / 200) * (shape === "flat" ? 0 : 1) * (0.35 + 0.65 * ease((a - 0.1) / 0.35));
      land.h[r * land.w + c] = y;
    }
    settle(land);
    return land;
  }
  function settle(land) {                       // the lowest point is at 2 m
    const [lo] = land.range();
    for (let i = 0; i < land.h.length; i++) land.h[i] = clamp(land.h[i] - lo + 2, 0, TOP);
  }

  // ---- brushes ----
  // Each works for dt seconds at x, z. from: where the stroke began.
  const BRUSHES = {
    raise: "Raise", lower: "Lower", smooth: "Smooth", level: "Flatten", even: "Even slope", widen: "Widen", narrow: "Narrow", rough: "Roughen",
  };
  function brush(land, tool, x, z, radius, strength, dt, from) {
    const box = land.rect(x - radius, z - radius, x + radius, z + radius), [c0, r0, c1, r1] = box, { step, w, h } = land;
    if (typeof tool === "number") {             // a surface
      for (let r = r0; r < r1; r++) for (let c = c0; c < c1; c++)
        if (Math.hypot((c + 0.5) * step - x, (r + 0.5) * step - z) <= radius) land.s[r * land.cols + c] = tool;
      return box;
    }
    const old = land.cut(box).h, was = (c, r) => old[clamp(r, r0, r1) - r0][clamp(c, c0, c1) - c0];
    const between = (c, r) => { const a = Math.floor(c), b = Math.floor(r), u = c - a, v = r - b;
      return (was(a, b) * (1 - u) + was(a + 1, b) * u) * (1 - v) + (was(a, b + 1) * (1 - u) + was(a + 1, b + 1) * u) * v; };
    const far = Math.max(1, Math.round(radius / step / 7)), pull = 1 - Math.exp(-dt * strength * 9), lift = strength * dt * (3 + radius * 0.35);
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
      const dx = c * step - x, dz = r * step - z, d = Math.hypot(dx, dz) / radius;
      if (d >= 1) continue;
      const k = (1 - d * d) ** 2, i = r * w + c, y = h[i];
      let to = y;
      if (tool === "raise") to = y + k * lift;
      else if (tool === "lower") to = y - k * lift;
      else if (tool === "smooth") to = y + k * pull * ((was(c - far, r) + was(c + far, r) + was(c, r - far) + was(c, r + far)) / 4 - y);
      else if (tool === "level") to = y + Math.min(1, k * 1.6) * pull * (from.y - y);
      else if (tool === "even") to = y + Math.min(1, k * 1.6) * pull * (from.y - from.slope[0] * (c * step - from.x) - from.slope[1] * (r * step - from.z) - y);
      else if (tool === "widen" || tool === "narrow") { const q = 1 + (tool === "widen" ? -1 : 1) * 0.12 * k * pull; to = between(x / step + dx / step * q, z / step + dz / step * q); }
      else if (tool === "rough") to = y + k * lift * 0.35 * rough(c * step * 2.2, r * step * 2.2);
      h[i] = clamp(to, 0, TOP);
    }
    return box;
  }
  function rockSteep(land, degrees) {           // steeper than this is rock, as on a real mountain
    const t = Math.tan(degrees * Math.PI / 180), { h, w, step, cols } = land;
    for (let i = 0; i < land.s.length; i++) {
      const q = Math.floor(i / cols) * w + i % cols;
      const a = (h[q + 1] + h[q + w + 1] - h[q] - h[q + w]) / (2 * step), b = (h[q + w] + h[q + w + 1] - h[q] - h[q + 1]) / (2 * step);
      if (Math.hypot(a, b) > t) land.s[i] = 3;
    }
  }

  // ---- runs ----
  function curve(points, every = 4) {           // a smooth line through the points
    if (points.length < 2) return points.slice();
    const p = [points[0], ...points, points[points.length - 1]], out = [];
    for (let i = 1; i + 2 < p.length; i++) {
      const n = Math.max(1, Math.round(Math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1]) / every));
      for (let k = 0; k < n; k++) {
        const t = k / n, f = a => 0.5 * (2 * p[i][a] + (p[i + 1][a] - p[i - 1][a]) * t + (2 * p[i - 1][a] - 5 * p[i][a] + 4 * p[i + 1][a] - p[i + 2][a]) * t * t
          + (3 * p[i][a] - p[i - 1][a] - 3 * p[i + 1][a] + p[i + 2][a]) * t * t * t);
        out.push([f(0), f(1)]);
      }
    }
    out.push(points[points.length - 1]);
    return out;
  }
  function carve(land, points, { width = 24, depth = 1, surface = 1 } = {}) {
    const line = curve(points).map(([x, z]) => [clamp(x, 0, land.wide), clamp(z, 0, land.long)]), side = Math.max(12, width * 0.8), reach = width / 2 + side;
    let y = line.map(([x, z]) => land.height(x, z) - depth);
    for (let pass = 0; pass < 12; pass++) y = y.map((v, i) => i && i < y.length - 1 ? (y[i - 1] + 2 * v + y[i + 1]) / 4 : v);
    for (let i = 1; i < y.length; i++) y[i] = Math.min(y[i], y[i - 1] - 0.01);       // never uphill
    const box = land.rect(Math.min(...line.map(p => p[0])) - reach, Math.min(...line.map(p => p[1])) - reach, Math.max(...line.map(p => p[0])) + reach, Math.max(...line.map(p => p[1])) + reach);
    const back = land.cut(box), near = new Map(), { step, w } = land;
    const mark = (key, d, v) => { const o = near.get(key); if (!o || d < o[0]) near.set(key, [d, v]); };
    for (let i = 0; i + 1 < line.length; i++) {
      const [ax, az] = line[i], [bx, bz] = line[i + 1], dx = bx - ax, dz = bz - az, l2 = dx * dx + dz * dz || 1e-9;
      const [c0, r0, c1, r1] = land.rect(Math.min(ax, bx) - reach, Math.min(az, bz) - reach, Math.max(ax, bx) + reach, Math.max(az, bz) + reach);
      for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
        const t = clamp(((c * step - ax) * dx + (r * step - az) * dz) / l2, 0, 1), d = Math.hypot(c * step - ax - t * dx, r * step - az - t * dz);
        if (d < reach) mark(r * w + c, d, y[i] + (y[i + 1] - y[i]) * t);
      }
    }
    for (const [i, [d, v]] of near) {
      const k = 1 - ease((d - width / 2) / side), c = i % w, r = Math.floor(i / w);
      land.h[i] = clamp(land.h[i] + (v - land.h[i]) * k, 0, TOP);
      if (d < width / 2 && c < land.cols && r < land.rows && surface !== null) land.s[r * land.cols + c] = surface;
    }
    return back;
  }

  // ---- a ride, worked out ----
  // Measured in the running game (docs/mountains.md). A rider going straight
  // speeds up as on a slide, and stops speeding up at the surface's own top
  // speed, however steep it is. Crouching (A held) raises that.
  const TOP_SPEED = [13.5, 14.4, 19.3, 11.7], CROUCH = 1.41, GRAVITY = 12, FRICTION = 0.17, FALLING = 15.5, SLOWING = 3, CURVE = 0.8;     // CURVE: speed lost in a curve upwards, a radian
  function ride(line, height, surface, crouch = false) {
    const at = [0];
    for (let i = 1; i < line.length; i++) at.push(at[i - 1] + Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]));
    const total = at[at.length - 1], y = [], N = Math.max(2, Math.ceil(total * 2)), d = total / N, spots = [];
    for (let k = 0, i = 0; k <= N; k++) {
      while (i + 2 < at.length && at[i + 1] < k * d) i++;
      const t = clamp((k * d - at[i]) / (at[i + 1] - at[i] || 1), 0, 1), x = line[i][0] + (line[i + 1][0] - line[i][0]) * t, z = line[i][1] + (line[i + 1][1] - line[i][1]) * t;
      spots.push([x, z]); y.push(height(x, z));
    }
    const ground = s => { const k = clamp(Math.floor(s / d), 0, N - 1), t = s / d - k; return y[k] + (y[k + 1] - y[k]) * t; };
    const slant = (a, b) => (ground(Math.min(total, b)) - ground(Math.max(0, a))) / Math.max(0.01, Math.min(total, b) - Math.max(0, a));
    const behind = s => s < 0.6 ? slant(0, 0.6) : slant(s - 0.6, s), ahead = s => slant(s, s + 0.6);      // apart, for the lip of a jump
    const fastest = s => TOP_SPEED[surface(...spots[clamp(Math.floor(s / d), 0, N)])] * (crouch ? CROUCH : 1);
    const out = { y, spots, d, total, speed: new Array(N + 1).fill(0), path: [], jumps: [], stops: null, time: 0, top: 0 };
    const dt = 1 / 60;
    let s = 0, vs = 0.5, up = ground(0), vy = 0, air = null, bend = Math.atan(behind(0));
    for (let t = 0; t < 600 && s < total; t += dt) {
      if (air) {
        vy -= FALLING * dt; s += vs * dt; up += vy * dt; air.high = Math.max(air.high, up - ground(s));
        if (up <= ground(s)) {
          const g = ahead(s);
          if (t - air.t > 0.25) out.jumps.push({ from: air.s, to: s, high: air.high, time: t - air.t });
          up = ground(s); const v = Math.min(fastest(s), (vs + vy * g) / Math.sqrt(1 + g * g)); vs = Math.max(0, v) / Math.sqrt(1 + g * g); air = null; bend = Math.atan(g);
        }
      } else {
        const g = behind(s), flat = Math.sqrt(1 + g * g), v = vs * flat, most = fastest(s);
        let next = v + (-GRAVITY * g / flat - FRICTION) * dt;
        if (next > most) next = Math.max(most, Math.min(next, v - SLOWING * dt));
        const turn = Math.atan(g) - bend; bend += turn;
        if (turn > 0) next *= 1 - CURVE * turn;
        if (next < 0.4) { out.stops = s; break; }
        const climb = next * g / flat, was = up;
        vs = next / flat; s += vs * dt;
        const free = was + climb * dt - FALLING * dt * dt / 2;
        if (free > ground(s) + 0.003 && climb - FALLING * dt > vs * ahead(s) + 0.35) { air = { s, t, high: 0 }; vy = climb; up = free; } else up = ground(s);
      }
      const k = Math.min(N, Math.floor(s / d)), v = Math.hypot(vs, air ? vy : vs * behind(s));
      out.speed[k] = v; if (!air) out.top = Math.max(out.top, v); out.path.push([s, up]); out.time = t;
    }
    for (let k = 1; k <= N; k++) if (!out.speed[k]) out.speed[k] = out.stops !== null && k * d > out.stops ? 0 : out.speed[k - 1];
    return out;
  }
  return { pack, unpack, rough, TILE, STEP, TILES, MAX_TILES, EDGE, TOP, SURFACES, SIZES, SHAPES, BRUSHES, TOP_SPEED, Land, begin, brush, rockSteep, curve, carve, ride };
})();
if (typeof module !== "undefined") module.exports = Ground;
