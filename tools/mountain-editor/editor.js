/*
 * editor.js - the mountain editor's page: the view, the mouse, the panels.
 * What a mountain is and how things are shaped is in mountain.js; a blank
 * mountain's ground, its brushes and the worked-out ride are in ground.js, its
 * trees in trees.js, a real mountain's heights in survey.js, and things saved to be placed again in groups.js.
 */
"use strict";
(() => {
  const M = Mountain, G = Ground, T = Trees, R = Groups, $ = id => document.getElementById(id);
  const REPO = "https://github.com/Nico-D-eu/RE-Amped2";
  const NAMES = { jump: "Jump", tabletop: "Tabletop", roller: "Roller", quarter: "Quarter-pipe", halfpipe: "Half-pipe", box: "Box", rail: "Rail",
    gate: "Gate", fence: "Fence", lift: "Lift", banner: "Banner", snowcat: "Snowcat", snowmobile: "Snowmobile", bus: "Bus", helicopter: "Helicopter", cabin: "Cabin", lamp: "Lamp" };
  const SIZES = { length: "Length (m)", width: "Width (m)", height: "Height (m)", curve: "Curve (0 straight, 1 steep lip)", top: "Flat top (m)", endHeight: "Height at the end (m)", style: "Style", colour: "Colour", scale: "Size (1 is life-size)", reach: "Light reaches (m)" };
  const CHOICES = { colour: ["Red", "Blue", "Green", "Yellow"], banner: ["Short", "Medium", "Long"], lift: ["Chairs", "Gondolas"], lamp: ["Warm", "White", "Blue", "Red"], cabin: ["Timber", "Red", "Dark", "White"] };
  const LEVEL_NAMES = { ML1: "Millicent 1", ML2: "Millicent 2", LX1: "Laax 1", LX2: "Laax 2", BR1: "Bear Mountain 1", BR2: "Bear Mountain 2", BR3: "Bear Mountain 3", BR4: "Bear Mountain 4", BK1: "Breckenridge 1", BK2: "Breckenridge 2", AU1: "Mt. Buller 1", AU2: "Mt. Buller 2", HD1: "Mt. Hood 1", HD2: "Mt. Hood 2", NZ1: "New Zealand" };
  const blank = () => ({ format: M.FORMAT, version: M.VERSION, name: "", creator: "", type: "regular", level: "",
    proScores: { low: 10000, medium: 25000, high: 50000 }, photoScores: { low: 5000, medium: 15000, high: 30000 }, items: [] });

  let doc = blank(), snow = null, levelRails = [], placing = null, selected = -1, saved = true;
  let past = [], future = [], built = { corners: 0, errors: [] };
  // land: a blank mountain's ground (then snow is it too). tool: a brush, a
  // surface's number, trees ("tree mixed", "tree 0", "tree out"), "area", or
  // a mark: "run", "start", "finish", "photo". wood: its trees, see trees.js.
  let land = null, tool = null, line = [], mouse = null, lastRide = null;
  let wood = { forest: "ML1", list: [] };
  let hard = "Blue", bends = null;        // new jumps are this hard; bends: the pipes a line being drawn goes on from
  const DYE = { Green: "#1f8f49", Blue: "#2f6fd6", Red: "#d0282e", Black: "#23232a" };
  const brush = { radius: 30, strength: 0.4 }, run = { width: 24, depth: 1 }, tree = { density: 0.5, size: 1 };
  // What is picked: the number of an item, or [list, number] of a mark.
  const isMark = () => Array.isArray(selected);
  const picked = () => isMark() ? (selected[0] === "finish" ? doc.finish : (doc[selected[0]] || [])[selected[1]]) : doc.items[selected];
  // Things picked together with doc.items[lead]; as soon as something else is
  // picked they no longer are.
  let group = { lead: -1, rest: [] }, area = null;
  const chosen = () => isMark() || selected < 0 ? [] : [selected, ...(group.lead === selected ? group.rest.filter(i => i < doc.items.length && i !== selected) : [])];
  const several = () => { const c = chosen(); return c.length > 1 ? c.map(i => doc.items[i]) : null; };
  function choose(list) { selected = list.length ? list[0] : -1; group = { lead: selected, rest: list.slice(1) }; }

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

  // A blank mountain's ground is drawn from two pictures of it, heights and
  // surfaces, so a brush only has to change those.
  const LAND_VS = `#version 300 es
    precision highp float; precision highp int; uniform mat4 m; uniform highp sampler2D heights; uniform float step; uniform ivec2 size; out vec3 w; out vec3 vn;
    float h(ivec2 p) { return texelFetch(heights, clamp(p, ivec2(0), size), 0).r; }
    void main() {
      ivec2 p = ivec2(gl_VertexID % (size.x + 1), gl_VertexID / (size.x + 1));
      w = vec3(float(p.x) * step, h(p), float(p.y) * step);
      vn = vec3(h(p - ivec2(1, 0)) - h(p + ivec2(1, 0)), 2.0 * step, h(p - ivec2(0, 1)) - h(p + ivec2(0, 1)));
      gl_Position = m * vec4(w, 1.0);
    }`;
  const LAND_FS = `#version 300 es
    precision highp float; precision highp int; uniform sampler2D surfaces; uniform float step; uniform ivec2 size; uniform vec3 eye; uniform bool flatView; uniform bool steepness;
    uniform vec4 ring; in vec3 w; in vec3 vn; out vec4 o;
    void main() {
      vec3 n = normalize(vn);
      int s = int(texelFetch(surfaces, clamp(ivec2(w.xz / step), ivec2(0), size - 1), 0).r * 255.0 + 0.5);
      float angle = degrees(acos(clamp(n.y, 0.0, 1.0)));
      vec3 col = s == 0 ? vec3(0.95, 0.97, 1.0) : s == 1 ? vec3(0.82, 0.90, 0.98) : s == 2 ? vec3(0.55, 0.82, 0.93) : vec3(0.52, 0.47, 0.43);
      if (s == 1) col -= 0.035 * step_(fract(w.z / 3.0));
      if (steepness) {
        vec3 c = angle < 8.0 ? vec3(0.75, 0.80, 0.85) : angle < 16.0 ? vec3(0.45, 0.78, 0.50) : angle < 25.0 ? vec3(0.35, 0.62, 0.92) : angle < 35.0 ? vec3(0.90, 0.38, 0.32) : vec3(0.22, 0.22, 0.26);
        col = mix(col, c, 0.75);
      }
      float f = w.y / 10.0, d = fwidth(f), line = 1.0 - smoothstep(0.0, 1.5, abs(fract(f - 0.5) - 0.5) / max(d, 1e-5));
      col = mix(col, vec3(0.30, 0.42, 0.58), line * 0.45 * (1.0 - smoothstep(0.2, 0.5, d)));
      col *= 0.45 + 0.62 * max(dot(n, normalize(vec3(-0.45, 0.65, 0.6))), 0.0);
      if (ring.z > 0.0) {
        float r = distance(w.xz, ring.xy), e = max(fwidth(r), 0.05);
        col = mix(col, vec3(0.93, 0.42, 0.12), (1.0 - smoothstep(e, 2.5 * e, abs(r - ring.z))) + (r < ring.z ? 0.10 : 0.0));
      }
      if (!flatView) col = mix(col, vec3(0.80, 0.86, 0.92), smoothstep(500.0, 3500.0, distance(w, eye)) * 0.7);
      o = vec4(col, 1.0);
    }`.replace("step_(fract(w.z / 3.0))", "(fract(w.z / 3.0) < 0.5 ? 1.0 : 0.0)");
  let landProg, landTex = null, landIndex = null, steepness = false;
  function landPictures(box) {      // box: the points that changed, or all of it
    if (!gl) return;
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    if (!box) {
      if (landTex) { landTex.forEach(t => gl.deleteTexture(t)); gl.deleteBuffer(landIndex.b); gl.deleteVertexArray(landIndex.a); }
      landTex = [[gl.R32F, land.w, land.rows + 1, gl.FLOAT, land.h], [gl.R8, land.cols, land.rows, gl.UNSIGNED_BYTE, land.s]].map(([f, w, h, type, data]) => {
        const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, f, w, h, 0, gl.RED, type, data);
        for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
        return t; });
      const n = land.cols * land.rows, d = new Uint32Array(n * 6);
      for (let r = 0, k = 0; r < land.rows; r++) for (let c = 0; c < land.cols; c++, k += 6) { const i = r * land.w + c; d.set([i, i + land.w + 1, i + land.w, i, i + 1, i + land.w + 1], k); }
      const a = gl.createVertexArray(), b = gl.createBuffer();
      gl.bindVertexArray(a); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, d, gl.STATIC_DRAW); gl.bindVertexArray(null);
      landIndex = { a, b, count: d.length };
      return;
    }
    const [, r0, , r1] = box;       // whole rows: simpler, and quick enough
    gl.bindTexture(gl.TEXTURE_2D, landTex[0]); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, r0, land.w, r1 - r0 + 1, gl.RED, gl.FLOAT, land.h.subarray(r0 * land.w, (r1 + 1) * land.w));
    const e = Math.min(r1 + 1, land.rows);
    if (e > r0) { gl.bindTexture(gl.TEXTURE_2D, landTex[1]); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, r0, land.cols, e - r0, gl.RED, gl.UNSIGNED_BYTE, land.s.subarray(r0 * land.cols, e * land.cols)); }
  }
  function drawLand() {
    gl.useProgram(landProg);
    const u = n => gl.getUniformLocation(landProg, n), on = mouse && painting() ? [mouse.x, mouse.z, brush.radius, 0] : [0, 0, 0, 0];
    gl.uniformMatrix4fv(u("m"), false, matrix); gl.uniform3fv(u("eye"), eye); gl.uniform1i(u("flatView"), cam.flat ? 1 : 0); gl.uniform1i(u("steepness"), steepness ? 1 : 0);
    gl.uniform1f(u("step"), land.step); gl.uniform2i(u("size"), land.cols, land.rows); gl.uniform4fv(u("ring"), on);
    landTex.forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); });
    gl.uniform1i(u("heights"), 0); gl.uniform1i(u("surfaces"), 1); gl.activeTexture(gl.TEXTURE0);
    gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1);
    gl.bindVertexArray(landIndex.a); gl.drawElements(gl.TRIANGLES, landIndex.count, gl.UNSIGNED_INT, 0);
    gl.disable(gl.POLYGON_OFFSET_FILL); gl.useProgram(prog);
  }

  // Trees: one simple shape a kind, drawn once for each tree.
  const WOOD_VS = `#version 300 es
    uniform mat4 m; in vec3 p; in vec3 n; in vec4 at; in float wide; in vec3 c; out vec3 w; out vec3 vn; out vec3 vc;
    void main() { w = at.xyz + p * vec3(wide, at.w, wide); vn = n / vec3(wide, at.w, wide); vc = c * (0.8 + 0.25 * p.y); gl_Position = m * vec4(w, 1.0); }`;
  // The ones between you and what you look at are thinned out, not to be in the way.
  const WOOD_FS = FS.replace("uniform int kind;", "uniform int kind; uniform float nearer;").replace("void main() {", `void main() {
      if (!flatView && fract(dot(floor(gl_FragCoord.xy), vec2(0.5, 0.25))) > distance(w, eye) / nearer - 0.35) discard;`);
  let woodProg, woodShape = {}, woods = [], noTrees = false;
  function showWood() {
    if (!gl) return;
    for (const w of woods) { gl.deleteBuffer(w.b); gl.deleteVertexArray(w.a); }
    woods = [];
    if (!land) return;
    const kinds = {};
    for (const t of wood.list) {
      const [, , shape, high, wide, c] = T.FORESTS[wood.forest][t[0]], [x, z] = T.at(land, t), k = T.size(t), shade = 0.88 + (t[2] * 7 + t[3] * 3) % 97 / 400;
      (kinds[shape] ||= []).push(x, land.height(x, z) - 0.3, z, high * k, wide * k, ...c.map(v => v * shade));
    }
    for (const [shape, d] of Object.entries(kinds)) {
      const a = gl.createVertexArray(), b = gl.createBuffer(); gl.bindVertexArray(a);
      gl.bindBuffer(gl.ARRAY_BUFFER, woodShape[shape].b); for (const i of [0, 1]) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 24, i * 12); }
      gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(d), gl.DYNAMIC_DRAW);
      for (const [i, n, o] of [[2, 4, 0], [3, 1, 16], [4, 3, 20]]) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, 32, o); gl.vertexAttribDivisor(i, 1); }
      woods.push({ a, b, corners: woodShape[shape].n, count: d.length / 8 });
    }
    gl.bindVertexArray(null);
  }
  function drawWood() {
    if (!woods.length || noTrees) return;
    gl.useProgram(woodProg);
    const u = n => gl.getUniformLocation(woodProg, n);
    gl.uniformMatrix4fv(u("m"), false, matrix); gl.uniform3fv(u("eye"), eye); gl.uniform1i(u("flatView"), cam.flat ? 1 : 0); gl.uniform1i(u("kind"), 1); gl.uniform1f(u("nearer"), cam.dist * 0.75);
    for (const w of woods) { gl.bindVertexArray(w.a); gl.drawArraysInstanced(gl.TRIANGLES, 0, w.corners, w.count); }
    gl.useProgram(prog);
  }

  function start() {
    if (!gl) { $("helloNote").textContent = "This browser has no WebGL 2, which the editor needs."; return; }
    const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
    prog = gl.createProgram();
    gl.attachShader(prog, make(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, make(gl.FRAGMENT_SHADER, FS));
    ["p", "n", "c"].forEach((a, i) => gl.bindAttribLocation(prog, i, a));
    gl.linkProgram(prog); gl.enable(gl.DEPTH_TEST);
    landProg = gl.createProgram();
    gl.attachShader(landProg, make(gl.VERTEX_SHADER, LAND_VS)); gl.attachShader(landProg, make(gl.FRAGMENT_SHADER, LAND_FS));
    gl.linkProgram(landProg);
    if (!gl.getProgramParameter(landProg, gl.LINK_STATUS)) throw new Error("the ground can't be drawn: " + gl.getProgramInfoLog(landProg));
    woodProg = gl.createProgram();
    gl.attachShader(woodProg, make(gl.VERTEX_SHADER, WOOD_VS)); gl.attachShader(woodProg, make(gl.FRAGMENT_SHADER, WOOD_FS));
    ["p", "n", "at", "wide", "c"].forEach((a, i) => gl.bindAttribLocation(woodProg, i, a)); gl.linkProgram(woodProg);
    if (!gl.getProgramParameter(woodProg, gl.LINK_STATUS)) throw new Error("trees can't be drawn: " + gl.getProgramInfoLog(woodProg));
    for (const [name, corners] of Object.entries(T.shapes())) {
      const d = [];
      corners.forEach((p, i) => { const [a, b, c] = corners.slice(i - i % 3, i - i % 3 + 3), v = [0, 1, 2].map(k => b[k] - a[k]), w = [0, 1, 2].map(k => c[k] - a[k]);
        const n = [v[1] * w[2] - v[2] * w[1], v[2] * w[0] - v[0] * w[2], v[0] * w[1] - v[1] * w[0]], l = Math.hypot(...n) || 1; d.push(...p, ...n.map(q => q / l)); });
      const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(d), gl.STATIC_DRAW); woodShape[name] = { b, n: corners.length };
    }
    gl.useProgram(prog);
    new ResizeObserver(draw).observe(canvas);
  }
  function mesh(name, positions, colour, lines, normals) {     // colour: [r,g,b] or a function of the corner's number
    const old = meshes[name];
    if (old) { gl.deleteBuffer(old.b); gl.deleteVertexArray(old.a); }
    const count = positions.length / 3, data = new Float32Array(count * 9);
    for (let i = 0; i < count; i++) {
      const t = i - i % 3, c = typeof colour === "function" ? colour(i) : colour;
      let n = [0, 1, 0];
      if (normals && normals[i]) n = normals[i];
      else if (!lines) {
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
  const across = () => land ? { r: [0, -1], u: [1, 0] } : { r: [1, 0], u: [0, 1] };      // the map's right and up
  function camera() {
    const asp = canvas.width / canvas.height || 1;
    if (cam.flat) {       // from above: north up, or uphill up on a blank mountain
      const w = cam.span * asp / 2, h = cam.span / 2, { r, u } = across();
      return [r[0] / w, u[0] / h, 0, 0, 0, 0, -1 / 4000, 0, r[1] / w, u[1] / h, 0, 0,
        -(cam.x * r[0] + cam.z * r[1]) / w, -(cam.x * u[0] + cam.z * u[1]) / h, cam.y / 4000, 1];
    }
    const cp = Math.cos(cam.pitch), f = [Math.sin(cam.yaw) * cp, -Math.sin(cam.pitch), Math.cos(cam.yaw) * cp];
    eye = [cam.x - f[0] * cam.dist, cam.y - f[1] * cam.dist, cam.z - f[2] * cam.dist];
    const r = [Math.cos(cam.yaw), 0, -Math.sin(cam.yaw)], u = [f[1] * r[2] - f[2] * r[1], f[2] * r[0] - f[0] * r[2], f[0] * r[1] - f[1] * r[0]];
    const s = 1 / Math.tan(0.45), near = 0.5, far = 9000, A = (far + near) / (far - near), B = -2 * far * near / (far - near);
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
    if (land) { drawLand(); drawWood(); }
    const u = n => gl.getUniformLocation(prog, n);
    gl.uniformMatrix4fv(u("m"), false, matrix); gl.uniform3fv(u("eye"), eye); gl.uniform1i(u("flatView"), cam.flat ? 1 : 0);
    for (const name of [...(land ? [] : ["snow", "things", "levelRails"]), "items", "rails", "marks", "arrow", "bends"]) {
      const m = meshes[name];
      if (!m || !m.count) continue;
      gl.uniform1i(u("kind"), name === "snow" ? 0 : 1);
      gl.bindVertexArray(m.a); gl.drawArrays(m.lines ? gl.LINES : gl.TRIANGLES, 0, m.count);
    }
  }
  function under(ev, beside) {  // the place on the slope under the mouse; beside: on the map, off the slope will do
    const b = canvas.getBoundingClientRect(), nx = (ev.clientX - b.left) / b.width * 2 - 1, ny = 1 - (ev.clientY - b.top) / b.height * 2;
    if (!snow) return null;
    if (cam.flat) {
      const { r, u } = across(), p = nx * cam.span * b.width / b.height / 2, q = ny * cam.span / 2;
      const x = cam.x + p * r[0] + q * u[0], z = cam.z + p * r[1] + q * u[1], y = snow.height(x, z);
      return y === null && !beside ? null : { x, y, z };
    }
    camera();
    const { f, r, u, s, asp } = cam.axes, d = [0, 1, 2].map(i => f[i] + r[i] * nx * asp / s + u[i] * ny / s);
    const l = Math.hypot(...d), at = t => [0, 1, 2].map(i => eye[i] + d[i] / l * t);
    let last = 0;
    for (let t = 1; t < 6000; t += Math.max(0.5, t * 0.01)) {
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
  function beside(l, p) {        // how far p is from a line
    let least = 1e9;
    for (let i = 0; i + 1 < l.length; i++) {
      const [ax, az] = l[i], dx = l[i + 1][0] - ax, dz = l[i + 1][1] - az, t = limit(((p.x - ax) * dx + (p.z - az) * dz) / (dx * dx + dz * dz || 1), 0, 1);
      least = Math.min(least, Math.hypot(p.x - ax - t * dx, p.z - az - t * dz));
    }
    return least;
  }
  function itemAt(p) {
    let best = -1, near = 1e9;
    if (land) for (const [list, i, q] of marks()) {
      const off = Math.hypot(p.x - q.x, p.z - q.z) - Math.max(3, cam.flat ? cam.span / 90 : cam.dist / 60);
      if (off < 0 && off - 1 < near) { near = off - 1; best = [list, i]; }
    }
    doc.items.forEach((it, i) => {
      const r = (it.rotation || 0) * Math.PI / 180, dx = p.x - it.x, dz = p.z - it.z;
      const s = dx * Math.sin(r) + dz * Math.cos(r), t = dx * Math.cos(r) - dz * Math.sin(r), k = M.KINDS[it.kind];
      if (it.points) {
        const off = Math.max(0, beside(M.pipeLine(it)[0], p) - (k.width ? M.size(it, "width") / 2 : 0.2));
        if (off < (cam.flat ? cam.span / 120 : 1 + cam.dist / 150) && off < near) { near = off; best = i; }
        return;
      }
      const len = k.length ? M.size(it, "length") : it.kind === "quarter" ? M.size(it, "height") * 1.3 : 0.5;
      const half = k.width ? M.size(it, "width") / 2 : k.scale ? 2.5 * M.size(it, "scale") : it.kind === "lift" ? 3 : 0.2, slack = cam.flat ? cam.span / 120 : 1 + cam.dist / 150;
      const off = Math.max(-s, s - len, Math.abs(t) - half, 0);
      if (off < slack && off < near) { near = off; best = i; }
    });
    return best;
  }

  // ---- what is placed ----
  // Stand-ins for the game's own models: a box of about their size, width,
  // height, length and how far its middle is before the model's own.
  const STAND_IN = { snowcat: [7, 4.5, 9.6, 1.3, [0.75, 0.7, 0.15]], snowmobile: [3.8, 3.6, 9, 1.7, [0.15, 0.25, 0.5]], bus: [4.6, 5.7, 20, -6.2, [0.25, 0.4, 0.62]],
    helicopter: [4, 4, 13, 0, [0.45, 0.2, 0.4]] };
  const LIGHT = [[1, 0.8, 0.4], [0.9, 0.95, 1], [0.45, 0.66, 1], [1, 0.42, 0.34]];
  function standIn(s, put) {
    for (const [[x, y, z], , , colour] of s.lamps)
      for (const [a, b] of [[1, 0], [0, 1]]) { const p = [[-a, 0, -b], [a, 0, b], [a, -0.5, b], [-a, -0.5, -b]].map(q => [x + q[0] * 0.5, y + q[1], z + q[2] * 0.5]); put([p[0], p[1], p[2]], LIGHT[colour - 1]); put([p[0], p[2], p[3]], LIGHT[colour - 1]); }
    for (const [kind, [x, y, z], turn, k, nx, nz] of s.objects) {
      const r = turn * Math.PI / 180, [w, h, l, off, c] = STAND_IN[kind];
      const ny = Math.sqrt(1 - nx * nx - nz * nz);          // the way up there; turned as src/mountain.c does
      const at = (a, b, d) => { const A = a * Math.cos(r) + d * Math.sin(r), D = -a * Math.sin(r) + d * Math.cos(r), q = (A * nx + D * nz) / (1 + ny); return [x + (A + b * nx - q * nx) * k, y + (b * ny - A * nx - D * nz) * k, z + (D + b * nz - q * nz) * k]; };
      const p = [[-w / 2, 0, -l / 2], [w / 2, 0, -l / 2], [w / 2, 0, l / 2], [-w / 2, 0, l / 2], [-w / 2, h, -l / 2], [w / 2, h, -l / 2], [w / 2, h, l / 2], [-w / 2, h, l / 2]].map(([a, b, d]) => at(a, b, d + off));
      for (const [a, b, d, e] of [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7]]) { put([p[a], p[b], p[d]], c); put([p[a], p[d], p[e]], c); }
    }
  }
  const marks = () => [...(doc.starts || []).map((s, i) => ["starts", i, s]), ...(doc.finish ? [["finish", 0, doc.finish]] : []), ...(doc.photos || []).map((p, i) => ["photos", i, p])];
  const turned = (p, s, t) => { const r = (p.rotation || 0) * Math.PI / 180; return [p.x + s * Math.sin(r) + t * Math.cos(r), p.z + s * Math.cos(r) - t * Math.sin(r)]; };
  function drawMarks() {
    if (!snow) return;
    const some = chosen(), pos = [], col = [], put = (t, c) => { for (const p of t) pos.push(...p); col.push(c); };
    const on = (x, z, up = 0.6) => [x, (land ? land.height(limit(x, 0, land.wide), limit(z, 0, land.long)) : snow.height(x, z) ?? 0) + up, z];
    const band = (points, wide, c, up = 0.6) => {         // a ribbon on the snow
      for (let i = 0; i + 1 < points.length; i++) {
        const [a, b] = [points[i], points[i + 1]], n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 8)), l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, sx = -(b[1] - a[1]) / l * wide / 2, sz = (b[0] - a[0]) / l * wide / 2;
        for (let k = 0; k < n; k++) {
          const p = t => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], u = p(k / n), v = p((k + 1) / n), q = [on(u[0] + sx, u[1] + sz, up), on(v[0] + sx, v[1] + sz, up), on(v[0] - sx, v[1] - sz, up), on(u[0] - sx, u[1] - sz, up)];
          put([q[0], q[1], q[2]], c); put([q[0], q[2], q[3]], c);
        }
      }
    };
    const post = (x, z, h, r, c) => { const g = on(x, z, -1); for (let k = 0; k < 4; k++) { const a = Math.PI / 2 * k + 0.8, b = a + Math.PI / 2, A = [Math.cos(a) * r, Math.sin(a) * r], B = [Math.cos(b) * r, Math.sin(b) * r];
      put([[x + A[0], g[1], z + A[1]], [x + B[0], g[1], z + B[1]], [x + B[0], g[1] + h, z + B[1]]], c); put([[x + A[0], g[1], z + A[1]], [x + B[0], g[1] + h, z + B[1]], [x + A[0], g[1] + h, z + A[1]]], c); } };
    if (area) band([[area[0], area[1]], [area[2], area[1]], [area[2], area[3]], [area[0], area[3]], [area[0], area[1]]], cam.flat ? cam.span / 300 : cam.dist / 200, PICKED);
    const same = (l, i) => isMark() && selected[0] === l && selected[1] === i, big = Math.max(1, cam.flat ? cam.span / 450 : cam.dist / 280);
    if (land && T.NIGHTS.includes(doc.level)) for (const it of doc.items) if (it.kind === "lamp") {        // where its light ends
      const [x, z] = turned(it, 0.15 * M.size(it, "height"), 0), ring = Array.from({ length: 19 }, (_, k) => [x + Math.cos(k * Math.PI / 9) * M.size(it, "reach"), z + Math.sin(k * Math.PI / 9) * M.size(it, "reach")]);
      band(ring, 0.5 * big, LIGHT[M.size(it, "colour") - 1].map(v => v * 0.85));
    }
    for (const r of doc.runs || []) band(G.curve(r, 8), 1.6 * big, [0.15, 0.45, 0.85]);
    if (land && big > 1.5) doc.items.forEach((it, i) => { if (it.kind !== "lift") { post(it.x, it.z, 5 * big, 0.35 * big, some.includes(i) ? PICKED : [0.95, 0.55, 0.2]); } });     // small from here: a pin
    if (line.length && tool === "pipe") {
      const it = pipeOf([...line, ...(mouse && Math.hypot(mouse.x - line[line.length - 1][0], mouse.z - line[line.length - 1][1]) > 4 ? [[mouse.x, mouse.z]] : [])]);
      if (it) {
        const [l, rights] = M.pipeLine(it), w = M.size(it, "width") / 2, c = M.problems({ ...doc, items: [it] }).some(q => q.includes("(halfpipe)")) ? [0.85, 0.15, 0.12] : PICKED;
        band(l, 0.6 * big, c); for (const t of [-w, w]) band(l.map(([x, z], k) => [x + rights[k][0] * t, z + rights[k][2] * t]), 1.2 * big, c);
      } else post(...line[0], 4, 0.5 * big, PICKED);
    } else if (line.length) band(G.curve(mouse && tool === "run" ? [...line, [mouse.x, mouse.z]] : line, 8), 2 * big, PICKED);
    for (const [l, i, m] of marks()) {
      const c = same(l, i) ? PICKED : l === "starts" ? [0.12, 0.62, 0.28] : l === "finish" ? [0.8, 0.15, 0.15] : [0.55, 0.25, 0.7];
      if (l === "starts") {
        post(m.x, m.z, 7, 0.3, c); band([turned(m, 0, 0), turned(m, 14 * big, 0)], 2.4 * big, c, 1);
        const tip = turned(m, 20 * big, 0), a = turned(m, 13 * big, 3 * big), b = turned(m, 13 * big, -3 * big); put([on(...tip, 1), on(...a, 1), on(...b, 1)], c);
      } else if (l === "finish") {
        const w = (m.width || 60) / 2, n = m.length || 40; band([turned(m, 0, -w), turned(m, n, -w), turned(m, n, w), turned(m, 0, w), turned(m, 0, -w)], 1.4 * big, c);
        for (const t of [-w, w]) post(...turned(m, 0, t), 7, 0.35, c); post(m.x, m.z, 4, 0.3, c);
      } else { post(m.x, m.z, 3, 0.35, c); band([[m.x - 2 * big, m.z], [m.x + 2 * big, m.z]], 4 * big, c); }
    }
    if (gl) mesh("marks", pos, i => col[Math.floor(i / 3)]);
  }
  const TILE = { Green: [0.12, 0.56, 0.29], Blue: [0.18, 0.44, 0.84], Red: [0.82, 0.16, 0.18], Black: [0.14, 0.14, 0.16], Snow: [0.98, 0.99, 1], Wood: [0.72, 0.5, 0.3], Metal: [0.42, 0.45, 0.5], Mark: [0.93, 0.42, 0.12],
    ClothRed: [0.77, 0.12, 0.14], ClothBlue: [0.12, 0.31, 0.71], ClothGreen: [0.11, 0.51, 0.26], ClothYellow: [0.94, 0.72, 0.12], Timber: [0.5, 0.33, 0.2], Barn: [0.55, 0.16, 0.13], Tarred: [0.25, 0.2, 0.18], White: [0.9, 0.9, 0.91], Glass: [0.17, 0.24, 0.32], Stone: [0.48, 0.47, 0.46], Roof: [0.98, 0.99, 1] }, PICKED = [1, 0.74, 0.25];
  function rebuild() {
    built = { corners: 0, ride: 0, errors: [] };
    const each = {};            // corners a material: each is a model of its own in the game
    const pos = [], colours = [], lines = [], smooth = [], some = chosen();
    if (snow) doc.items.forEach((it, i) => {
      const s = new M.Shapes(snow);
      try { s.add(i + 1, it); } catch (e) { built.errors.push(e.message); return; }
      built.ride += s.ride.length;
      for (const [t, n] of s.piled) {
        t.forEach((p, k) => { smooth[pos.length / 3] = n[k]; pos.push(...p); });
        colours.push(some.includes(i) ? PICKED.map((v, k) => (v + TILE.Snow[k]) / 2) : TILE.Snow);
      }
      for (const [t, tile] of s.show) {
        for (const p of t) pos.push(...p);
        colours.push(some.includes(i) ? PICKED.map((v, k) => (v + TILE[tile][k]) / 2) : TILE[tile]);
      }
      standIn(s, (t, c) => { for (const p of t) pos.push(...p); colours.push(some.includes(i) ? PICKED.map((v, k) => (v + c[k]) / 2) : c); });
      for (const r of s.rails) for (let k = 0; k + 1 < r.length; k++) lines.push(...r[k].map((v, a) => a === 1 ? v + 0.05 : v), ...r[k + 1].map((v, a) => a === 1 ? v + 0.05 : v));
      for (const [, tile] of s.show) each[tile] = (each[tile] || 0) + 3;
    });
    built.corners = Math.max(0, ...Object.values(each));
    if (built.corners > M.MAX_CORNERS || built.ride > M.MAX_RIDE) built.errors.push("there is more on it than the game can show; remove something");
    if (gl) {
      mesh("items", pos, i => colours[Math.floor(i / 3)], false, smooth);
      mesh("rails", lines, [0.85, 0.2, 0.1], true);
      drawMarks(); showWood();
      const arrow = [], it = isMark() ? null : doc.items[selected], dots = [];
      if (it && it.kind === "halfpipe" && chosen().length === 1) for (const [x, z] of bendsOf(it)) {
        const y = (snow.height(x, z) ?? 0) + 1.2, ring = Array.from({ length: 13 }, (_, k) => [x + 1.6 * Math.cos(k * Math.PI / 6), y, z + 1.6 * Math.sin(k * Math.PI / 6)]);
        for (let k = 0; k < 12; k++) dots.push(x, y, z, ...ring[k + 1], ...ring[k]);
      }
      mesh("bends", dots, [0.79, 0.28, 0.06]);
      if (it && snow) {
        const r = (it.rotation || 0) * Math.PI / 180, put = (s, t) => { const x = it.x + s * Math.sin(r) + t * Math.cos(r), z = it.z + s * Math.cos(r) - t * Math.sin(r); return [x, (snow.height(x, z) ?? 0) + 0.4, z]; };
        for (const [a, b] of [[[-9, 0], [-1, 0]], [[-1, 0], [-3, 1.5]], [[-1, 0], [-3, -1.5]]]) arrow.push(...put(...a), ...put(...b));
      }
      mesh("arrow", arrow, [0.79, 0.28, 0.06], true);
    }
    draw();
  }
  // A step of undo: the mountain as text, and with a brush the piece of
  // ground it changed, as that was.
  const step = piece => ({ doc: JSON.stringify(doc), piece, land, wood });
  function remember(piece) { past.push(step(piece)); if (past.length > 120) past.shift(); future = []; saved = false; keep(); }
  function change(edit, joined) {     // joined: goes with the last step of undo (dragging, typing)
    if (!joined) remember(null);
    edit(); saved = false; keep(); show();
  }
  function travel(from, to) {
    const s = from.pop();
    if (!s) return;
    const other = s.land !== land;
    to.push(step(s.piece ? land.cut(s.piece.rect) : null));
    doc = JSON.parse(s.doc); land = s.land; wood = s.wood; group.lead = -1;
    if (land) snow = land; else if (other) snow = null;
    if (s.piece) land.paste(s.piece);
    if (land && (other || s.piece)) landPictures(other ? null : s.piece.rect);
    selected = isMark() || selected >= doc.items.length ? -1 : selected; saved = false; keep(); show();
  }
  const round = (v, d = 2) => Number(v.toFixed(d));
  function add(kind, p) {
    const it = { kind, x: round(p.x), z: round(p.z), rotation: snow.downhill(p.x, p.z) };
    if (kind === "lift" || kind === "banner") it.rotation = (it.rotation + 360) % 360 - 180;      // a lift goes up; a banner faces who comes down
    for (const [k, v] of Object.entries(M.KINDS[kind])) it[k] = v[2];
    if (M.GRADED[kind]) Object.assign(it, M.GRADED[kind][hard]);
    change(() => { doc.items.push(it); selected = doc.items.length - 1; fell([it]); });
  }
  const remove = () => {
    if (isMark()) { const [l, i] = selected; if (l !== "finish") change(() => { doc[l].splice(i, 1); selected = -1; }); }
    else if (selected >= 0) { const out = chosen(); change(() => { doc.items = doc.items.filter((_, i) => !out.includes(i)); selected = -1; }); }
  };
  const turn = by => { const all = several(); if (all) { change(() => R.rotate(all, by), wheeling("turn")); return; } const it = picked(); if (it && !(isMark() && selected[0] === "photos")) change(() => { it.rotation = ((it.rotation || 0) + by + 540) % 360 - 180; }, wheeling("turn")); };
  // Turns of the wheel that follow each other are one step of undo.
  let wheelTime = 0, wheelDid = ""; const wheeling = what => { const now = performance.now(), same = now - wheelTime < 700 && what === wheelDid; wheelTime = now; wheelDid = what; return same; };
  const limit = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  function grow(k) {
    const it = picked(); if (!it) return;
    if (selected[0] === "finish") change(() => { it.width = round(limit((it.width || 60) * k, 10, 400), 1); it.length = round(limit((it.length || 40) * k, 10, 400), 1); }, wheeling("grow"));
    else if (!isMark()) change(() => {
      const all = several(); if (all) R.spread(all, k);
      else for (const [n, [lo, hi]] of Object.entries(M.KINDS[it.kind])) if (n !== "curve" && !(["length", "endHeight"].includes(n) && it.points) && !M.WHOLE.includes(n) && !(it.kind === "lift" && n === "height")) it[n] = round(limit(M.size(it, n) * k, lo, hi));
    }, wheeling("grow"));
  }
  const tilt = by => { const all = chosen().map(i => doc.items[i]).filter(it => M.TILTED.includes(it.kind)); if (all.length) change(() => { for (const it of all) it.pitch = limit((it.pitch || 0) + by, -30, 30); }, wheeling("tilt")); };
  const raise = by => { const all = chosen().map(i => doc.items[i]); if (all.length) change(() => { for (const it of all) it.lift = round(limit((it.lift || 0) + by, -5, 10)); }, wheeling("raise")); };

  // ---- half-pipes along a line ----
  // The points it goes through, on the slope. A straight one has two.
  function bendsOf(it) {
    const r = (it.rotation || 0) * Math.PI / 180;
    return [[0, 0], ...(it.points || [[M.size(it, "length"), 0]])].map(([s, t]) => [it.x + s * Math.sin(r) + t * Math.cos(r), it.z + s * Math.cos(r) - t * Math.sin(r)]);
  }
  function lay(it, points) {              // it goes through these from now on
    const [a, b] = points, rotation = round(Math.atan2(b[0] - a[0], b[1] - a[1]) * 180 / Math.PI, 1), r = rotation * Math.PI / 180;
    it.x = round(a[0]); it.z = round(a[1]); it.rotation = rotation; delete it.length;
    it.points = points.slice(1).map(([x, z]) => { const dx = x - it.x, dz = z - it.z; return [round(dx * Math.sin(r) + dz * Math.cos(r)), round(dx * Math.cos(r) - dz * Math.sin(r))]; });
    return it;
  }
  const spaced = l => l.filter((p, i) => !i || Math.hypot(p[0] - l[i - 1][0], p[1] - l[i - 1][1]) >= 4);
  // The end of a pipe that is near: [its number, is it the lower end, the place].
  function endNear(p, not = []) {
    let best = null, near = cam.flat ? Math.max(8, cam.span / 60) : 8;
    doc.items.forEach((it, i) => {
      if (it.kind !== "halfpipe" || not.includes(i)) return;
      const l = bendsOf(it);
      for (const [q, last] of [[l[0], false], [l[l.length - 1], true]]) { const d = Math.hypot(q[0] - p.x, q[1] - p.z); if (d < near) { near = d; best = [i, last, q]; } }
    });
    return best;
  }
  // The pipe a drawn line makes, with those it is joined to at its ends.
  function pipeOf(l) {
    const [from, to] = bends || [];
    let all = l.slice(), like = null;
    for (const [end, front] of [[from, true], [to, false]]) if (end) {
      const it = doc.items[end[0]], own = bendsOf(it); like ||= it;
      if (front) all = [...(end[1] ? own : own.reverse()), ...all.slice(1)]; else all = [...all.slice(0, -1), ...(end[1] ? own.reverse() : own)];
    }
    all = spaced(all); if (all.length < 2) return null;
    const a = all[0], b = all[all.length - 1];
    if ((snow.height(...a) ?? 0) < (snow.height(...b) ?? 0)) all.reverse();          // it is ridden downhill
    const it = { kind: "halfpipe", ...(like ? { ...like } : { width: limit($("pipeWidth").valueAsNumber || 16, 8, 40), height: limit($("pipeHeight").valueAsNumber || 4, 1, 8) }) };
    return lay(it, all);
  }
  function drawPipe(p) {
    if (!p) return;
    if (!line.length) { const end = endNear(p); bends = [end, null]; line = [end ? end[2].slice() : [p.x, p.z]]; }
    else {
      const last = line[line.length - 1];
      if (Math.hypot(last[0] - p.x, last[1] - p.z) < 4) { if (line.length > 1) endPipe(); return; }        // on the last one again
      const end = endNear(p, bends[0] ? [bends[0][0]] : []);
      if (end) { line.push(end[2].slice()); bends[1] = end; endPipe(); return; }
      line.push([p.x, p.z]);
    }
    pipeHelp(); drawMarks(); draw();
  }
  function endPipe() {
    const it = pipeOf(line), out = (bends || []).filter(Boolean).map(e => e[0]); line = []; bends = null;
    if (!it) { use(null); return; }
    change(() => { doc.items = doc.items.filter((_, i) => !out.includes(i)); doc.items.push(it); fell([it]); });
    use(null); selected = doc.items.length - 1; group.lead = -1; show();
  }
  function pipeHelp() {
    $("pipeSays").textContent = !line.length ? "Click where it starts. At the end of another half-pipe it goes on from that one." : line.length === 1 ? "Click the next points it follows." : "Click on, or click the last point again (or press Enter) to end it there. The end of another half-pipe links the two. Red: too sharp a turn.";
  }
  // Which point of the picked pipe is under the mouse.
  function bendAt(p) {
    const it = isMark() || chosen().length !== 1 ? null : doc.items[selected]; if (!it || it.kind !== "halfpipe") return -1;
    let best = -1, near = cam.flat ? Math.max(2.5, cam.span / 90) : Math.max(2.5, cam.dist / 45);
    bendsOf(it).forEach(([x, z], k) => { const d = Math.hypot(x - p.x, z - p.z); if (d < near) { near = d; best = k; } });
    return best;
  }

  function addGroup(g, p) {
    const items = R.put(g, p.x, p.z, snow.downhill(p.x, p.z)).filter(it => land || !M.OWN_GROUND.includes(it.kind));
    if (!items.length) { alert("Lifts and lamps need a blank mountain."); return; }
    change(() => { const n = doc.items.length; doc.items.push(...items); choose(items.map((_, i) => n + i)); fell(items); });
  }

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
  function choice(box, label, names, value, set) {
    const l = document.createElement("label"), s = document.createElement("select"); l.textContent = label;
    names.forEach((n, i) => { const o = document.createElement("option"); o.value = i + 1; o.textContent = n; s.append(o); });
    s.value = value; s.onchange = () => change(() => set(Number(s.value))); l.append(s); box.append(l);
  }
  let fieldsFor = null;
  const MARK_NAMES = { starts: "Start", finish: "Finish", photos: "Photographer" };
  function showLand() {
    document.body.classList.toggle("blank", !!land);
    const m = isMark() ? picked() : null, box = $("markBox"); box.hidden = !m;
    if (m) {
      const [l, i] = selected; $("markTitle").textContent = MARK_NAMES[l] + (l === "finish" ? "" : ` ${i + 1}`); $("markDel").hidden = l === "finish";
      const f = $("markFields");
      if (!f.contains(document.activeElement)) {
        f.textContent = "";
        if (l !== "photos") field(f, "Direction (degrees)", m.rotation || 0, -360, 360, 1, v => { m.rotation = v; });
        if (l === "finish") { field(f, "Width (m)", m.width || 60, 10, 400, 1, v => { m.width = v; }); field(f, "Length (m)", m.length || 40, 10, 400, 1, v => { m.length = v; }); }
      }
      $("markHint").textContent = l === "starts" ? "Riders drop in here, facing the arrow." : l === "finish" ? "A ride ends inside the red frame." : "Stands here and films the run. If there are fewer than eight, the rest stand beside your runs.";
    }
    if (!land) { $("ride").hidden = true; return; }
    $("marksList").textContent = `${(doc.starts || []).length} start, ${(doc.runs || []).length} run line${(doc.runs || []).length === 1 ? "" : "s"}, ${(doc.photos || []).length} photographers`;
    $("dropRun").disabled = $("lightRuns").disabled = !(doc.runs || []).length;
    $("lampNote").hidden = T.NIGHTS.includes(doc.level) || !doc.items.some(it => it.kind === "lamp");
    $("sky").value = doc.level; $("forest").value = wood.forest; $("cut").disabled = $("clearWay").disabled = !wood.list.length;
    $("treeCount").textContent = wood.list.length ? `${wood.list.length} trees${wood.list.length >= T.MAX ? ", the most there can be" : ""}.` : "No trees yet.";
    if (!$("ride").hidden) preview();
  }
  function show() {
    rebuild();
    for (const k of ["name", "creator", "credit"]) if (document.activeElement !== $(k)) $(k).value = doc[k] || "";
    $("creditBox").hidden = !("credit" in doc);
    $("level").value = land ? "Blank mountain" : doc.level ? `${LEVEL_NAMES[doc.level] || doc.level} (${doc.level})` : "open a level file";
    for (const [id, key] of [["pro", "proScores"], ["photo", "photoScores"]])
      $(id).querySelectorAll("input").forEach((i, n) => { if (document.activeElement !== i) i.value = doc[key][M.RANKS[n]]; });
    $("undo").disabled = !past.length; $("redo").disabled = !future.length;
    const list = $("list"), some = chosen(); list.textContent = "";
    doc.items.forEach((it, i) => {
      const li = document.createElement("li"), b = document.createElement("button");
      if (M.GRADED[it.kind]) { const d = document.createElement("span"); d.className = "dot"; d.style.setProperty("--c", DYE[M.grade(it)]); b.append(d); }
      b.append(`${i + 1}. ${NAMES[it.kind]}`); b.className = some.includes(i) ? "on" : "";
      b.onclick = e => { if (e.ctrlKey || e.metaKey) { both(i); show(); } else { selected = i; group.lead = -1; show(); goTo(it); } };
      li.append(b); list.append(li);
    });
    $("budget").textContent = doc.items.length ? `${doc.items.length} placed, ${Math.ceil(Math.max(built.corners / M.MAX_CORNERS, built.ride / M.MAX_RIDE) * 100)}% of what fits.` : "Nothing yet.";
    const it = isMark() || some.length > 1 ? null : doc.items[selected];
    showLand();
    $("groupBox").hidden = some.length < 2; $("groupTitle").textContent = `${some.length} things picked`;
    $("itemBox").hidden = !it;
    if (it) {
      $("itemTitle").textContent = `${selected + 1}. ${NAMES[it.kind]}`;
      const box = $("fields"), graded = !!M.GRADED[it.kind]; $("gradeText").hidden = !graded; $("bendHint").hidden = it.kind !== "halfpipe";
      if (graded) { const d = document.createElement("span"); d.className = "dot"; d.style.setProperty("--c", DYE[M.grade(it)]); $("gradeText").replaceChildren(d, `${M.grade(it)}: the lip is ${Math.round(M.steepness(it))}° steep, ${M.size(it, "height").toFixed(1)} m high.`); }
      if (fieldsFor !== it || !box.contains(document.activeElement)) {
        fieldsFor = it; box.textContent = "";
        for (const [k, [lo, hi]] of Object.entries(M.KINDS[it.kind])) {
          if (["length", "endHeight"].includes(k) && it.points) continue;
          if (M.WHOLE.includes(k)) choice(box, SIZES[k], CHOICES[it.kind === "banner" ? k === "style" ? "banner" : k : it.kind], M.size(it, k), v => { it[k] = v; });
          else field(box, SIZES[k], M.size(it, k), lo, hi, k === "curve" ? 0.05 : 0.1, v => { it[k] = v; });
        }
        if (it.kind === "rail") {
          const fall = () => { const r = (it.rotation || 0) * Math.PI / 180, long = M.railLong(it), a = snow && snow.height(it.x, it.z), b = snow && snow.height(it.x + long * Math.sin(r), it.z + long * Math.cos(r)); return typeof a === "number" && typeof b === "number" ? (a - b) / long : undefined; };
          choice(box, "Shape", M.SHAPES, M.shapeOf(it) + 1, v => { M.shaped(it, v - 1, M.railLong(it), fall()); fieldsFor = null; });
          if (it.points) field(box, SIZES.length, round(M.railLong(it), 1), 4, 100, 1, v => { M.shaped(it, M.shapeOf(it), v, fall()); });
        }
        if (M.TILTED.includes(it.kind)) field(box, "Pitch (degrees)", it.pitch || 0, -30, 30, 1, v => { it.pitch = v; });
        field(box, "Direction (degrees)", it.rotation || 0, -360, 360, 1, v => { it.rotation = v; });
        field(box, "Raise or lower (m)", it.lift || 0, -5, 10, 0.1, v => { it.lift = v; });
      }
      sideView(it);
    } else fieldsFor = null;
    const wrong = [...M.problems(land ? { ...doc, ground: { ...doc.ground, heights: "AAAA", surfaces: "AAAA" } } : doc), ...built.errors], ul = $("check"); ul.textContent = "";
    for (const w of wrong.slice(0, 8)) { const li = document.createElement("li"); li.textContent = w[0].toUpperCase() + w.slice(1) + "."; ul.append(li); }
    $("allGood").hidden = wrong.length > 0; $("submit").disabled = wrong.length > 0;
  }
  function both(i) {                 // Ctrl and click: with the others, or no longer
    const c = chosen(); choose(c.includes(i) ? c.filter(k => k !== i) : [...c, i]);
  }
  function sideView(it) {
    const c = $("side"), k = window.devicePixelRatio || 1, w = c.width = c.clientWidth * k, h = c.height = c.clientHeight * k, g = c.getContext("2d");
    if (!snow || !w) return;
    const css = getComputedStyle(document.documentElement), r = (it.rotation || 0) * Math.PI / 180, kinds = M.KINDS[it.kind];
    const len = it.points ? Math.max(...it.points.map(p => p[0])) : kinds.length ? M.size(it, "length") : it.kind === "quarter" ? M.size(it, "height") * 1.3 : 6, from = -Math.max(15, len * 0.4), to = len + Math.max(30, len * 0.8);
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
        if (land) { if (!saved && !confirm("Leave this blank mountain?")) return; land = null; doc = blank(); past = []; future = []; selected = -1; use(null); }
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
    if (next.ground) { await openBlank(next); saved = true; return; }
    if (land) { snow = null; land = null; past = []; use(null); } else past.push(step(null));
    future = []; doc = next; selected = -1; saved = true;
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
  const written = async () => {
    const m = { ...doc };
    if (land) {
      m.ground = await land.write();
      if (wood.list.length) m.trees = await T.write(wood);
      for (const k of ["runs", "photos"]) if (!(m[k] || []).length) delete m[k];
      // One line a list of numbers, not one a number.
      return JSON.stringify(m, null, 1).replace(/\[\s*(-?[\d.]+),\s*(-?[\d.]+)\s*\]/g, "[$1, $2]") + "\n";
    }
    return JSON.stringify(m, null, 1) + "\n";
  };
  $("save").onclick = async () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([await written()], { type: "application/json" }));
    a.download = (doc.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "mountain") + ".json";
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); saved = true;
  };
  $("submit").onclick = async () => {
    const text = await written();
    if (text.length > 60000) { alert("This mountain is too long to paste into the form. Save it, and attach the file to the issue instead."); }
    else try { await navigator.clipboard.writeText(text); } catch { alert("The mountain couldn't be copied. Save it, and paste the file's text into the form."); }
    const goals = s => `${s.low} / ${s.medium} / ${s.high}`;     // the form's fields, by their ids
    const q = new URLSearchParams({ template: "mountain.yml", title: `[Mountain] ${doc.name}`, name: doc.name,
      creator: doc.creator, level: doc.level, pro: goals(doc.proScores), photo: goals(doc.photoScores) });
    window.open(`${REPO}/issues/new?${q}`, "_blank", "noopener");
  };

  // ---- the guide ----
  const guide = $("guide"), pages = [...document.querySelectorAll("#guideText section")];
  for (const s of pages) {
    const a = document.createElement("a"); a.href = "#" + s.id; a.textContent = s.querySelector("h3").textContent; $("guideNav").append(a);
  }
  const turnTo = id => { const s = $(id); if (s) $("guideText").scrollTop = s.offsetTop - $("guideText").offsetTop; };
  function here() {                      // marks the part that is being read
    const box = $("guideText"), y = box.scrollTop + box.offsetTop + 60, end = box.scrollTop + box.clientHeight > box.scrollHeight - 4;
    const now = end ? pages[pages.length - 1] : pages.filter(s => s.offsetTop <= y).pop() || pages[0];
    document.querySelectorAll("#guideNav a").forEach(a => a.classList.toggle("on", a.hash === "#" + now.id));
  }
  const openGuide = id => { if (!guide.open) guide.showModal(); turnTo(id); here(); $("guideText").focus(); };
  $("guideText").addEventListener("scroll", here);
  guide.addEventListener("click", e => {
    const a = e.target.closest("a[href^='#']");
    if (a) { e.preventDefault(); turnTo(a.hash.slice(1)); }
    else if (e.target === guide) guide.close();      // beside it
  });
  $("help").onclick = $("help2").onclick = () => openGuide("g-first"); $("help3").onclick = () => openGuide("g-ride"); $("guideClose").onclick = () => guide.close();

  // ---- mouse and keys ----
  let drag = null;
  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("pointerdown", e => {
    if (!snow) return;
    canvas.focus(); canvas.setPointerCapture(e.pointerId);
    const p = under(e);
    if (tool === "pipe" && e.button === 0) { drawPipe(p); return; }
    if (land && tool !== null && tool !== "area" && e.button === 0) { mark(p, e); return; }
    const bend = p && e.button === 0 && !e.shiftKey && !e.ctrlKey ? bendAt(p) : -1;
    if (bend >= 0) { drag = { x: e.clientX, y: e.clientY, item: -1, bend, p, first: true, far: 0 }; return; }
    if (placing && e.button === 0) { if (p) { if (placing.items) addGroup(placing, p); else add(placing, p); if (!e.shiftKey) pick(null); } return; }
    if (tool === "area" && e.button === 0) { const q = under(e, true); if (q) area = [q.x, q.z, q.x, q.z]; return; }
    const hit = p && e.button === 0 && !e.shiftKey ? itemAt(p) : -1, some = Array.isArray(hit) || hit >= 0;
    if (some && !Array.isArray(hit) && (e.ctrlKey || e.metaKey)) { both(hit); show(); return; }
    if (some && String(hit) !== String(selected) && !chosen().includes(hit)) { selected = hit; group.lead = -1; show(); }
    // With a brush in hand the left button paints, so the right one turns.
    drag = { x: e.clientX, y: e.clientY, move: tool !== null ? e.button === 1 || e.shiftKey : e.button !== 0 || e.shiftKey, item: some ? hit : -1, p, first: true, far: 0 };
  });
  canvas.addEventListener("pointermove", e => {
    const p = under(e);
    mouse = p;
    $("where").textContent = p ? `x ${p.x.toFixed(1)}  z ${p.z.toFixed(1)}  height ${p.y.toFixed(1)} m` + (land ? `  ${Math.round(Math.atan(Math.hypot(...land.slope(p.x, p.z))) * 180 / Math.PI)}°  ${G.SURFACES[land.surface(p.x, p.z)].toLowerCase()}` : "") : "outside the slope";
    canvas.style.cursor = placing || tool !== null ? "crosshair" : p && String(itemAt(p)) !== "-1" ? "move" : "grab";
    if (area) { const q = under(e, true); if (q) { area[2] = q.x; area[3] = q.z; } drawMarks(); draw(); return; }
    if (tool === "pipe") { drawMarks(); draw(); }
    if (land && (painting() || tool === "run")) { if (tool === "run") drawMarks(); draw(); }
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.far += Math.abs(dx) + Math.abs(dy);
    if (drag.far < 4) return;
    drag.x = e.clientX; drag.y = e.clientY;
    if (drag.bend >= 0) {
      if (p) { const it = picked(), l = bendsOf(it); l[drag.bend] = [p.x, p.z]; if (l.every((q, i) => !i || Math.hypot(q[0] - l[i - 1][0], q[1] - l[i - 1][1]) >= 4)) { change(() => lay(it, l), !drag.first); drag.first = false; } }
    } else if (drag.item !== -1) {
      if (p && drag.p) { const it = picked(); if (!it) return; const a = drag.p; change(() => { for (const q of several() || [it]) { q.x = round(q.x + p.x - a.x); q.z = round(q.z + p.z - a.z); } }, !drag.first); drag.first = false; }
      drag.p = p || drag.p;
    } else if (cam.flat) {
      const k = cam.span / canvas.clientHeight, { r, u } = across(); cam.x += (-dx * r[0] + dy * u[0]) * k; cam.z += (-dx * r[1] + dy * u[1]) * k; draw();
    } else if (drag.move) {
      const k = cam.dist * 0.0012, s = Math.sin(cam.yaw), c = Math.cos(cam.yaw);
      cam.x += (-dx * c + dy * s) * k; cam.z += (dx * s + dy * c) * k; cam.y = snow.height(cam.x, cam.z) ?? cam.y; draw();
    } else { cam.yaw += dx * 0.006; cam.pitch = Math.min(1.5, Math.max(0.02, cam.pitch + dy * 0.005)); draw(); }
  });
  canvas.addEventListener("pointerup", () => {
    if (area) {
      const [a, b, c, d] = area, [x0, x1, z0, z1] = [Math.min(a, c), Math.max(a, c), Math.min(b, d), Math.max(b, d)]; area = null;
      const all = doc.items.flatMap((it, i) => it.x >= x0 && it.x <= x1 && it.z >= z0 && it.z <= z1 ? [i] : []);
      use(null); choose(all); show(); return;
    }
    if (stroke) { endStroke(); return; } if (drag && drag.far < 4 && drag.item === -1 && !drag.move && selected !== -1) { selected = -1; show(); } drag = null; });
  canvas.addEventListener("pointercancel", () => { area = null; if (stroke) endStroke(); drag = null; });
  canvas.addEventListener("pointerleave", () => { mouse = null; if (land) draw(); });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    const by = e.deltaY || e.deltaX, way = by > 0 ? -1 : 1, held = e.ctrlKey || e.metaKey || e.shiftKey || e.altKey;     // Shift turns the wheel sideways in some browsers
    if (held && land && painting()) {
      if (e.shiftKey && forTrees()) tree.density = round(limit(tree.density + way * 0.05, 0.05, 1));
      else if (e.shiftKey) brush.strength = round(limit(brush.strength + way * 0.05, 0.05, 1)); else brush.radius = Math.round(limit(brush.radius * (way > 0 ? 1.1 : 1 / 1.1) + way * 0.5, 3, 200));
      showBrush(); draw(); return;
    }
    if (held && picked()) {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey) raise(way * 0.1); else if (e.ctrlKey || e.metaKey) turn(way * 5); else if (e.shiftKey) grow(way > 0 ? 1.05 : 1 / 1.05); else tilt(way);
      return;
    }
    const k = Math.exp(Math.max(-100, Math.min(100, by)) * 0.0016);
    if (cam.flat) {
      const b = canvas.getBoundingClientRect(), nx = (e.clientX - b.left) / b.width - 0.5, ny = 0.5 - (e.clientY - b.top) / b.height;
      const next = Math.min(6000, Math.max(20, cam.span * k)), d = cam.span - next;
      const { r, u } = across(), a = nx * d * b.width / b.height; cam.x += a * r[0] + ny * d * u[0]; cam.z += a * r[1] + ny * d * u[1]; cam.span = next;
    } else cam.dist = Math.min(4000, Math.max(4, cam.dist * k));
    if (snow) drawMarks();          // marks and pins grow with the distance
    draw();
  }, { passive: false });
  function toggle() {
    cam.flat = !cam.flat; $("mode").textContent = cam.flat ? "3D view" : "Map";
    if (snow) { cam.y = snow.height(cam.x, cam.z) ?? cam.y; if (!cam.flat) cam.dist = Math.min(2500, Math.max(30, cam.span * 0.7)); }
    if (land) drawMarks();
    draw();
  }
  function pick(kind) { placing = kind; if (kind) use(null); document.querySelectorAll("#palette button, #scenery button").forEach(b => b.classList.toggle("on", b.dataset.kind === kind)); showGroups(); }
  $("mode").onclick = toggle; $("undo").onclick = () => travel(past, future); $("redo").onclick = () => travel(future, past); $("del").onclick = remove;
  $("markDel").onclick = remove;
  $("downhill").onclick = () => { const it = doc.items[selected]; change(() => { it.rotation = snow ? snow.downhill(it.x, it.z) : 0; }); };
  $("groupDel").onclick = remove;
  $("groupCopy").onclick = () => { const all = several().map(it => ({ ...it, x: round(it.x + 8), z: round(it.z + 8) })); change(() => { const n = doc.items.length; doc.items.push(...all); choose(all.map((_, i) => n + i)); }); };
  $("copy").onclick = () => { const it = { ...doc.items[selected] }; it.x = round(it.x + 6); it.z = round(it.z + 6); change(() => { doc.items.push(it); selected = doc.items.length - 1; }); };
  addEventListener("keydown", e => {
    if (e.key === "F1") { e.preventDefault(); openGuide("g-first"); return; }
    if (document.querySelector("dialog[open]")) return;
    const typing = /^(INPUT|SELECT)$/.test(document.activeElement.tagName), k = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && k === "s") { e.preventDefault(); $("save").click(); return; }
    if (typing) return;
    if (e.ctrlKey || e.metaKey) {
      if (k === "z") { e.preventDefault(); e.shiftKey ? travel(future, past) : travel(past, future); }
      else if (k === "y") { e.preventDefault(); travel(future, past); }
      else if (k === "d") { e.preventDefault(); if (several()) $("groupCopy").click(); else if (!isMark() && doc.items[selected]) $("copy").click(); }
      return;
    }
    const it = picked(), arrow = { arrowup: [1, 0], arrowdown: [-1, 0], arrowleft: [0, -1], arrowright: [0, 1] }[k];
    if (arrow && it) {                  // nudged, as seen on the map
      e.preventDefault(); const { r, u } = across(), d = e.shiftKey ? 5 : 0.5;
      change(() => { for (const q of several() || [it]) { q.x = round(q.x + d * (arrow[0] * u[0] + arrow[1] * r[0])); q.z = round(q.z + d * (arrow[0] * u[1] + arrow[1] * r[1])); } }, wheeling("nudge"));
    }
    else if (k === "enter" && line.length > 1) { if (tool === "pipe") endPipe(); else endRun(); }
    else if (k === "escape") { if (line.length) { line = []; bends = null; pipeHelp(); drawMarks(); draw(); } else { pick(null); use(null); } }
    else if (land && (k === "[" || k === "]")) { brush.radius = Math.round(limit(brush.radius * (k === "]" ? 1.15 : 1 / 1.15), 3, 200)); showBrush(); draw(); }
    else if (land && k === "g") $("steep").click();
    else if (land && k === "t") $("noTrees").click();
    else if (land && k === "p") $("rideOn").click();
    else if (k === "delete" || k === "backspace") remove();
    else if (k === "r") turn(e.shiftKey ? -5 : 5);
    else if (k === "m") toggle();
    else if (k === "f" && picked()) goTo(picked());
  });
  addEventListener("beforeunload", e => { if (!saved) e.preventDefault(); });

  // ---- a blank mountain ----
  const forTrees = () => typeof tool === "string" && tool.startsWith("tree ");
  const painting = () => typeof tool === "number" || forTrees() || (tool !== null && tool in G.BRUSHES);
  let stroke = null;
  function use(t) {
    tool = t; line = []; bends = null; $("pipeBox").hidden = t !== "pipe"; pipeHelp();
    if (t !== null) { placing = null; showGroups(); document.querySelectorAll("#palette button, #scenery button").forEach(b => b.classList.remove("on")); if (selected !== -1) { selected = -1; show(); } }
    document.querySelectorAll("[data-tool]").forEach(b => b.classList.toggle("on", b.dataset.tool === String(t)));
    $("brushBox").classList.toggle("off", !painting()); $("runBox").hidden = t !== "run"; $("strengthBox").classList.toggle("off", typeof t === "number" || t === "tree out"); $("treeBox").hidden = !forTrees() || t === "tree out"; showBrush();
    $("toolHint").textContent = t === null ? "Pick a tool, then use the left mouse button. The right button turns the view."
      : t === "level" ? "Pulls the snow to the height where you press." : t === "even" ? "Pulls the snow to the slope where you press: for long, clean runs."
      : t === "widen" ? "Pushes sides outward: a ridge or a gully gets broader." : t === "tree out" ? "Takes away the trees you paint over." : forTrees() ? "Hold and move: plants trees where there is room. Ctrl and wheel: size. Shift and wheel: density."
      : t === "pipe" ? "Draw it with clicks from the top down."
      : t === "run" ? "Click a line down the hill. Double-click or Enter makes the run, Escape leaves it."
      : painting() ? "Ctrl and wheel: size. Shift and wheel: strength." : "Click where it goes.";
    if (snow) drawMarks(); draw();
  }
  function showBrush() {
    $("radius").value = brush.radius; $("radiusText").textContent = `${brush.radius} m`; const s = forTrees() ? tree.density : brush.strength; $("strength").value = s; $("strengthText").textContent = `${Math.round(s * 100)}%`;
    $("strengthName").textContent = forTrees() ? "Density" : "Strength"; $("treeSize").value = tree.size; $("treeSizeText").textContent = `${tree.size.toFixed(2)} x`;
  }
  function mark(p, e) {
    if (!p) return;
    const at = { x: round(limit(p.x, G.EDGE, land.wide - G.EDGE), 1), z: round(limit(p.z, G.EDGE, land.long - G.EDGE), 1) };
    if (painting()) {
      // Undo takes the whole stroke back: the ground is kept as it was, and
      // cut to what the stroke touched at its end.
      if (forTrees()) { stroke = { tool, old: wood, last: performance.now(), near: new T.Near(land, wood.list), clear: $("keepClear").checked ? clearOf() : null }; mouse = p; paint(); return; }
      const slope = land.slope(p.x, p.z), shift = e.shiftKey && { raise: "lower", lower: "raise", widen: "narrow", narrow: "widen" }[tool];
      stroke = { tool: shift || tool, h: land.h.slice(), s: land.s.slice(), box: null, from: { x: p.x, y: p.y, z: p.z, slope }, last: performance.now() };
      mouse = p; paint(); return;
    }
    if (tool === "run") {
      if (line.length < M.MAX_POINTS) line.push([at.x, at.z]); drawMarks(); draw(); return;
    }
    const facing = land.downhill(p.x, p.z);
    if (tool === "finish") { change(() => { doc.finish = { ...doc.finish, ...at, rotation: facing }; }); selected = ["finish", 0]; }
    else {
      const [list, most] = tool === "start" ? ["starts", M.MAX_STARTS] : ["photos", M.MAX_PHOTOS];
      if ((doc[list] || []).length >= most) { alert(`A mountain can have ${most} of these.`); return; }
      change(() => { (doc[list] ||= []).push(tool === "start" ? { ...at, rotation: facing } : at); }); selected = [list, doc[list].length - 1];
    }
    const now = selected; use(null); selected = now; show();
  }
  function paint() {
    if (!stroke) return;
    const now = performance.now(), dt = Math.min(0.05, (now - stroke.last) / 1000 || 0.016); stroke.last = now;
    if (mouse && forTrees()) {
      if (stroke.tool === "tree out") { const out = new Set(stroke.near.around(mouse.x, mouse.z, brush.radius)); if (out.size) { wood = { ...wood, list: wood.list.filter(t => !out.has(t)) }; stroke.near = new T.Near(land, wood.list); showWood(); } }
      else {
        const kind = stroke.tool.slice(5), more = T.plant(land, wood.forest, stroke.near, kind === "mixed" ? kind : Number(kind), tree.size, mouse.x, mouse.z, brush.radius, tree.density, stroke.clear, T.MAX - wood.list.length);
        if (more.length) { wood = { ...wood, list: [...wood.list, ...more] }; showWood(); }
      }
      draw();
    } else if (mouse) {
      const b = G.brush(land, stroke.tool, mouse.x, mouse.z, brush.radius, brush.strength, dt, stroke.from), a = stroke.box;
      stroke.box = a ? [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])] : b;
      landPictures(b); if (typeof stroke.tool === "string") showWood(); draw();
    }
    requestAnimationFrame(paint);
  }
  function endStroke() {
    const s = stroke; stroke = null;
    if (s.old) { if (s.old !== wood) { const now = wood; wood = s.old; remember(null); wood = now; } show(); return; }
    if (!s.box) return;
    const h = land.h, k = land.s; land.h = s.h; land.s = s.s; const piece = land.cut(s.box); land.h = h; land.s = k;
    remember(piece); show();
  }
  // Trees give way to what is placed among them.
  function fell(items) {
    if (!land || !wood.list.length) return;
    const near = new T.Near(land, wood.list), out = new Set();
    for (const it of items) for (const [x, z, r] of room(it)) for (const t of near.around(x, z, r)) out.add(t);
    if (out.size) wood = { ...wood, list: wood.list.filter(t => !out.has(t)) };
  }
  // Circles over a thing, with room to get on it and off it.
  function room(it) {
    const k = M.KINDS[it.kind], len = k.length ? M.size(it, "length") : 0, r = (k.width ? M.size(it, "width") / 2 : it.kind === "lift" ? 5 : k.scale ? 3 * M.size(it, "scale") : 2) + 4, off = M.TILTED.includes(it.kind) && !M.FOOT[it.kind] ? 12 : 0, out = [];
    if (it.points) return M.pipeLine(it)[0].map(([x, z]) => [x, z, r + 1.4 * M.size(it, "height")]);
    for (let s = -off; s <= len + off; s += 4) out.push([...turned(it, s, 0), r]);
    return out;
  }
  // Where trees leave room: runs and packed snow, marks, and what is placed.
  function clearOf() {
    const near = new Set(), C = 4, s = doc.starts[0], drawn = (doc.runs || []).length, runs = drawn ? doc.runs.flatMap(r => G.curve(r, 4)) : G.curve([[s.x, s.z], [doc.finish.x, doc.finish.z]], 4);
    const block = (x, z, r) => { for (let a = Math.floor((x - r) / C); a <= Math.floor((x + r) / C); a++) for (let b = Math.floor((z - r) / C); b <= Math.floor((z + r) / C); b++) if (Math.hypot((a + 0.5) * C - x, (b + 0.5) * C - z) < r + 2) near.add(a * 4096 + b); };
    for (const [x, z] of runs) block(x, z, drawn ? 14 : 28);         // without a run, straight down
    for (const s of doc.starts || []) block(s.x, s.z, 16);
    for (const s of doc.photos || []) block(s.x, s.z, 5);
    const f = doc.finish, w = (f.width || 60) / 2, n = f.length || 40;
    for (let s = 0; s <= n; s += 6) for (let t = -w; t <= w; t += 6) block(...turned(f, s, t), 6);
    for (const it of doc.items) for (const c of room(it)) block(...c);
    return (x, z) => !near.has(Math.floor(x / C) * 4096 + Math.floor(z / C)) && ![1, 2].includes(land.surface(x, z)) && [[4, 0], [-4, 0], [0, 4], [0, -4]].every(([a, b]) => land.surface(x + a, z + b) !== 1);
  }
  $("grow").onclick = () => { const kind = forTrees() && tool !== "tree out" ? tool.slice(5) : "mixed", list = T.fill(land, wood.forest, kind === "mixed" ? kind : Number(kind), tree.size, tree.density, clearOf(), T.MAX); change(() => { wood = { ...wood, list }; }); };
  $("clearWay").onclick = () => { const clear = clearOf(); change(() => { wood = { ...wood, list: wood.list.filter(t => clear(...T.at(land, t))) }; }); };
  // Lamps down both sides of the runs, one side and then the other.
  $("lightRuns").onclick = () => {
    const [height, reach] = ["height", "reach"].map(k => M.KINDS.lamp[k][2]), there = doc.items.filter(it => it.kind === "lamp"), out = [];
    let side = 1;
    for (const r of doc.runs) {
      let left = 8;
      const p = G.curve(r, 2);
      for (let i = 0; i + 1 < p.length; i++) {
        const dx = p[i + 1][0] - p[i][0], dz = p[i + 1][1] - p[i][1], l = Math.hypot(dx, dz) || 1;
        if ((left -= l) > 0) continue;
        left += 1.5 * reach; side = -side;
        const sx = -dz / l * side, sz = dx / l * side, x = p[i][0] + sx * (run.width / 2 + 2), z = p[i][1] + sz * (run.width / 2 + 2);
        if (x < 8 || z < 8 || x > land.wide - 8 || z > land.long - 8 || [...there, ...out].some(o => Math.hypot(o.x - x, o.z - z) < 12)) continue;
        out.push({ kind: "lamp", x: round(x), z: round(z), rotation: round(Math.atan2(-sx, -sz) * 180 / Math.PI, 1), height, reach, colour: 1 });
      }
    }
    out.length = Math.min(out.length, M.MAX_ITEMS - doc.items.length);
    if (out.length) change(() => { doc.items.push(...out); fell(out); }); else alert("There are lamps along the runs already, or no room for more things.");
  };
  $("noTrees").onclick = () => { noTrees = !noTrees; $("noTrees").classList.toggle("on", noTrees); draw(); };
  $("cut").onclick = () => change(() => { wood = { ...wood, list: [] }; });
  $("forest").onchange = () => { change(() => { wood = T.another(wood, $("forest").value); }); treeTools(); };
  // Another sky brings its own trees along, unless others were picked.
  $("sky").onchange = () => { const to = $("sky").value, own = T.SKIES[doc.level][1] === wood.forest; change(() => { doc.level = to; if (own) wood = T.another(wood, T.SKIES[to][1]); }); $("level").dataset.open = to; treeTools(); };
  function treeTools() {
    if (forTrees()) use(null);
    $("trees").textContent = ""; button("trees", "Mixed", "tree mixed"); T.FORESTS[wood.forest].forEach(([name], i) => button("trees", name, `tree ${i}`)); button("trees", "Remove trees", "tree out");
  }
  $("treeSize").oninput = () => { tree.size = Number($("treeSize").value); showBrush(); };
  function endRun() {
    const points = line.filter((p, i) => !i || Math.hypot(p[0] - line[i - 1][0], p[1] - line[i - 1][1]) > 2); line = [];
    if (points.length < 2) { draw(); return; }
    if ((doc.runs || []).length >= M.MAX_RUNS) { alert(`A mountain can have ${M.MAX_RUNS} runs.`); return; }
    if (land.height(...points[0]) < land.height(...points[points.length - 1])) points.reverse();        // drawn from the bottom up
    const piece = G.carve(land, points, { width: run.width, depth: run.depth, surface: $("groomed").checked ? 1 : null });
    remember(piece); (doc.runs ||= []).push(points);
    const near = new T.Near(land, wood.list), out = new Set(G.curve(points, 4).flatMap(([x, z]) => [...near.around(x, z, run.width / 2 + 4)]));
    if (out.size) wood = { ...wood, list: wood.list.filter(t => !out.has(t)) };
    if ($("ends").checked) {
      const [a, b] = points, e = points[points.length - 1], c = points[points.length - 2], way = (p, q) => Math.round(Math.atan2(q[0] - p[0], q[1] - p[1]) * 180 / Math.PI);
      doc.starts = [{ x: a[0], z: a[1], rotation: way(a, b) }, ...doc.starts.slice(1)];
      doc.finish = { ...doc.finish, x: e[0], z: e[1], rotation: way(c, e) };
      $("ends").checked = false;
    }
    landPictures(piece.rect); use(null); show();
  }
  canvas.addEventListener("dblclick", () => { if (tool === "pipe" && line.length > 1) endPipe(); else if (tool === "run" && line.length > 1) endRun(); });
  $("dropRun").onclick = () => change(() => { doc.runs.pop(); });
  $("rockSteep").onclick = () => { remember(land.cut([0, 0, land.cols, land.rows])); G.rockSteep(land, 38); landPictures(null); show(); };
  $("steep").onclick = () => { steepness = !steepness; $("steep").classList.toggle("on", steepness); $("legend").hidden = !steepness; draw(); };
  $("rideOn").onclick = () => { $("ride").hidden = !$("ride").hidden; $("rideOn").classList.toggle("on", !$("ride").hidden); show(); };
  $("crouch").onchange = preview;
  $("radius").oninput = () => { brush.radius = Number($("radius").value); showBrush(); draw(); };
  $("strength").oninput = () => { if (forTrees()) tree.density = Number($("strength").value); else brush.strength = Number($("strength").value); showBrush(); };
  $("runWidth").oninput = () => { run.width = limit($("runWidth").valueAsNumber || 24, 4, 120); }; $("runDepth").oninput = () => { run.depth = limit($("runDepth").valueAsNumber || 0, 0, 20); };

  // What is first in the way of that ride: the thing, and after how many metres.
  function inTheWay(r) {
    const points = r.path.map(([s, y]) => { const k = Math.min(r.spots.length - 2, Math.floor(s / r.d)), t = s / r.d - k, [a, b] = [r.spots[k], r.spots[k + 1]]; return [a[0] + (b[0] - a[0]) * t, y, a[1] + (b[1] - a[1]) * t]; });
    let first = null;
    for (const it of doc.items) {
      const q = new M.Shapes(land); try { q.add(1, it); } catch { continue; }
      const i = M.stopped(q.solid, points); if (i >= 0 && (!first || r.path[i][0] < first.after)) first = { it, after: r.path[i][0] };
    }
    return first;
  }
  // The ride down the first line, with what is placed on it.
  function preview() {
    const c = $("rideView"), k = window.devicePixelRatio || 1, w = c.width = c.clientWidth * k, h = c.height = c.clientHeight * k, g = c.getContext("2d"), css = n => getComputedStyle(document.documentElement).getPropertyValue(n);
    const s = doc.starts[0], f = doc.finish, plan = (doc.runs || [])[0] || [[s.x, s.z], [f.x, f.z]], tris = [];
    for (const it of doc.items) { const q = new M.Shapes(land); try { q.add(1, it); } catch { continue; } for (const t of q.ride) tris.push([t, Math.min(t[0][0], t[1][0], t[2][0]), Math.max(t[0][0], t[1][0], t[2][0]), Math.min(t[0][2], t[1][2], t[2][2]), Math.max(t[0][2], t[1][2], t[2][2])]); }
    let last = 1e9;                     // a side of something, more than a step up, isn't ridden on: inTheWay says so
    const height = (x, z) => {
      const snowAt = land.height(limit(x, 0, land.wide), limit(z, 0, land.long)); let y = snowAt;
      if (last === 1e9) last = snowAt;
      for (const [[a, b, d], x0, x1, z0, z1] of tris) {
        if (x < x0 || x > x1 || z < z0 || z > z1) continue;
        const ux = b[0] - a[0], uz = b[2] - a[2], vx = d[0] - a[0], vz = d[2] - a[2], n = ux * vz - uz * vx; if (Math.abs(n) < 1e-9) continue;
        const p = ((x - a[0]) * vz - (z - a[2]) * vx) / n, q = (ux * (z - a[2]) - uz * (x - a[0])) / n;
        if (p >= -1e-5 && q >= -1e-5 && p + q <= 1.00002) { const h = a[1] + p * (b[1] - a[1]) + q * (d[1] - a[1]); if (h <= last + 0.7) y = Math.max(y, h); }
      }
      return last = y;
    };
    const r = lastRide = G.ride(G.curve(plan), height, (x, z) => land.surface(x, z), $("crouch").checked), into = inTheWay(r);
    const lo = Math.min(...r.y), hi = Math.max(...r.y, ...r.path.map(p => p[1])), pad = 14 * k, X = d => pad + d / r.total * (w - 2 * pad), Y = y => h - pad - (y - lo) / Math.max(1, hi - lo) * (h - 2.4 * pad), V = v => h - pad - v / Math.max(30, r.top) * (h - 2.4 * pad);
    const plot = (points, colour, wide) => { g.strokeStyle = colour; g.lineWidth = wide * k; g.beginPath(); points.forEach(([a, b], i) => i ? g.lineTo(a, b) : g.moveTo(a, b)); g.stroke(); };
    plot(r.y.map((y, i) => [X(i * r.d), Y(y)]), css("--soft"), 1.5);
    plot(r.speed.map((v, i) => [X(i * r.d), V(v)]), css("--good"), 1.2);
    g.font = `${11 * k}px "Segoe UI", sans-serif`; g.fillStyle = css("--accent"); g.textAlign = "center";
    for (const j of r.jumps) { plot(r.path.filter(p => p[0] >= j.from && p[0] <= j.to).map(([a, b]) => [X(a), Y(b)]), css("--accent"), 2.5); if (j.time > 0.6) g.fillText(`${Math.round(j.to - j.from)} m`, X((j.from + j.to) / 2), Math.max(10 * k, Y(r.y[Math.floor(j.from / r.d)]) - 8 * k)); }
    const big = r.jumps.filter(j => j.time > 0.4), km = v => Math.round(v * 3.6);
    $("rideText").textContent = `${Math.round(r.total)} m long, ${Math.round(hi - lo)} m down. ` + (r.stops !== null ? `The rider stops after ${Math.round(r.stops)} m: too flat there. ` : `About ${Math.round(r.time)} s to the finish. `) + `Top speed ${km(r.top)} km/h. ` +
      (big.length ? `${big.length} jump${big.length > 1 ? "s" : ""}, the longest ${Math.round(Math.max(...big.map(j => j.to - j.from)))} m, the highest ${Math.max(...big.map(j => j.high)).toFixed(1)} m over the snow.` : "No jumps on the line.") + (into ? ` The rider crashes into a ${NAMES[into.it.kind].toLowerCase()} after ${Math.round(into.after)} m.` : "");
  }

  // ---- beginning, opening and keeping one ----
  async function openBlank(next) {
    const g = await G.Land.read(next.ground), w = next.trees ? await T.read(next.trees) : null;
    delete next.trees;
    takeLand(g, { ...next, runs: next.runs || [], photos: next.photos || [], ground: { tilesX: g.tilesX, tilesZ: g.tilesZ, step: g.step } }, w);
  }
  function takeLand(g, next, trees) {
    wood = trees || { forest: T.SKIES[next.level][1], list: [] };
    land = g; snow = g; levelRails = []; doc = next; past = []; future = []; selected = -1; pick(null); use(null);
    landPictures(null);
    cam.flat = false; $("mode").textContent = "Map"; cam.x = g.wide * 0.52; cam.z = g.long / 2; cam.y = g.height(cam.x, cam.z); cam.span = g.wide * 1.1; cam.dist = Math.max(g.wide, g.long) * 1.15; cam.yaw = Math.PI / 2; cam.pitch = 0.45; treeTools();
    $("level").dataset.open = doc.level; say(""); $("where").hidden = false; show();
  }
  $("newBlank").onclick = $("newBlank2").onclick = () => { $("newBox").showModal(); };
  $("newBox").addEventListener("close", () => {
    if ($("newBox").returnValue !== "make" || (!saved && !confirm("Leave the changes that aren't saved?"))) return;
    const g = G.begin($("newSize").value, $("newShape").value, Number($("newSteep").value), $("newRough").checked), mid = round(g.long / 2, 1);
    takeLand(g, { ...blank(), level: $("newSky").value, creator: doc.creator, ground: { tilesX: g.tilesX, tilesZ: g.tilesZ, step: g.step },
      starts: [{ x: round(g.wide - 40, 1), z: mid, rotation: -90 }], finish: { x: 80, z: mid, rotation: -90, width: 80, length: 40 }, runs: [], photos: [] });
    saved = false; $("ends").checked = true;
    if ($("newTrees").checked) { wood = { ...wood, list: T.fill(land, wood.forest, "mixed", 1, 0.5, clearOf(), T.MAX) }; show(); }
  });

  // ---- a real mountain ----
  const V = Survey, map = $("realMap"), at = { x: 0, y: 0, turn: 0, tilesX: 13, tilesZ: 3, step: 2.5 };     // at: the frame, see survey.js
  let survey = null, view = { x: 0, y: 0, px: 4 }, seen = null, drawing = 0, busy = false, hold = null;      // view: the map's middle, metres a point
  $("newReal").onclick = $("newReal2").onclick = () => { $("realBox").showModal(); };
  $("realNo").onclick = () => $("realBox").close();
  $("realBox").addEventListener("close", () => { if (!busy) { survey = seen = null; $("realPick").hidden = true; $("realHow").hidden = false; $("realMake").disabled = true; $("realSays").textContent = ""; } });
  const failed = x => { $("realSays").textContent = x.message[0].toUpperCase() + x.message.slice(1) + "."; };
  $("realFiles").onchange = async e => {
    const files = [...e.target.files]; e.target.value = ""; if (!files.length) return;
    try {
      const s = await V.open(files); survey = s; $("realSays").textContent = "";
      const [x0, y0, x1, y1] = s.box; view = { x: (x0 + x1) / 2, y: (y0 + y1) / 2, px: Math.max((x1 - x0) / map.width, (y1 - y0) / map.height) * 1.03 };
      Object.assign(at, { x: view.x, y: view.y, turn: 0, tilesX: 13, tilesZ: 3, step: 2.5 }, await downTheHill(s, view.x, view.y));
      $("realHow").hidden = true; $("realPick").hidden = false; $("realMake").disabled = false; $("realCredit").value = V.credit(s);
      for (const id of ["realTrees", "realGroom"]) { $(id).disabled = !s.tops.length; $(id).checked = !!s.tops.length; }
      if (!s.tops.length) $("realSays").textContent = "No file of the treetops, so it comes without trees.";
      frameText(); drawMap();
    } catch (x) { failed(x); }
  };
  async function downTheHill(s, x, y) {        // facing the way the hill goes there, most of all
    let best = null;
    for (let turn = 0; turn < 180; turn += 15) {
      const up = await V.uphill(s, { ...at, x, y, turn }), f = V.frame(up), h = await V.heights(s, [f.to(f.W * 0.9, f.L / 2), f.to(f.W * 0.1, f.L / 2)]), drop = h[0] - h[1];
      if (drop > (best ? best.drop : -1)) best = { drop, turn: up.turn };
    }
    return best ? { turn: best.turn } : {};
  }
  function frameText(changed) {
    // At most 39 tiles: the side that wasn't touched gives way.
    if (at.tilesX * at.tilesZ > G.MAX_TILES) { if (changed === "tilesZ") at.tilesX = Math.floor(G.MAX_TILES / at.tilesZ); else at.tilesZ = Math.floor(G.MAX_TILES / at.tilesX); }
    $("realLong").value = at.tilesX; $("realWide").value = at.tilesZ; $("realStep").value = at.step; $("realTurn").value = at.turn;
    $("realLongText").textContent = `${at.tilesX * G.TILE * at.step} m`; $("realWideText").textContent = `${at.tilesZ * G.TILE * at.step} m`; $("realStepText").textContent = `${at.step} m`; $("realTurnText").textContent = `${at.turn}°`; $("realSteepText").textContent = `${Number($("realSteep").value).toFixed(1)} ×`; $("realSnowText").textContent = `${$("realSnow").value} m`;
  }
  const slot = (id, key) => { $(id).oninput = () => { at[key] = Number($(id).value); frameText(key); drawFrame(); }; };
  slot("realLong", "tilesX"); slot("realWide", "tilesZ"); slot("realStep", "step"); slot("realTurn", "turn"); $("realSnow").oninput = $("realSteep").oninput = () => frameText();
  async function drawMap() {                    // the hills, read again for every new view; the frame at once
    const mine = ++drawing, s = survey, v = { ...view }, w = map.width, h = map.height; drawFrame(); $("realBusy").hidden = false;
    await new Promise(r => setTimeout(r, seen ? 120 : 0)); if (mine !== drawing || !s) return;
    try {
      const d = await V.draw(s, v.x - w / 2 * v.px, v.y + h / 2 * v.px, w, h, v.px); if (mine !== drawing) return;
      const c = document.createElement("canvas"); c.width = w; c.height = h; c.getContext("2d").putImageData(new ImageData(d, w, h), 0, 0);
      seen = { c, v }; drawFrame();
    } catch (x) { failed(x); }
    if (mine === drawing) $("realBusy").hidden = true;
  }
  const onMap = ([x, y]) => [(x - view.x) / view.px + map.width / 2, (view.y - y) / view.px + map.height / 2];
  function drawFrame() {
    if (survey) $("realSays").textContent = survey.tops.length ? "" : "No file of the treetops, so it comes without trees.";
    const g = map.getContext("2d"), f = V.frame(at); g.clearRect(0, 0, map.width, map.height);
    if (seen) { const k = seen.v.px / view.px, [x, y] = onMap([seen.v.x, seen.v.y]); g.drawImage(seen.c, x - map.width / 2 * k, y - map.height / 2 * k, map.width * k, map.height * k); }
    const path = p => { g.beginPath(); p.forEach((q, i) => i ? g.lineTo(...q) : g.moveTo(...q)); };
    g.lineJoin = "round"; path(f.corners.map(onMap)); g.closePath(); g.fillStyle = "rgba(240,122,60,.13)"; g.fill();
    for (const [c, w] of [["rgba(255,255,255,.9)", 5], ["#c9480f", 2.5]]) {
      g.strokeStyle = c; g.lineWidth = w; path(f.corners.map(onMap)); g.closePath(); g.stroke();
      path([[0.85, 0.5], [0.15, 0.5]].map(([a, b]) => onMap(f.to(a * f.W, b * f.L)))); g.stroke();
      path([[0.15 + 0.12 * f.L / f.W, 0.38], [0.15, 0.5], [0.15 + 0.12 * f.L / f.W, 0.62]].map(([a, b]) => onMap(f.to(a * f.W, b * f.L)))); g.stroke();
    }
  }
  const mapSpot = e => { const b = map.getBoundingClientRect(); return [view.x + ((e.clientX - b.left) / b.width - 0.5) * map.width * view.px, view.y - ((e.clientY - b.top) / b.height - 0.5) * map.height * view.px]; };
  const inFrame = p => { const f = V.frame(at), [a, b] = f.from(...p); return a >= 0 && b >= 0 && a <= f.W && b <= f.L; };
  map.onpointerdown = e => { if (!survey) return; const p = mapSpot(e); map.setPointerCapture(e.pointerId); hold = { p, frame: e.button === 0 && inFrame(p) }; };
  map.onpointermove = e => {
    if (!survey) return; const p = mapSpot(e); map.style.cursor = inFrame(p) ? "move" : "grab"; if (!hold) return;
    const dx = p[0] - hold.p[0], dy = p[1] - hold.p[1];
    if (hold.frame) { at.x += dx; at.y += dy; hold.p = p; drawFrame(); } else { view.x -= dx; view.y -= dy; drawMap(); }
  };
  map.onpointerup = map.onpointercancel = async () => {
    const was = hold; hold = null; if (!was || !was.frame) return;
    try { const up = await V.uphill(survey, at); if (up.turn !== at.turn) { at.turn = up.turn; frameText(); drawFrame(); } } catch { /* outside the files: making it says so */ }
  };
  map.addEventListener("wheel", e => {
    e.preventDefault(); if (!survey) return; const by = e.deltaY || e.deltaX;
    if (e.ctrlKey || e.metaKey) { at.turn = (at.turn + (by > 0 ? 2 : 358)) % 360; frameText(); drawFrame(); return; }
    const p = mapSpot(e), next = Math.min(40, Math.max(0.5, view.px * Math.exp(Math.max(-100, Math.min(100, by)) * 0.0016))), k = next / view.px;
    view = { x: p[0] + (view.x - p[0]) * k, y: p[1] + (view.y - p[1]) * k, px: next }; drawMap();
  }, { passive: false });
  $("realMake").onclick = async () => {
    const credit = $("realCredit").value.trim();
    if (!credit) { $("realSays").textContent = "Say whose heights they are."; $("realCredit").focus(); return; }
    if (!saved && !confirm("Leave the changes that aren't saved?")) return;
    busy = true; $("realMake").disabled = true; $("realBusy").hidden = false;
    try {
      const up = await V.uphill(survey, at), m = await V.make(survey, up, { snow: Number($("realSnow").value), steep: Number($("realSteep").value), trees: $("realTrees").checked, groom: $("realGroom").checked });
      takeLand(m.land, { ...blank(), level: $("realSky").value, creator: doc.creator, credit, ground: { tilesX: m.land.tilesX, tilesZ: m.land.tilesZ, step: m.land.step },
        starts: [m.start], finish: m.finish, runs: [m.run], photos: [] }, m.wood);
      saved = false; $("ends").checked = false; busy = false; $("realBox").close();
    } catch (x) { failed(x); }
    busy = false; $("realMake").disabled = !survey; $("realBusy").hidden = true;
  };

  // ---- saved groups, in this browser and in files ----
  const GROUPS = "re-amped2-mountain-groups"; let groups = [];
  try { const g = localStorage.getItem(GROUPS); groups = g ? R.check(JSON.parse(g)) : R.READY.slice(); } catch { groups = R.READY.slice(); }
  function keepGroups() { try { localStorage.setItem(GROUPS, R.file(groups)); } catch { alert("This browser doesn't keep them. Save the groups to a file."); } showGroups(); }
  function showGroups() {
    const list = $("groups"); list.textContent = "";
    groups.forEach((g, i) => {
      const li = document.createElement("li"), b = document.createElement("button"), x = document.createElement("button");
      b.textContent = `${g.name} (${g.items.length})`; b.className = placing === g ? "on" : ""; b.onclick = () => pick(placing === g ? null : g);
      x.textContent = "×"; x.title = `Forget ${g.name}`; x.setAttribute("aria-label", x.title); x.onclick = () => { if (confirm(`Forget the group ${g.name}?`)) { groups.splice(i, 1); if (placing === g) pick(null); keepGroups(); } };
      li.append(b, x); list.append(li);
    });
    $("groupsOut").disabled = !groups.length;
  }
  $("groupSave").onclick = () => {
    const name = $("groupName").value.trim(), all = several();
    if (!name) { $("groupName").focus(); return; }
    if (all.length > R.MAX_ITEMS) { alert(`A group can have ${R.MAX_ITEMS} things.`); return; }
    const [x, z] = R.middle(all), g = R.take(name, all, snow.downhill(x, z)), same = groups.findIndex(q => q.name === name);
    try { R.check(JSON.parse(R.file([g]))); } catch (e) { alert(e.message[0].toUpperCase() + e.message.slice(1) + "."); return; }
    if (same >= 0) { if (!confirm(`Replace the group ${name}?`)) return; groups[same] = g; }
    else if (groups.length >= R.MAX) { alert(`There can be ${R.MAX} groups. Forget one first.`); return; }
    else groups.push(g);
    $("groupName").value = ""; keepGroups();
  };
  $("groupsOut").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([R.file(groups)], { type: "application/json" })); a.download = "mountain-groups.json"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
  $("groupsIn").onchange = guard(async files => {
    if (files[0].size > M.MAX_BYTES) throw new Error("this file is too large");
    let next; try { next = JSON.parse(await files[0].text()); } catch { throw new Error("this isn't a file of saved groups"); }
    const more = R.check(next); groups = [...groups.filter(g => !more.some(m => m.name === g.name)), ...more].slice(0, R.MAX); keepGroups();
  });

  const KEPT = "re-amped2-mountain-editor"; let keeping = 0;
  function keep() {             // in this browser, two seconds after the last change
    clearTimeout(keeping);
    keeping = setTimeout(async () => { if (stroke) { keep(); return; } try { localStorage.setItem(KEPT, JSON.stringify({ at: Date.now(), text: await written() })); } catch { /* full, or not allowed: Save still works */ } }, 2000);
  }
  try {
    const k = JSON.parse(localStorage.getItem(KEPT) || "null");
    if (k) {
      const m = JSON.parse(k.text), b = $("resume"); b.hidden = false; b.textContent = `Go on with ${m.name || "the mountain without a name"} (${new Date(k.at).toLocaleString()})`;
      b.onclick = async () => { try { await openJson(new File([k.text], "kept.json")); saved = false; } catch (x) { alert(x.message); } };
    }
  } catch { /* nothing kept that can be read */ }

  for (const id of Object.keys(G.SIZES)) { const o = document.createElement("option"); o.value = id; o.textContent = G.SIZES[id][0]; o.selected = id === "medium"; $("newSize").append(o); }
  for (const [id, name] of Object.entries(G.SHAPES)) { const o = document.createElement("option"); o.value = id; o.textContent = name; o.selected = id === "valley"; $("newShape").append(o); }
  for (const id of ["sky", "newSky", "realSky"]) for (const [level, [name]] of Object.entries(T.SKIES)) { const o = document.createElement("option"); o.value = level; o.textContent = name + (T.NIGHTS.includes(level) ? " (night)" : ""); $(id).append(o); }
  for (const level of Object.keys(T.FORESTS)) { const o = document.createElement("option"); o.value = level; o.textContent = T.FORESTS[level].slice(0, 2).map(k => k[0].toLowerCase()).join(", ").replace(/^./, c => c.toUpperCase()) + ` (${Object.values(T.SKIES).find(s => s[1] === level && s[0] !== "New Zealand")[0].replace(/ \d$/, "")})`; $("forest").append(o); }
  $("area").onclick = () => use(tool === "area" ? null : "area"); $("area").dataset.tool = "area";
  const button = (box, text, t) => { const b = document.createElement("button"); b.textContent = text; b.dataset.tool = t; b.onclick = () => use(tool === t ? null : t); $(box).append(b); };
  for (const [t, name] of Object.entries(G.BRUSHES)) button("brushes", name, t);
  G.SURFACES.forEach((name, i) => button("surfaces", name, i));
  for (const [t, name] of [["run", "Draw a run"], ["start", "Start"], ["finish", "Finish"], ["photo", "Photographer"]]) button("markers", name, t);
  for (const kind of Object.keys(M.KINDS)) {
    const b = document.createElement("button"); b.textContent = NAMES[kind]; b.dataset.kind = kind; if (M.OWN_GROUND.includes(kind)) b.className = "forBlank";
    b.onclick = () => pick(placing === kind ? null : kind); $(M.TILTED.includes(kind) && !M.FOOT[kind] ? "palette" : "scenery").append(b);
  }
  button("palette", "Draw a pipe", "pipe");
  // The grade of new jumps, and of the ones that are picked.
  for (const [name] of M.GRADES) {
    const b = document.createElement("button"); b.textContent = name; b.style.setProperty("--c", DYE[name]); b.dataset.grade = name; $("grades").append(b);
    b.onclick = () => {
      hard = name; showGrade(); const some = chosen().map(i => doc.items[i]).filter(it => M.GRADED[it.kind]);
      if (some.length) { fieldsFor = null; change(() => { for (const it of some) { Object.assign(it, M.GRADED[it.kind][name]); delete it.pitch; } }); }
    };
  }
  function showGrade() { document.querySelectorAll("[data-grade]").forEach(b => { b.classList.toggle("on", b.dataset.grade === hard); b.setAttribute("aria-pressed", b.dataset.grade === hard); }); }
  showGrade();
  for (const [id, key] of [["pro", "proScores"], ["photo", "photoScores"]])
    M.RANKS.forEach(r => field($(id), r[0].toUpperCase() + r.slice(1), doc[key][r], 1, 10000000, 1, v => { doc[key][r] = v; }));
  for (const k of ["name", "creator", "credit"]) $(k).addEventListener("input", () => change(() => { doc[k] = $(k).value; }));
  window.mountainEditor = { at, drawFrame, openLevel, openJson, written, use, brush, get doc() { return doc; }, get land() { return land; }, get wood() { return wood; }, get groups() { return groups; }, chosen, choose, show, get ride() { return lastRide; }, get selected() { return selected; }, cam, draw };      // for the page's own test
  start(); showBrush(); showGroups(); show();
})();
