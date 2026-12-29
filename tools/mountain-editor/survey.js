/*
 * survey.js - a real mountain's ground: reads measured heights from GeoTIFF
 * files (what a country's mapping agency hands out) and makes a blank
 * mountain's ground, forest and first run of a piece of them.
 *
 * Reads only the parts of a file it needs, so files of a gigabyte work, and
 * sends nothing anywhere. tools/mountain-editor/test.py checks it.
 */
"use strict";
const Survey = (() => {
  const G = typeof Ground !== "undefined" ? Ground : require("./ground.js");
  const T = typeof Trees !== "undefined" ? Trees : require("./trees.js");
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const MOST = 36e6;                    // points in memory at once

  // ---- GeoTIFF ----
  const BYTES = { 1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4, 16: 8, 17: 8, 18: 8 };
  const NEEDED = [254, 256, 257, 258, 259, 273, 277, 278, 279, 317, 322, 323, 324, 325, 339, 33550, 33922, 34264, 34735, 42113];

  function lzw(d, size) {               // TIFF's kind: high bit first, codes grow one early
    const out = new Uint8Array(size), from = new Int32Array(4097), len = new Int32Array(4097);
    let at = 0, next = 258, wide = 9, bits = 0, n = 0, old = -1, i = 0;     // a code's text is a piece of what is out already
    while (at < size) {
      while (n < wide) { if (i >= d.length) return at === size ? out : null; bits = (bits << 8 | d[i++]) & 0xFFFFFF; n += 8; }
      const code = bits >> n - wide & (1 << wide) - 1; n -= wide;
      if (code === 256) { next = 258; wide = 9; old = -1; continue; }
      if (code === 257) break;
      const start = at;
      if (code < 256) out[at++] = code;
      else if (code < next || (code === next && old >= 0)) {
        const f = code < next ? from[code] : old, l = code < next ? len[code] : at - old + 1;
        for (let k = 0; k < l && at < size; k++) out[at++] = out[f + k];
      } else return null;
      if (old >= 0 && next < 4096) { from[next] = old; len[next] = start - old + 1; next++; }
      wide = next + 1 >= 2048 ? 12 : next + 1 >= 1024 ? 11 : next + 1 >= 512 ? 10 : 9;
      old = start;
    }
    return at === size ? out : null;
  }
  async function inflate(d) {
    return new Uint8Array(await new Response(new Blob([d]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
  }

  class Picture {                       // one file: { name, w, h, x, y (its top left corner), px, epsg, levels }
    static async open(file) {
      const p = new Picture(), no = why => { throw new Error(`${file.name}: ${why}`); };
      p.file = file; p.name = file.name;
      const get = async (o, n) => { if (!(o >= 0 && n >= 0 && o + n <= file.size)) no("the file isn't complete"); return new DataView(await file.slice(o, o + n).arrayBuffer()); };
      p.get = get;
      if (file.size < 16) no("this isn't a GeoTIFF");
      const head = await get(0, 16), mark = head.getUint16(0), le = p.le = mark === 0x4949;
      if ((mark !== 0x4949 && mark !== 0x4D4D) || ![42, 43].includes(head.getUint16(2, le))) no("this isn't a GeoTIFF");
      const big = head.getUint16(2, le) === 43, long = (v, o) => Number(v.getBigUint64(o, le)), place = (v, o) => big ? long(v, o) : v.getUint32(o, le);
      p.levels = [];
      let tags;
      for (let at = place(head, big ? 8 : 4), turn = 0; at && turn < 24; turn++) {
        const [a, b, c] = big ? [8, 20, 8] : [2, 12, 4], n = big ? long(await get(at, 8), 0) : (await get(at, 2)).getUint16(0, le);
        if (n > 500) no("this isn't a GeoTIFF");
        const d = await get(at + a, n * b + c), t = {};
        for (let i = 0; i < n; i++) {
          const o = i * b, tag = d.getUint16(o, le), type = d.getUint16(o + 2, le), count = big ? long(d, o + 4) : d.getUint32(o + 4, le), v = o + (big ? 12 : 8);
          if (!NEEDED.includes(tag) || !BYTES[type]) continue;
          const size = BYTES[type] * count, inside = size <= (big ? 8 : 4);
          if (size > 5e7) no("this file has too many parts");
          const s = inside ? new DataView(d.buffer, d.byteOffset + v, size) : await get(place(d, v), size);
          t[tag] = type === 2 ? String.fromCharCode(...new Uint8Array(s.buffer, s.byteOffset, size)).replace(/\0.*$/, "") : Array.from({ length: count }, (_, k) =>
            type === 3 ? s.getUint16(k * 2, le) : type === 4 || type === 13 ? s.getUint32(k * 4, le) : type === 12 ? s.getFloat64(k * 8, le) : type === 11 ? s.getFloat32(k * 4, le)
              : type === 16 || type === 18 ? long(s, k * 8) : type === 8 ? s.getInt16(k * 2, le) : type === 9 ? s.getInt32(k * 4, le) : BYTES[type] === 1 ? s.getUint8(k) : 0);
        }
        if (!p.levels.length) tags = t;
        if (!p.levels.length || (t[254] || [0])[0] === 1) p.levels.push(p.level(t, no));
        at = place(d, n * b);
      }
      if (!p.levels.length) no("this isn't a GeoTIFF");
      const keys = tags[34735] || [], key = {};
      for (let i = 4; i + 3 < keys.length; i += 4) if (!keys[i + 1]) key[keys[i]] = keys[i + 3];
      if (key[1024] === 2) no("the heights are laid out in degrees. Get them in metres (UTM)");
      if ((key[3076] && key[3076] !== 9001) || (key[4099] && key[4099] !== 9001)) no("the heights aren't in metres");
      p.epsg = key[3072] || 0;
      let [sx, sy] = tags[33550] || [], [i, j, , x, y] = tags[33922] || [];
      const m = tags[34264];
      if (m && !tags[33550]) { if (m[1] || m[4]) no("the picture is turned; north has to be up"); [sx, sy, i, j, x, y] = [m[0], -m[5], 0, 0, m[3], m[7]]; }
      if (!(sx > 0) || !(sy > 0) || Math.abs(sx - sy) > 1e-6 * sx || !isFinite(x) || !isFinite(y)) no("the file doesn't say where it is on the map");
      const [first] = p.levels, half = key[1025] === 2 ? 0.5 : 0;        // the place is a point's middle
      p.px = sx; p.w = first.w; p.h = first.h; p.x = x - (i + half) * sx; p.y = y + (j + half) * sy;
      const none = parseFloat(tags[42113]);
      p.none = isFinite(none) ? none : null;
      return p;
    }
    level(t, no) {
      const one = (tag, d) => (t[tag] || [d])[0], l = { w: one(256, 0), h: one(257, 0), bits: one(258, 1), packed: one(259, 1), ahead: one(317, 1), kind: one(339, 1) };
      if (!l.w || !l.h || one(277, 1) !== 1) no("this is a picture, not heights");
      if (![1, 5, 8, 32946].includes(l.packed)) no("it is packed in a way this page can't read. Save it as a GeoTIFF with LZW, deflate or no packing");
      if (!["3:32", "3:64", "2:16", "2:32", "1:16", "1:32"].includes(l.kind + ":" + l.bits) || (l.ahead === 3) !== (l.ahead > 1 && l.kind === 3) || ![1, 2, 3].includes(l.ahead)) no("this is a picture, not heights");
      l.tw = one(322, l.w); l.th = one(323, t[322] ? 0 : Math.min(l.h, one(278, l.h))); l.tiled = !!t[322];
      l.at = t[324] || t[273]; l.size = t[325] || t[279]; l.across = Math.ceil(l.w / l.tw);
      if (!l.at || !l.size || !l.th || l.tw * l.th > MOST || l.at.length < l.across * Math.ceil(l.h / l.th) || l.size.length < l.at.length) no("the file isn't complete");
      return l;
    }
    async part(l, n) {                  // one tile or strip, as numbers
      const { tw, bits, kind, le } = { ...l, le: this.le }, b = bits / 8, rows = l.tiled ? l.th : Math.min(l.th, l.h - Math.floor(n / l.across) * l.th), size = tw * rows * b, out = new Float32Array(tw * rows);
      if (!l.size[n]) return out.fill(NaN);
      const v = await this.get(l.at[n], l.size[n]); let d = new Uint8Array(v.buffer, v.byteOffset, v.byteLength);
      if (l.packed === 5) d = lzw(d, size);
      else if (l.packed !== 1) { try { d = await inflate(d); } catch { d = null; } }
      if (!d || d.length < size) throw new Error(`${this.name}: a part of it can't be read`);
      let little = le;
      if (l.ahead === 3) {              // bytes sorted by weight, each the difference to the one before
        const e = new Uint8Array(size), row = tw * b;
        for (let r = 0; r < rows; r++) {
          for (let i = 1; i < row; i++) d[r * row + i] = d[r * row + i] + d[r * row + i - 1] & 255;
          for (let c = 0; c < tw; c++) for (let k = 0; k < b; k++) e[r * row + c * b + k] = d[r * row + k * tw + c];
        }
        d = e; little = false;
      }
      const q = new DataView(d.buffer, d.byteOffset, size);
      const read = kind === 3 ? b === 4 ? o => q.getFloat32(o, little) : o => q.getFloat64(o, little) : kind === 2 ? b === 2 ? o => q.getInt16(o, little) : o => q.getInt32(o, little) : b === 2 ? o => q.getUint16(o, little) : o => q.getUint32(o, little);
      const fold = kind === 2 ? b === 2 ? x => x << 16 >> 16 : x => x | 0 : b === 2 ? x => x & 65535 : x => x >>> 0;
      for (let r = 0, i = 0; r < rows; r++) for (let c = 0, was = 0; c < tw; c++, i++) {
        let y = read(i * b); if (l.ahead === 2) y = was = fold(y + was);
        out[i] = y === this.none || !(y > -1000 && y < 9000) ? NaN : y;
      }
      return out;
    }
    // Heights at the middles of w x h squares of px metres, from the corner x, y
    // to the east and south, into out where that has none yet.
    async into(out, x, y, w, h, px) {
      let l = this.levels[0];
      for (const q of this.levels) if (this.w * this.px / q.w <= px * 1.01 && q.w < l.w) l = q;
      const sx = this.w * this.px / l.w, sy = this.h * this.px / l.h, col = i => Math.floor((x + (i + 0.5) * px - this.x) / sx), row = i => Math.floor((this.y - y + (i + 0.5) * px) / sy);
      const parts = new Map(), c0 = Array.from({ length: w }, (_, i) => col(i)), r0 = Array.from({ length: h }, (_, i) => row(i));
      const inC = c0.filter(c => c >= 0 && c < l.w), inR = r0.filter(r => r >= 0 && r < l.h);
      if (!inC.length || !inR.length) return;
      for (let r = Math.floor(inR[0] / l.th); r <= Math.floor(inR[inR.length - 1] / l.th); r++) {
        for (let c = Math.floor(inC[0] / l.tw); c <= Math.floor(inC[inC.length - 1] / l.tw); c++) parts.set(c, await this.part(l, r * l.across + c));
        for (let i = 0; i < h; i++) {
          const q = r0[i]; if (q < 0 || q >= l.h || Math.floor(q / l.th) !== r) continue;
          for (let k = 0; k < w; k++) { const c = c0[k]; if (c >= 0 && c < l.w && isNaN(out[i * w + k])) { const t = Math.floor(c / l.tw); out[i * w + k] = parts.get(t)[(q - r * l.th) * l.tw + c - t * l.tw]; } }
        }
      }
    }
  }

  // ---- the files together ----
  async function sheet(pictures, x, y, w, h, px) {
    if (w * h > MOST) throw new Error("this piece is too large for these files; take one with coarser heights");
    const out = new Float32Array(w * h).fill(NaN);
    for (const p of pictures) await p.into(out, x, y, w, h, px);
    return out;
  }
  // Two files of one place are the ground and the tops of what stands on it.
  async function open(files) {
    const all = []; for (const f of files) all.push(await Picture.open(f));
    if (all.some(p => p.epsg !== all[0].epsg)) throw new Error("these files use different map grids; open files of one kind");
    const tops = new Set(), box = p => [p.x, p.y - p.h * p.px, p.x + p.w * p.px, p.y];
    for (const a of all) for (const b of all) {
      if (a === b || tops.has(a) || tops.has(b)) continue;
      const p = box(a), q = box(b), x0 = Math.max(p[0], q[0]), y0 = Math.max(p[1], q[1]), x1 = Math.min(p[2], q[2]), y1 = Math.min(p[3], q[3]), least = Math.min(...[p, q].map(r => (r[2] - r[0]) * (r[3] - r[1])));
      if (x1 <= x0 || y1 <= y0 || (x1 - x0) * (y1 - y0) < least / 2) continue;
      const px = Math.max(x1 - x0, y1 - y0) / 300, w = Math.floor((x1 - x0) / px), h = Math.floor((y1 - y0) / px), [s, t] = [await sheet([a], x0, y1, w, h, px), await sheet([b], x0, y1, w, h, px)];
      let sum = 0, n = 0; for (let i = 0; i < s.length; i++) if (!isNaN(s[i] - t[i])) { sum += s[i] - t[i]; n++; }
      if (n && Math.abs(sum / n) > 0.02) tops.add(sum > 0 ? a : b);
    }
    const ground = all.filter(p => !tops.has(p)), boxes = ground.map(box);
    return { ground, tops: [...tops], epsg: all[0].epsg, px: Math.min(...ground.map(p => p.px)), box: [Math.min(...boxes.map(b => b[0])), Math.min(...boxes.map(b => b[1])), Math.max(...boxes.map(b => b[2])), Math.max(...boxes.map(b => b[3]))] };
  }

  // Each point as the average around it (three passes of a box: close to a
  // bell curve). Holes take what is around them.
  function blur(d, w, h, far) {
    const r = Math.round((Math.sqrt(4 * far * far + 1) - 1) / 2);
    const one = Float32Array.from(d, v => isNaN(v) ? 0 : 1), v = Float32Array.from(d, y => isNaN(y) ? 0 : y);
    if (r < 1) return Float32Array.from(d);
    const t = new Float32Array(Math.max(w, h));
    const pass = (a, n, start, gap) => {
      let s = 0; for (let i = -r; i <= r; i++) s += a[start + clamp(i, 0, n - 1) * gap];
      for (let i = 0; i < n; i++) { t[i] = s / (2 * r + 1); s += a[start + Math.min(n - 1, i + r + 1) * gap] - a[start + Math.max(0, i - r) * gap]; }
      for (let i = 0; i < n; i++) a[start + i * gap] = t[i];
    };
    const lift = v.reduce((m, y, i) => one[i] && y < m ? y : m, 1e9);       // small numbers keep their decimals
    for (let i = 0; i < v.length; i++) if (one[i]) v[i] -= lift;
    for (const a of [v, one]) for (let k = 0; k < 3; k++) { for (let i = 0; i < h; i++) pass(a, w, i * w, 1); for (let i = 0; i < w; i++) pass(a, h, i, w); }
    return v.map((y, i) => one[i] > 0.02 ? y / one[i] + lift : NaN);
  }

  // Where the piece lies: its middle on the map, and the way up the hill as a
  // compass has it. x goes up the hill and z to the left of it, seen from above.
  function frame({ x, y, turn, tilesX, tilesZ, step }) {
    const a = turn * Math.PI / 180, up = [Math.sin(a), Math.cos(a)], side = [-up[1], up[0]], W = tilesX * G.TILE * step, L = tilesZ * G.TILE * step;
    const to = (p, q) => [x + (p - W / 2) * up[0] + (q - L / 2) * side[0], y + (p - W / 2) * up[1] + (q - L / 2) * side[1]];
    const from = (e, n) => [(e - x) * up[0] + (n - y) * up[1] + W / 2, (e - x) * side[0] + (n - y) * side[1] + L / 2];
    return { W, L, to, from, corners: [to(0, 0), to(W, 0), to(W, L), to(0, L)] };
  }
  async function piece(survey, at, pictures, px) {         // the heights the frame lies in, with a rim
    const f = frame(at), xs = f.corners.map(c => c[0]), ys = f.corners.map(c => c[1]), rim = 30, x = Math.min(...xs) - rim, y = Math.max(...ys) + rim;
    const w = Math.ceil((Math.max(...xs) + rim - x) / px), h = Math.ceil((y - Math.min(...ys) + rim) / px), d = await sheet(pictures, x, y, w, h, px);
    const look = data => (e, n) => { const c = clamp((e - x) / px - 0.5, 0, w - 1.001), r = clamp((y - n) / px - 0.5, 0, h - 1.001), a = Math.floor(c), b = Math.floor(r), u = c - a, v = r - b, i = b * w + a;
      return (data[i] * (1 - u) + data[i + 1] * u) * (1 - v) + (data[i + w] * (1 - u) + data[i + w + 1] * u) * v; };
    return { f, x, y, w, h, px, d, look };
  }
  // The end that lies higher has to be the top of the run.
  async function uphill(survey, at) {
    const { f, d, look } = await piece(survey, at, survey.ground, Math.max(survey.px, 10)), h = look(d), mean = p => { let s = 0, n = 0; for (let k = 1; k < 10; k++) { const v = h(...f.to(p, f.L * k / 10)); if (!isNaN(v)) { s += v; n++; } } return n ? s / n : NaN; };
    return mean(f.W * 0.05) > mean(f.W * 0.95) ? { ...at, turn: (at.turn + 180) % 360 } : at;
  }

  async function heights(survey, points) {     // at a few places on the map
    const out = [], px = Math.max(survey.px, 5); for (const [x, y] of points) { const d = await sheet(survey.ground, x - 1.5 * px, y + 1.5 * px, 3, 3, px); out.push(d[4]); } return out;
  }

  // ---- the forest ----
  // A tree is a peak among the tops. What is flat on top is a building.
  function peaks(over, w, h, px) {
    const out = [];
    for (let r = 2; r < h - 2; r++) for (let c = 2; c < w - 2; c++) {
      const i = r * w + c, y = over[i]; if (!(y >= 2.5 && y <= 45)) continue;
      const far = Math.max(1, Math.round((1 + 0.1 * y) / px)); let top = true, near = 0, high = 0;
      for (let b = -far; b <= far && top; b++) for (let a = -far; a <= far; a++) {
        const v = over[clamp(r + b, 0, h - 1) * w + clamp(c + a, 0, w - 1)];
        if (v > y || (v === y && (b < 0 || (b === 0 && a < 0)))) { top = false; break; }
        near++; if (v > 0.85 * y) high++;
      }
      if (top && (high < near * 0.6 || far < 2)) out.push([c, r, y]);
    }
    return out;
  }
  function plant(land, forest, found) {         // found: [x, z, height]; the tallest first, then as many as there is room for
    const kinds = T.FORESTS[forest], rank = found.slice().sort((a, b) => b[2] - a[2]);
    for (let room = 2; ; room *= 1.12) {
      const cells = new Map(), list = [];
      for (const [x, z, y] of rank) {
        const a = Math.floor(x / room), b = Math.floor(z / room); let free = true;
        for (let p = a - 1; p <= a + 1 && free; p++) for (let q = b - 1; q <= b + 1; q++) for (const t of cells.get(p * 65536 + q) || []) if (Math.hypot(t[0] - x, t[1] - z) < room) free = false;
        if (!free) continue;
        const k = a * 65536 + b; if (!cells.has(k)) cells.set(k, []); cells.get(k).push([x, z]);
        let best = 0; for (let i = 1; i < kinds.length; i++) if (Math.abs(Math.log(y / kinds[i][3])) < Math.abs(Math.log(y / kinds[best][3]))) best = i;
        list.push(T.make(land, best, y / kinds[best][3], x, z));
        if (list.length > T.MAX) break;
      }
      if (list.length <= T.MAX) return { forest, list };
    }
  }

  // ---- a first run ----
  // From the top to the foot, a step along the hill at a time, over the open
  // ground and without going up again.
  function way(land, dense) {
    const D = 10, n = Math.floor((land.wide - 100) / D), m = Math.floor((land.long - 40) / D), X = i => land.wide - 40 - i * D, Z = k => 20 + (k + 0.5) * (land.long - 40) / m, wide = (land.long - 40) / m;
    const cost = [], back = [], mid = (m - 1) / 2, h = (i, k) => land.height(X(i), Z(k));
    for (let i = 0; i <= n; i++) {
      cost.push([]); back.push([]);
      for (let k = 0; k < m; k++) {
        let best = i ? 1e9 : 0, from = k;
        if (i) for (let s = -1; s <= 1; s++) if (k + s >= 0 && k + s < m) {
          const drop = (h(i - 1, k + s) - h(i, k)) / Math.hypot(D, s * wide), c = cost[i - 1][k + s] + (s ? 0.15 : 0) + 12 * Math.max(0, 0.05 - drop);
          if (c < best) { best = c; from = k + s; }
        }
        cost[i].push(best + 3 * dense(X(i), Z(k)) + 0.04 * Math.abs(k - mid) / m); back[i].push(from);
      }
    }
    let k = cost[n].indexOf(Math.min(...cost[n])); const line = [];
    for (let i = n; i >= 0; i--) { line.unshift([X(i), Z(k)]); k = back[i][k]; }
    const soft = line.map((p, i) => { const q = line.slice(Math.max(0, i - 3), i + 4); return [p[0], q.reduce((s, r) => s + r[1], 0) / q.length]; });
    return soft.filter((p, i) => i % 4 === 0 || i === soft.length - 1).map(p => p.map(v => Math.round(v * 10) / 10));
  }

  // The piece as a blank mountain. snow: how many metres it evens out; steep:
  // how many times as high it gets, for real runs are flat beside the game's.
  async function make(survey, at, { snow = 2, trees = true, groom = true, forest = "HD2", steep = 1 } = {}) {
    const px = Math.max(survey.px, at.step / 4), g = await piece(survey, at, survey.ground, px), { f, w, h } = g;
    let none = 0; const land = new G.Land(at.tilesX, at.tilesZ, at.step), soft = blur(g.d, w, h, Math.hypot(snow, at.step * 0.4) / px), height = g.look(soft), raw = g.look(g.d);
    for (let r = 0, i = 0; r <= land.rows; r++) for (let c = 0; c <= land.cols; c++, i++) {
      const p = f.to(c * at.step, r * at.step); land.h[i] = height(...p);
      if (isNaN(raw(...p))) none++;
    }
    if (none > land.h.length * 0.02 || land.h.some(isNaN)) throw new Error("a part of the piece has no heights in these files. Move it, or make it smaller");
    const [lo, hi] = land.range(), drop = (hi - lo) * steep;
    if (drop > G.TOP - 4) throw new Error(`this piece drops ${Math.round(drop)} m; the most is ${Math.floor(G.TOP - 4)}. Make it shorter or less steep`);
    for (let i = 0; i < land.h.length; i++) land.h[i] = 2 + (land.h[i] - lo) * steep;
    land.s.fill(0);
    let found = [], dense = () => 0;
    if (survey.tops.length) {
      const t = await sheet(survey.tops, g.x, g.y, w, h, px), over = t.map((v, i) => { const y = v - g.d[i]; return isNaN(y) ? 0 : y; });
      const thick = blur(over.map(v => v > 2 ? 1 : 0), w, h, 5 / px), at2 = g.look(thick);
      dense = (x, z) => clamp(at2(...f.to(x, z)) * 4, 0, 1);
      if (groom) for (let r = 0, i = 0; r < land.rows; r++) for (let c = 0; c < land.cols; c++, i++) if (at2(...f.to((c + 0.5) * at.step, (r + 0.5) * at.step)) < 0.06) land.s[i] = 1;
      if (trees) for (const [c, r, y] of peaks(over, w, h, px)) { const [x, z] = f.from(g.x + (c + 0.5) * px, g.y - (r + 0.5) * px); if (x > 2 && z > 2 && x < land.wide - 2 && z < land.long - 2) found.push([x, z, y]); }
    }
    const run = way(land, dense), line = G.curve(run, 4), all = found.length;
    found = found.filter(([x, z]) => line.every(([a, b]) => Math.hypot(a - x, b - z) > 7));
    const wood = plant(land, forest, found), a = run[0], b = run[run.length - 1], face = (p, q) => Math.round(Math.atan2(q[0] - p[0], q[1] - p[1]) * 180 / Math.PI);
    return { land, wood, found: all, run, low: lo, drop, start: { x: a[0], z: a[1], rotation: face(a, run[1]) }, finish: { x: b[0], z: b[1], rotation: face(run[run.length - 2], b), width: Math.min(80, land.long / 2), length: 40 } };
  }

  // A picture of the map: hills in light and shade, trees green. box: x, y of
  // the top left, metres a point.
  async function draw(survey, x, y, w, h, px) {
    const d = await sheet(survey.ground, x, y, w, h, px), t = survey.tops.length ? await sheet(survey.tops, x, y, w, h, px) : null, out = new Uint8ClampedArray(w * h * 4);
    for (let r = 0, i = 0; r < h; r++) for (let c = 0; c < w; c++, i++) {
      const a = d[r * w + Math.min(w - 1, c + 1)] - d[r * w + Math.max(0, c - 1)], b = d[Math.min(h - 1, r + 1) * w + c] - d[Math.max(0, r - 1) * w + c];
      if (isNaN(d[i])) { out[4 * i + 3] = 0; continue; }
      const gx = (a || 0) / (2 * px), gy = (b || 0) / (2 * px), s = clamp(0.72 + 0.95 * (gx + gy) / Math.sqrt(1 + gx * gx + gy * gy), 0.15, 1), k = t ? clamp((t[i] - d[i]) / 10, 0, 1) * 0.75 || 0 : 0;
      out[4 * i] = 255 * s * (1 - k) + 45 * k; out[4 * i + 1] = 255 * s * (1 - k) + 110 * k; out[4 * i + 2] = 255 * s * (1 - k) + 65 * k; out[4 * i + 3] = 255;
    }
    return out;
  }
  // Norway's, in its own grid: whom to name, when that can be told.
  const credit = s => s.epsg === 25833 && s.box[1] > 6400000 && s.box[3] < 7970000 && s.box[0] > -120000 ? "© Kartverket" : "";
  return { open, make, frame, uphill, heights, draw, credit, lzw, blur };
})();
if (typeof module !== "undefined") module.exports = Survey;
