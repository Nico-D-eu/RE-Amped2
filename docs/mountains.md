# Player-made mountains

A mountain is a set of things placed on one of the game's own slopes: jumps,
half-pipe pieces, rails and obstacles, with a name, a creator and score
goals. It is a JSON file with placements and names in it and nothing else,
so it can be shared, checked and shipped. Everything of the game's comes
from the player's own copy when the mountain is built into a mod pack.

## How the game finds the ground

Worked out on 2026-12-23 (ML1; addresses in the USA and EU XBE).

- The level set is `[[[0x003ACDC8]+0x24]+0x4C]`: `{count, ?, ?,
  collision[count]}`; a collision is `{cells, ?, nodes, cells' table, ...}`.
- `nodes` is a tree over the whole level, 48 bytes a node: box (6 floats),
  axis (0-2, -1 in a leaf), split, count, list, two children.
- A cell is 72 bytes: box, vertex buffer (+0x18), vertex size (+0x1C: 28 for
  the terrain), node count (+0x20), its own tree (+0x24, 40 bytes a node, no
  count and list), triangle count (+0x28, u16; a
  strip's degenerate ones not counted) and primitive type (+0x2A: 5 a
  list, 6 a strip), indices (+0x2C), matrix (+0x30), layer bits (+0x34; 1 is
  the terrain), material (+0x38, +0x3C), powder per vertex (+0x40).
- `0x00040A40(set, point, layers, hit)` is the highest ground at x, z.
  `0x00040B20` (same arguments) is the ground nearest the point's height,
  what the rider's states use. Both write point.y, return al, `ret 16`.
- `0x000411C0` (eax = hit, edi = out) is a hit's normal. The 64-byte hit:
  layer, material, index, surface, three vertex pointers (+0x10), a sphere
  hit's points (+0x1C), weights (+0x2C, +0x30), powder (+0x34), turned round
  (+0x38), matrix (+0x3C).
- `0x00040C40` / `0x00040D10` are sweeps (camera, rider in the air), trees
  included.
- The rider: `[0x00383A10]`, position at +0xC50.

## File formats

- **`.rl`, rails.** `{1, count, file size}`, then 36 bytes a rail: material
  (300-306 on ML1 and BK1; -1 none), centre (3 floats), radius, points,
  three offsets, counted from byte 12: the points (3 floats each), the unit
  directions (points - 1), the up vectors (points - 1).
- **`.pgf`, models.** `{3.0, 0x0FFF0001, file size, geometry, texture bytes,
  textures, tail, 0x0FFF0001}`, 20 bytes a texture, the texture data, the
  geometry, the tail. The geometry is a material list, then `{0x0FFF0001,
  vertex bytes, index bytes, 0, 18 per sphere, ...}`, `0x0FFF0001`, the
  vertices, a 12-byte buffer header, the indices, a 12-byte buffer header,
  `0x0FFF0001`, the spheres (`42 0F`, centre, radius), 32-byte names and the
  mesh records. `CapitaArt.pgf` in `Objects.gfx` is the simplest whole one:
  one DXT1 256x256 texture with 9 levels, one mesh, a triangle list, 24
  bytes a vertex (position, normal packed 11:11:10, texture u, v). After the
  indices, the triangle count is the u32 at +0xAA and the vertex
  count the u32 at +0xFE.
- **Goals.** `<L>_Challenges.lua`: `HighScore1`-`3` are the pro scores and
  `MediaScore1`-`3` the photo scores, low, medium and high, in `Value`.
- **Placed objects.** `<L>_ScriptedObjectsMap.scm.lua`: an entry of type
  `ScriptedObjectInstance` with `PGFName`, `Pos` and `YRotation`.

### A level's terrain in `<L>.pgf`

The geometry is laid out in order: `0x0FFF0001`, a relocation list, the
header (`0x0FFF0001`, vertex bytes V, index bytes I, 0, 18 per sphere, ...,
spheres at +0x2C), `0x0FFF0001`, V bytes of vertices, a vertex buffer header
per sphere (12 bytes: `0x00800001`, offset into the vertices, 0), I bytes of
indices, an index buffer header per sphere (12 bytes: `0x00010001`, offset
into the indices, 0), `0x0FFF0001`, then the block that is loaded as one
image: the spheres, the names, the level tree, its lists and the cells. In
the file a cell's +0x18 and +0x2C are the numbers of its vertex and index
buffer. On ML1 that is 652 cells, starting where a record with buffer 0 and
vertex size 28 is followed 72 bytes on by one with buffer 1. The ground is
the cells with layer bit 1, vertex size 28 and strips.
