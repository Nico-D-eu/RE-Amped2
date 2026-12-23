/*
 * groups.js - things placed together, kept under a name to be placed again,
 * on this mountain or on another. A group is { name, items }: each thing as
 * in a mountain's file, with its place and direction as they are when seen
 * from the group's middle, looking downhill.
 */
"use strict";
const Groups = (() => {
  const M = typeof Mountain !== "undefined" ? Mountain : require("./mountain.js");
  const FORMAT = "re-amped2-groups", MAX = 60, MAX_ITEMS = 60, MAX_NAME = 40;
  const round = (v, d = 2) => Number(v.toFixed(d)), turn = d => ((d % 360) + 540) % 360 - 180;
  const spin = (x, z, degrees) => { const r = degrees * Math.PI / 180; return [x * Math.cos(r) + z * Math.sin(r), -x * Math.sin(r) + z * Math.cos(r)]; };
  const middle = items => ["x", "z"].map(k => (Math.min(...items.map(i => i[k])) + Math.max(...items.map(i => i[k]))) / 2);

  // heading: which way is down there, in degrees, as Ground's downhill().
  function take(name, items, heading) {
    const [x, z] = middle(items);
    return { name, items: items.map(it => { const [a, b] = spin(it.x - x, it.z - z, -heading); return { ...it, x: round(a), z: round(b), rotation: round(turn((it.rotation || 0) - heading), 1) }; }) };
  }
  function put(group, x, z, heading) {
    return group.items.map(it => { const [a, b] = spin(it.x, it.z, heading); return { ...it, x: round(x + a), z: round(z + b), rotation: round(turn((it.rotation || 0) + heading), 1) }; });
  }
  function rotate(items, by) {          // about their middle, in place
    const [x, z] = middle(items);
    for (const it of items) { const [a, b] = spin(it.x - x, it.z - z, by); it.x = round(x + a); it.z = round(z + b); it.rotation = round(turn((it.rotation || 0) + by), 1); }
  }
  function spread(items, k) {           // nearer to or further from their middle
    const [x, z] = middle(items);
    for (const it of items) { it.x = round(x + (it.x - x) * k); it.z = round(z + (it.z - z) * k); }
  }

  // What came from a file or the browser's store: only what is right is let in.
  function check(data) {
    if (!data || data.format !== FORMAT || data.version !== 1 || !Array.isArray(data.groups)) throw new Error("this isn't a file of saved groups");
    const goals = { low: 1, medium: 2, high: 3 };
    return data.groups.slice(0, MAX).map(g => {
      if (!g || typeof g !== "object" || !Array.isArray(g.items) || !g.items.length || g.items.length > MAX_ITEMS) throw new Error(`a group has to have 1 to ${MAX_ITEMS} things`);
      const lifts = g.items.filter(it => it && it.kind === "lift").length, rest = g.items.filter(it => !it || it.kind !== "lift");
      // A group's things have to be right as a mountain's; lifts alone need a blank one.
      const wrong = M.problems({ format: M.FORMAT, version: M.VERSION, name: g.name, creator: "x", type: "regular", level: "NZ1", proScores: goals, photoScores: goals,
        items: rest.length ? rest : [{ kind: "jump", x: 0, z: 0 }] });
      if (wrong.length || lifts > M.MAX_LIFTS) throw new Error(wrong[0] || "a group has too many lifts");
      for (const it of g.items) if (it.kind === "lift") for (const k of Object.keys(it)) if (!["kind", "x", "z", "rotation", "lift", ...Object.keys(M.KINDS.lift)].includes(k) || (k !== "kind" && !Number.isFinite(it[k]))) throw new Error("a group has a broken lift");
      return { name: g.name, items: g.items };
    });
  }
  const file = groups => JSON.stringify({ format: FORMAT, version: 1, groups }, null, 1) + "\n";

  // To begin with. z runs downhill.
  const READY = [
    { name: "Three jumps", items: [{ kind: "jump", x: 0, z: -60, rotation: 0, width: 10, height: 2.5 }, { kind: "jump", x: 0, z: 0, rotation: 0, width: 10, height: 3 }, { kind: "jump", x: 0, z: 65, rotation: 0, width: 12, height: 3.5, length: 14 }] },
    { name: "Rail garden", items: [{ kind: "rail", x: -9, z: -22, rotation: 0 }, { kind: "box", x: 0, z: -22, rotation: 0, length: 12 }, { kind: "rail", x: 9, z: -22, rotation: 0, height: 1, endHeight: 0.6 }, { kind: "box", x: -5, z: 12, rotation: 12, length: 14 }, { kind: "rail", x: 5, z: 12, rotation: -12, length: 16 }] },
    { name: "Start area", items: [{ kind: "gate", x: 0, z: 12, rotation: 0 }, { kind: "banner", x: -10, z: 10, rotation: 180, colour: 1 }, { kind: "banner", x: 10, z: 10, rotation: 180, colour: 2 }, { kind: "fence", x: -8, z: -12, rotation: 0, length: 20 }, { kind: "fence", x: 8, z: -12, rotation: 0, length: 20 }, { kind: "snowmobile", x: 13, z: -8, rotation: 40 }] },
  ];
  return { FORMAT, MAX, MAX_ITEMS, MAX_NAME, READY, middle, take, put, rotate, spread, check, file };
})();
if (typeof module !== "undefined") module.exports = Groups;
