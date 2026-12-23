/*
 * editor.js - the mountain editor's page: the view, the mouse, the panels.
 * What a mountain is and how things are shaped is in mountain.js.
 */
"use strict";
(() => {
  const M = Mountain, $ = id => document.getElementById(id);
  const REPO = "https://github.com/Nico-D-eu/RE-Amped2";
  const NAMES = { jump: "Jump", tabletop: "Tabletop", roller: "Roller", quarter: "Quarter-pipe", halfpipe: "Half-pipe", box: "Box", rail: "Rail" };
  const SIZES = { length: "Length (m)", width: "Width (m)", height: "Height (m)", curve: "Curve (0 straight, 1 steep lip)", top: "Flat top (m)", endHeight: "Height at the end (m)" };
  const LEVEL_NAMES = { ML1: "Millicent 1", ML2: "Millicent 2", LX1: "Laax 1", LX2: "Laax 2", BR1: "Bear Mountain 1", BR2: "Bear Mountain 2", BR3: "Bear Mountain 3", BR4: "Bear Mountain 4", BK1: "Breckenridge 1", BK2: "Breckenridge 2", AU1: "Mt. Buller 1", AU2: "Mt. Buller 2", HD1: "Mt. Hood 1", HD2: "Mt. Hood 2", NZ1: "New Zealand" };
  const blank = () => ({ format: M.FORMAT, version: M.VERSION, name: "", creator: "", type: "regular", level: "",
    proScores: { low: 10000, medium: 25000, high: 50000 }, photoScores: { low: 5000, medium: 15000, high: 30000 }, items: [] });

  let doc = blank(), snow = null, levelRails = [], placing = null, selected = -1, saved = true;
  let past = [], future = [], built = { corners: 0, errors: [] };

  // ---- view ----
  const canvas = $("view"), gl = canvas.getContext("webgl2", { antialias: true });
  const cam = { flat: true, x: 0, y: 0, z: 0, span: 900, yaw: 0, pitch: 0.6, dist: 90 };
  let prog, meshes = {}, wanted = false, matrix = null, eye = [0, 0, 0];
  const VS = `#version 300 es
    uniform mat4 m; in vec3 p; in vec3 n; in vec3 c; out vec3 w; out vec3 vn; out vec3 vc;
    void main() { w = p; vn = n; vc = c; gl_Position = m * vec4(p, 1.0); }`;
  const FS = `#version 300 es
    precision highp float; uniform int kind; uniform vec3 eye; uniform bool flatView; in vec3 w; in vec3 vn; in vec3 vc; out vec4 o;
    void main() {
      vec3 n = normalize(vn); if (n.y < 0.0) n = -n;
      float light = 0.55 + 0.5 * max(dot(n, normalize(vec3(-0.6, 0.6, 0.5))), 0.0);
      vec3 col = vc;
      if (kind == 0) {
        float steep = clamp((1.0 - n.y) * 3.2, 0.0, 1.0);
        col = mix(vec3(0.93, 0.96, 1.0), vec3(0.50, 0.58, 0.68), steep);
        float f = w.y / 10.0, d = fwidth(f);
        float line = 1.0 - smoothstep(0.0, 1.5, abs(fract(f - 0.5) - 0.5) / max(d, 1e-5));
        col = mix(col, vec3(0.35, 0.47, 0.62), line * 0.5 * (1.0 - smoothstep(0.2, 0.5, d)));
      }
      col *= light;
      if (!flatView) col = mix(col, vec3(0.80, 0.86, 0.92), smoothstep(250.0, 1500.0, distance(w, eye)) * 0.75);
      o = vec4(col, 1.0);
    }`;

  function start() {
    if (!gl) { $("helloNote").textContent = "This browser has no WebGL 2, which the editor needs."; return; }
    const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
    prog = gl.createProgram();
    gl.attachShader(prog, make(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, make(gl.FRAGMENT_SHADER, FS));
    ["p", "n", "c"].forEach((a, i) => gl.bindAttribLocation(prog, i, a));
    gl.linkProgram(prog); gl.useProgram(prog); gl.enable(gl.DEPTH_TEST);
    new ResizeObserver(draw).observe(canvas);
  }
  function mesh(name, positions, colour, lines) {     // colour: [r,g,b] or a function of the corner's number
    const old = meshes[name];
    if (old) { gl.deleteBuffer(old.b); gl.deleteVertexArray(old.a); }
    const count = positions.length / 3, data = new Float32Array(count * 9);
    for (let i = 0; i < count; i++) {
      const t = i - i % 3, c = typeof colour === "function" ? colour(i) : colour;
      let n = [0, 1, 0];
      if (!lines) {
        const q = k => positions[t * 3 + k], u = [q(3) - q(0), q(4) - q(1), q(5) - q(2)], v = [q(6) - q(0), q(7) - q(1), q(8) - q(2)];
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
        const l = Math.hypot(...n) || 1; n = n.map(x => x / l);
      }
      data.set([positions[i * 3], positions[i * 3 + 1], positions[i * 3 + 2], ...n, ...c], i * 9);
    }
    const a = gl.createVertexArray(), b = gl.createBuffer();
    gl.bindVertexArray(a); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    for (let i = 0; i < 3; i++) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 36, i * 12); }
    meshes[name] = { a, b, count, lines };
  }
  function camera() {
    const asp = canvas.width / canvas.height || 1;
    if (cam.flat) {       // from above, north up
      const w = cam.span * asp / 2, h = cam.span / 2;
      return [1 / w, 0, 0, 0, 0, 0, -1 / 4000, 0, 0, 1 / h, 0, 0, -cam.x / w, -cam.z / h, cam.y / 4000, 1];
    }
    const cp = Math.cos(cam.pitch), f = [Math.sin(cam.yaw) * cp, -Math.sin(cam.pitch), Math.cos(cam.yaw) * cp];
    eye = [cam.x - f[0] * cam.dist, cam.y - f[1] * cam.dist, cam.z - f[2] * cam.dist];
    const r = [Math.cos(cam.yaw), 0, -Math.sin(cam.yaw)], u = [f[1] * r[2] - f[2] * r[1], f[2] * r[0] - f[0] * r[2], f[0] * r[1] - f[1] * r[0]];
    const s = 1 / Math.tan(0.45), near = 0.5, far = 6000, A = (far + near) / (far - near), B = -2 * far * near / (far - near);
    const e = v => -(v[0] * eye[0] + v[1] * eye[1] + v[2] * eye[2]), m = [];
    for (let i = 0; i < 3; i++) m.push(r[i] * s / asp, u[i] * s, f[i] * A, f[i]);
    m.push(e(r) * s / asp, e(u) * s, e(f) * A + B, e(f));
    cam.axes = { f, r, u, s, asp };
    return m;
  }
  function draw() { if (!wanted) { wanted = true; requestAnimationFrame(render); } }
  function render() {
    wanted = false;
    const k = window.devicePixelRatio || 1, w = Math.round(canvas.clientWidth * k), h = Math.round(canvas.clientHeight * k);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    gl.viewport(0, 0, w, h); gl.clearColor(0.80, 0.86, 0.92, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!snow || !w || !h) return;
    matrix = camera();
    const u = n => gl.getUniformLocation(prog, n);
    gl.uniformMatrix4fv(u("m"), false, matrix); gl.uniform3fv(u("eye"), eye); gl.uniform1i(u("flatView"), cam.flat ? 1 : 0);
    for (const name of ["snow", "things", "levelRails", "items", "rails", "arrow"]) {
      const m = meshes[name];
      if (!m || !m.count) continue;
      gl.uniform1i(u("kind"), name === "snow" ? 0 : 1);
      gl.bindVertexArray(m.a); gl.drawArrays(m.lines ? gl.LINES : gl.TRIANGLES, 0, m.count);
    }
  }
  function under(ev) {          // the place on the slope under the mouse
    const b = canvas.getBoundingClientRect(), nx = (ev.clientX - b.left) / b.width * 2 - 1, ny = 1 - (ev.clientY - b.top) / b.height * 2;
    if (!snow) return null;
    if (cam.flat) {
      const x = cam.x + nx * cam.span * b.width / b.height / 2, z = cam.z + ny * cam.span / 2, y = snow.height(x, z);
      return y === null ? null : { x, y, z };
    }
    camera();
    const { f, r, u, s, asp } = cam.axes, d = [0, 1, 2].map(i => f[i] + r[i] * nx * asp / s + u[i] * ny / s);
    const l = Math.hypot(...d), at = t => [0, 1, 2].map(i => eye[i] + d[i] / l * t);
    let last = 0;
    for (let t = 1; t < 4000; t += Math.max(0.5, t * 0.01)) {
      const p = at(t), h = snow.height(p[0], p[2]);
      if (h !== null && p[1] <= h) {
        let a = last, c = t;
        for (let i = 0; i < 20; i++) { const q = (a + c) / 2, e = at(q), g = snow.height(e[0], e[2]); if (g !== null && e[1] <= g) c = q; else a = q; }
        const e = at(c); return { x: e[0], y: snow.height(e[0], e[2]) ?? e[1], z: e[2] };
      }
      last = t;
    }
    return null;
  }
  function itemAt(p) {
    let best = -1, near = 1e9;
    doc.items.forEach((it, i) => {
      const r = (it.rotation || 0) * Math.PI / 180, dx = p.x - it.x, dz = p.z - it.z;
      const s = dx * Math.sin(r) + dz * Math.cos(r), t = dx * Math.cos(r) - dz * Math.sin(r), k = M.KINDS[it.kind];
      const len = k.length ? M.size(it, "length") : M.size(it, "height") * 1.3, half = k.width ? M.size(it, "width") / 2 : 0.2;
      const slack = cam.flat ? cam.span / 120 : 1;
      const off = Math.max(-s, s - len, Math.abs(t) - half, 0);
      if (off < slack && off < near) { near = off; best = i; }
    });
    return best;
  }

  // ---- what is placed ----
  const TILE = { Snow: [0.98, 0.99, 1], Wood: [0.72, 0.5, 0.3], Metal: [0.42, 0.45, 0.5], Mark: [0.93, 0.42, 0.12] }, PICKED = [1, 0.74, 0.25];
  function rebuild() {
    built = { corners: 0, errors: [] };
    const each = {};            // corners a material: each is a model of its own in the game
    const pos = [], colours = [], lines = [];
    if (snow) doc.items.forEach((it, i) => {
      const s = new M.Shapes(snow);
      try { s.add(i + 1, it); } catch (e) { built.errors.push(e.message); return; }
      for (const [t, tile] of s.show) {
        for (const p of t) pos.push(...p);
        colours.push(i === selected ? PICKED.map((v, k) => (v + TILE[tile][k]) / 2) : TILE[tile]);
      }
      for (const r of s.rails) for (let k = 0; k + 1 < r.length; k++) lines.push(...r[k].map((v, a) => a === 1 ? v + 0.05 : v), ...r[k + 1].map((v, a) => a === 1 ? v + 0.05 : v));
      for (const [, tile] of s.show) each[tile] = (each[tile] || 0) + 3;
    });
    built.corners = Math.max(0, ...Object.values(each));
    if (built.corners > M.MAX_CORNERS) built.errors.push("there is more on it than the game can show; remove something");
    if (gl) {
      mesh("items", pos, i => colours[Math.floor(i / 3)]);
      mesh("rails", lines, [0.85, 0.2, 0.1], true);
      const arrow = [], it = doc.items[selected];
      if (it && snow) {
        const r = (it.rotation || 0) * Math.PI / 180, put = (s, t) => { const x = it.x + s * Math.sin(r) + t * Math.cos(r), z = it.z + s * Math.cos(r) - t * Math.sin(r); return [x, (snow.height(x, z) ?? 0) + 0.4, z]; };
        for (const [a, b] of [[[-9, 0], [-1, 0]], [[-1, 0], [-3, 1.5]], [[-1, 0], [-3, -1.5]]]) arrow.push(...put(...a), ...put(...b));
      }
      mesh("arrow", arrow, [0.79, 0.28, 0.06], true);
    }
    draw();
  }
  function change(edit, joined) {     // joined: goes with the last step of undo (dragging, typing)
    if (!joined) { past.push(JSON.stringify(doc)); if (past.length > 200) past.shift(); future = []; }
    edit(); saved = false; show();
  }
  function travel(from, to) {
    if (!from.length) return;
    to.push(JSON.stringify(doc)); doc = JSON.parse(from.pop()); selected = Math.min(selected, doc.items.length - 1); saved = false; show();
  }
  const round = (v, d = 2) => Number(v.toFixed(d));
  function add(kind, p) {
    const it = { kind, x: round(p.x), z: round(p.z), rotation: snow.downhill(p.x, p.z) };
    for (const [k, v] of Object.entries(M.KINDS[kind])) it[k] = v[2];
    change(() => { doc.items.push(it); selected = doc.items.length - 1; });
  }
  const remove = () => { if (selected >= 0) change(() => { doc.items.splice(selected, 1); selected = -1; }); };
  const turn = by => { const it = doc.items[selected]; if (it) change(() => { it.rotation = ((it.rotation || 0) + by + 540) % 360 - 180; }); };
  function goTo(it) { if (snow) { cam.x = it.x; cam.z = it.z; cam.y = snow.height(it.x, it.z) ?? cam.y; if (cam.flat) cam.span = Math.min(cam.span, 150); else { cam.dist = 45; cam.yaw = (it.rotation || 0) * Math.PI / 180; } draw(); } }

  // ---- panels ----
  function field(box, label, value, lo, hi, step, set) {
    const l = document.createElement("label"), i = document.createElement("input");
    l.textContent = label; i.type = "number"; i.min = lo; i.max = hi; i.step = step; i.value = value;
    let typing = false;
    i.addEventListener("input", () => { if (i.value !== "" && isFinite(i.valueAsNumber)) { change(() => set(i.valueAsNumber), typing); typing = true; } });
    i.addEventListener("change", () => { typing = false; });
    l.append(i); box.append(l);
  }
  let fieldsFor = null;
  function show() {
    rebuild();
    for (const k of ["name", "creator"]) if (document.activeElement !== $(k)) $(k).value = doc[k];
    $("level").value = doc.level ? `${LEVEL_NAMES[doc.level] || doc.level} (${doc.level})` : "open a level file";
    for (const [id, key] of [["pro", "proScores"], ["photo", "photoScores"]])
      $(id).querySelectorAll("input").forEach((i, n) => { if (document.activeElement !== i) i.value = doc[key][M.RANKS[n]]; });
    $("undo").disabled = !past.length; $("redo").disabled = !future.length;
    const list = $("list"); list.textContent = "";
    doc.items.forEach((it, i) => {
      const li = document.createElement("li"), b = document.createElement("button");
      b.textContent = `${i + 1}. ${NAMES[it.kind]}`; b.className = i === selected ? "on" : "";
      b.onclick = () => { selected = i; show(); goTo(it); };
      li.append(b); list.append(li);
    });
    $("budget").textContent = doc.items.length ? `${doc.items.length} placed, ${Math.ceil(built.corners / M.MAX_CORNERS * 100)}% of what fits.` : "Nothing yet.";
    const it = doc.items[selected];
    $("itemBox").hidden = !it;
    if (it) {
      $("itemTitle").textContent = `${selected + 1}. ${NAMES[it.kind]}`;
      const box = $("fields");
      if (fieldsFor !== it || !box.contains(document.activeElement)) {
        fieldsFor = it; box.textContent = "";
        for (const [k, [lo, hi]] of Object.entries(M.KINDS[it.kind])) field(box, SIZES[k], M.size(it, k), lo, hi, k === "curve" ? 0.05 : 0.1, v => { it[k] = v; });
        field(box, "Direction (degrees)", it.rotation || 0, -360, 360, 1, v => { it.rotation = v; });
        field(box, "Raise or lower (m)", it.lift || 0, -5, 10, 0.1, v => { it.lift = v; });
      }
      sideView(it);
    } else fieldsFor = null;
    const wrong = [...M.problems(doc), ...built.errors], ul = $("check"); ul.textContent = "";
    for (const w of wrong.slice(0, 8)) { const li = document.createElement("li"); li.textContent = w[0].toUpperCase() + w.slice(1) + "."; ul.append(li); }
    $("allGood").hidden = wrong.length > 0; $("submit").disabled = wrong.length > 0;
  }
  function sideView(it) {
    const c = $("side"), k = window.devicePixelRatio || 1, w = c.width = c.clientWidth * k, h = c.height = c.clientHeight * k, g = c.getContext("2d");
    if (!snow || !w) return;
    const css = getComputedStyle(document.documentElement), r = (it.rotation || 0) * Math.PI / 180, kinds = M.KINDS[it.kind];
    const len = kinds.length ? M.size(it, "length") : M.size(it, "height") * 1.3, from = -Math.max(15, len * 0.4), to = len + Math.max(30, len * 0.8);
    const s = new M.Shapes(snow); try { s.add(1, it); } catch { return; }
    const line = [], top = [], N = 160;
    for (let i = 0; i <= N; i++) {
      const d = from + (to - from) * i / N, x = it.x + d * Math.sin(r), z = it.z + d * Math.cos(r), y = snow.height(x, z);
      if (y !== null) line.push([d, y]);
    }
    for (const q of [...s.ride, ...s.rails.flatMap(l => l.slice(1).map((p, i) => [l[i], p]))])
      top.push(q.map(p => [(p[0] - it.x) * Math.sin(r) + (p[2] - it.z) * Math.cos(r), p[1]]));
    const ys = [...line.map(p => p[1]), ...top.flat().map(p => p[1])], lo = Math.min(...ys), hi = Math.max(...ys), pad = 8 * k;
    const scale = Math.min(w / (to - from), (h - 2 * pad) / Math.max(1, hi - lo));     // the same up as along: the true slope
    const X = d => (d - from) * scale + (w - (to - from) * scale) / 2, Y = y => h - pad - (y - lo) * scale;
    g.lineWidth = 1.5 * k; g.strokeStyle = css.getPropertyValue("--soft"); g.beginPath();
    line.forEach(([d, y], i) => i ? g.lineTo(X(d), Y(y)) : g.moveTo(X(d), Y(y))); g.stroke();
    g.strokeStyle = css.getPropertyValue("--accent"); g.beginPath();
    for (const q of top) q.forEach(([d, y], i) => i ? g.lineTo(X(d), Y(y)) : g.moveTo(X(d), Y(y)));
    g.stroke();
  }
  const say = t => { $("hello").hidden = !t; if (t) $("helloNote").textContent = t; };

  // ---- files ----
  async function openLevel(files) {
    for (const f of [...files].sort((a, b) => a.name.toLowerCase().endsWith(".gfx") ? -1 : 1)) {
      const base = f.name.replace(/\.[^.]*$/, "").toUpperCase(), ext = f.name.split(".").pop().toLowerCase();
      if (M.LATER.includes(base)) throw new Error(`${base} is a slope for events or lessons, which mountains can't use yet`);
      if (!M.LEVELS.includes(base)) throw new Error(`${f.name} isn't one of the game's levels`);
      if (ext === "gfx") {
        const next = new M.Terrain(await M.unzip(await f.arrayBuffer(), base + ".pgf"));
        if (doc.items.length && doc.level && doc.level !== base) throw new Error(`this mountain is on ${doc.level}; open ${doc.level}.gfx for it`);
        snow = next; doc.level = base; levelRails = [];
        mesh("snow", snow.tris, [1, 1, 1]); mesh("things", snow.things, [0.55, 0.5, 0.45]); mesh("levelRails", [], [0, 0, 0], true);
        cam.x = (snow.lo[0] + snow.hi[0]) / 2; cam.z = (snow.lo[2] + snow.hi[2]) / 2; cam.y = snow.height(cam.x, cam.z) ?? (snow.lo[1] + snow.hi[1]) / 2;
        cam.span = Math.max(snow.hi[2] - snow.lo[2], (snow.hi[0] - snow.lo[0]) * canvas.clientHeight / canvas.clientWidth) * 1.05;
        say(""); $("where").hidden = false;
        if (doc.items.length) goTo(doc.items[0]);
      } else if (snow && doc.level === base) {
        levelRails = M.readRails(await M.unzip(await f.arrayBuffer(), base + ".rl"));
        const l = [];
        for (const r of levelRails) for (let k = 0; k + 1 < r.length; k++) l.push(r[k][0], r[k][1] + 0.1, r[k][2], r[k + 1][0], r[k + 1][1] + 0.1, r[k + 1][2]);
        mesh("levelRails", l, [0.12, 0.35, 0.75], true);
      } else throw new Error(`open ${base}.gfx together with ${f.name}`);
    }
    show();
  }
  async function openJson(f) {
    if (f.size > M.MAX_BYTES) throw new Error("this file is too large to be a mountain");
    let next;
    try { next = JSON.parse(await f.text()); } catch { throw new Error("this isn't a mountain file"); }
    // Half-done mountains open too: only what the page can't show stops it.
    const fatal = M.problems(next).filter(p => /not a mountain file|format; this|unknown|has to be (a number|one of)|outside|the most is|are missing/.test(p));
    if (fatal.length) throw new Error(fatal[0]);
    past.push(JSON.stringify(doc)); future = []; doc = next; selected = -1; saved = true;
    if (snow && $("level").dataset.open !== doc.level) { snow = null; say(`Now open ${doc.level}.gfx, the level this mountain is on.`); $("where").hidden = true; }
    else if (!snow) say(`Now open ${doc.level}.gfx, the level this mountain is on.`);
    show();
    if (snow && doc.items.length) goTo(doc.items[0]);
  }
  const guard = f => async e => {
    const files = [...e.target.files]; e.target.value = "";
    if (!files.length) return;
    try { await f(files); if (snow) $("level").dataset.open = doc.level; } catch (x) { alert(x.message[0].toUpperCase() + x.message.slice(1) + "."); }
  };
  $("openLevel").onchange = guard(openLevel);
  $("openJson").onchange = guard(files => { if (!saved && !confirm("Leave the changes that aren't saved?")) return; return openJson(files[0]); });
  const written = () => JSON.stringify(doc, null, 1) + "\n";
  $("save").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([written()], { type: "application/json" }));
    a.download = (doc.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "mountain") + ".json";
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); saved = true;
  };
  $("submit").onclick = async () => {
    try { await navigator.clipboard.writeText(written()); } catch { alert("The mountain couldn't be copied. Save it, and paste the file's text into the form."); }
    const goals = s => `${s.low} / ${s.medium} / ${s.high}`;     // the form's fields, by their ids
    const q = new URLSearchParams({ template: "mountain.yml", title: `[Mountain] ${doc.name}`, name: doc.name,
      creator: doc.creator, level: doc.level, pro: goals(doc.proScores), photo: goals(doc.photoScores) });
    window.open(`${REPO}/issues/new?${q}`, "_blank", "noopener");
  };

  // ---- mouse and keys ----
  let drag = null;
  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("pointerdown", e => {
    if (!snow) return;
    canvas.focus(); canvas.setPointerCapture(e.pointerId);
    const p = under(e);
    if (placing && e.button === 0) { if (p) { add(placing, p); if (!e.shiftKey) pick(null); } return; }
    const hit = p && e.button === 0 && !e.shiftKey ? itemAt(p) : -1;
    if (hit !== selected && e.button === 0 && !e.shiftKey && hit >= 0) { selected = hit; show(); }
    drag = { x: e.clientX, y: e.clientY, move: e.button !== 0 || e.shiftKey, item: hit, p, first: true, far: 0 };
  });
  canvas.addEventListener("pointermove", e => {
    const p = under(e);
    $("where").textContent = p ? `x ${p.x.toFixed(1)}  z ${p.z.toFixed(1)}  height ${p.y.toFixed(1)} m` : "outside the slope";
    canvas.style.cursor = placing ? "crosshair" : p && itemAt(p) >= 0 ? "move" : "grab";
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.far += Math.abs(dx) + Math.abs(dy);
    if (drag.far < 4) return;
    drag.x = e.clientX; drag.y = e.clientY;
    if (drag.item >= 0) {
      if (p && drag.p) { const it = doc.items[drag.item], a = drag.p; change(() => { it.x = round(it.x + p.x - a.x); it.z = round(it.z + p.z - a.z); }, !drag.first); drag.first = false; }
      drag.p = p || drag.p;
    } else if (cam.flat) {
      const k = cam.span / canvas.clientHeight; cam.x -= dx * k; cam.z += dy * k; draw();
    } else if (drag.move) {
      const k = cam.dist * 0.0012, s = Math.sin(cam.yaw), c = Math.cos(cam.yaw);
      cam.x += (-dx * c + dy * s) * k; cam.z += (dx * s + dy * c) * k; cam.y = snow.height(cam.x, cam.z) ?? cam.y; draw();
    } else { cam.yaw += dx * 0.006; cam.pitch = Math.min(1.5, Math.max(0.02, cam.pitch + dy * 0.005)); draw(); }
  });
  canvas.addEventListener("pointerup", () => { if (drag && drag.far < 4 && drag.item < 0 && !drag.move && selected >= 0) { selected = -1; show(); } drag = null; });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    const k = Math.exp(Math.max(-100, Math.min(100, e.deltaY)) * 0.0016);
    if (cam.flat) {
      const b = canvas.getBoundingClientRect(), nx = (e.clientX - b.left) / b.width - 0.5, ny = 0.5 - (e.clientY - b.top) / b.height;
      const next = Math.min(6000, Math.max(20, cam.span * k)), d = cam.span - next;
      cam.x += nx * d * b.width / b.height; cam.z += ny * d; cam.span = next;
    } else cam.dist = Math.min(2500, Math.max(4, cam.dist * k));
    draw();
  }, { passive: false });
  function toggle() {
    cam.flat = !cam.flat; $("mode").textContent = cam.flat ? "3D view" : "Map";
    if (snow) { cam.y = snow.height(cam.x, cam.z) ?? cam.y; if (!cam.flat) cam.dist = Math.min(1500, Math.max(30, cam.span * 0.7)); }
    draw();
  }
  function pick(kind) { placing = kind; document.querySelectorAll("#palette button").forEach(b => b.classList.toggle("on", b.dataset.kind === kind)); }
  $("mode").onclick = toggle; $("undo").onclick = () => travel(past, future); $("redo").onclick = () => travel(future, past); $("del").onclick = remove;
  $("downhill").onclick = () => { const it = doc.items[selected]; change(() => { it.rotation = snow ? snow.downhill(it.x, it.z) : 0; }); };
  $("copy").onclick = () => { const it = { ...doc.items[selected] }; it.x = round(it.x + 6); it.z = round(it.z + 6); change(() => { doc.items.push(it); selected = doc.items.length - 1; }); };
  addEventListener("keydown", e => {
    const typing = /^(INPUT|SELECT)$/.test(document.activeElement.tagName), k = e.key.toLowerCase();
    if (typing) return;
    if (e.ctrlKey || e.metaKey) {
      if (k === "z") { e.preventDefault(); e.shiftKey ? travel(future, past) : travel(past, future); }
      else if (k === "y") { e.preventDefault(); travel(future, past); }
      return;
    }
    if (k === "escape") pick(null);
    else if (k === "delete" || k === "backspace") remove();
    else if (k === "r") turn(e.shiftKey ? -5 : 5);
    else if (k === "m") toggle();
    else if (k === "f" && doc.items[selected]) goTo(doc.items[selected]);
  });
  addEventListener("beforeunload", e => { if (!saved) e.preventDefault(); });

  for (const kind of Object.keys(M.KINDS)) {
    const b = document.createElement("button"); b.textContent = NAMES[kind]; b.dataset.kind = kind;
    b.onclick = () => pick(placing === kind ? null : kind); $("palette").append(b);
  }
  for (const [id, key] of [["pro", "proScores"], ["photo", "photoScores"]])
    M.RANKS.forEach(r => field($(id), r[0].toUpperCase() + r.slice(1), doc[key][r], 1, 10000000, 1, v => { doc[key][r] = v; }));
  for (const k of ["name", "creator"]) $(k).addEventListener("input", () => change(() => { doc[k] = $(k).value; }));
  window.mountainEditor = { openLevel, openJson, get doc() { return doc; }, cam, draw };      // for the page's own test
  start(); show();
})();
