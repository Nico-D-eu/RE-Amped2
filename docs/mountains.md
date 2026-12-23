# Player-made mountains

A mountain is a set of things placed on one of the game's own slopes: jumps,
half-pipe pieces, rails and obstacles, with a name, a creator and score
goals. It is a JSON file with placements and names in it and nothing else,
so it can be shared, checked and shipped. Everything of the game's comes
from the player's own copy when the mountain is built into a mod pack.

## Making one

1. Open `tools/mountain-editor/index.html` in a browser (Chrome, Edge or
   Firefox; it needs no server and sends nothing anywhere).
2. *Open level…*: `game\Levels\ML1\ML1.gfx` from your own copy, or any
   other level. Add `ML1.res` to see the level's own rails in blue.
3. Pick a thing, click on the slope, drag it, turn it with R. The side view
   shows how it sits on the snow.
4. Give it a name, a creator and its goals, and save it.
5. *Copy and submit…* opens the *Submit a mountain* form on GitHub.

## Trying one

It takes the source code of RE-Amped2, Python 3, Java, and `unluac.jar` in
`tools/bin` ([tools/assets/README.md](../tools/assets/README.md)):

    python tools/mods/mountain.py build my-mountain.json --project "C:\Games\RE-Amped2"

`--project` is the folder of an installed RE-Amped2; without it, the
checkout's own `game` and `mods`. Start the game again, pick *Ride!* in Career
or Free Ride, then *Custom created runs*, and the mountain is in the list.
`mountain.py remove my-mountain` takes it out again. Without any mountain the
menus are the game's own.

A custom run has the mountain's name, its own start and its own two goals,
Pro and Photo score. The slope's sponsors, photo shoots, pros, gaps, tricks
and snowmen are left out. The run uses a copy of the career that is thrown
away, so nothing reached on it counts, and the career's own progress stays
as it is. All goals are open from the start of each visit.

The start is the slope's own start point that is closest uphill of the first
thing placed. With several lines down the slope there is one start for each.

## The file

    {
     "format": "re-amped2-mountain", "version": 1,
     "name": "First Tracks", "creator": "RE-Amped2",
     "type": "regular", "level": "ML1",
     "proScores": {"low": 10000, "medium": 20000, "high": 40000},
     "photoScores": {"low": 4000, "medium": 10000, "high": 20000},
     "items": [
      {"kind": "jump", "x": 1154, "z": 10.4, "rotation": -81,
       "length": 11, "width": 8, "height": 2.2}
     ]
    }

- `x` and `z` are metres on the level, the middle of the edge where a rider
  comes on. The height is the snow's; `lift` raises or lowers a thing.
- `level` is `ML1`, `ML2`, `LX1`, `LX2`, `BR2`, `BR4`, `BK1`, `AU2`, `HD2` or
  `NZ1`. The other five are the game's slopes for events (`BR1`, `BR3`,
  `BK2`, `AU1`) and lessons (`HD1`), which have no Pro and Photo scores.
- `rotation` is the riding direction in degrees, clockwise from +z.
- Kinds: `jump` (`curve`), `tabletop` (`top`), `roller`, `quarter`,
  `halfpipe`, `box` and `rail` (`endHeight`). Their sizes and limits are in
  `KINDS` in `tools/mods/mountain.py`. A size left out takes its default.
- At most 300 things and 256 KB. Anything the format doesn't know, an
  unknown field included, is refused: a mountain can't carry anything else.

The page and the tool share these rules. `python
tools/mountain-editor/test.py` checks that they agree, and that every
mountain in `content/mountains` is good.

## Taking a submission in

1. Copy the JSON from the issue into `content/mountains/<id>.json`, where
   `<id>` is the name in small letters with dashes. Take the text only,
   never an attached file.
2. `python tools/mods/mountain.py check content/mountains/<id>.json`. This
   refuses anything that isn't names, goals and placements.
3. Read the name and the creator; they are shown to players.
4. `python tools/mods/mountain.py build content/mountains/<id>.json`, then
   ride it: every element, both goals, and once past the last thing.
5. `python tools/mountain-editor/test.py`, commit the JSON file and close the
   issue. The installers build every file in `content/mountains`.

## Not yet (MVP2)

- Event mountains (`"type": "event"`): a start, gates, a time or a score to
  beat, on one line of the slope. With them, the game's event slopes.
- A start point of the mountain's own.
- Names for the start points, and scores kept from one visit to the next.
- Walls: an element's sides are drawn, and a rider goes through them.
- Trees and rocks on the line can't be taken away; place around them.
- A mountain with ground of its own, made from nothing in the editor. The
  game's side of it works (2026-12-23): `tools/mods/ground.py` puts a grid of
  heights in the place of a level's ground, and a custom run on it is ridden,
  jumped and fallen on like any other. See "A ground of one's own" below.
- Obstacles to ride into, more materials and colours, shadows.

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

`tools/mods/ground.py` reads and writes all of it; `ground_test.py` checks it
on the ten levels. What the image and the parts after it are:

- **The image is the lookup (a `.hit` file).** Ten u32: 4, its size, and where
  its parts start: level tree (40), its lists, cells, matrices, tiles' trees,
  tiles' lists, the same again, powder. The parts stand in the order level
  tree, lists, cells, tiles' trees, tiles' lists, powder, matrices.
- **Level tree:** 48 bytes a node, parents first: box, axis (-1 in a leaf),
  where it splits, cells under it, start in the lists (u16 cell numbers), two
  children (0 in a leaf).
- **A tile's tree:** 40 bytes a node: box, then axis, where it splits and two
  children (counted from the tile's first node), or in a leaf the number of
  triangles, their start in the tiles' lists (u16) and 0, 0.
- **A leaf's list:** the triangles, numbered by their place in the tile's
  strip. If the cell's +0x3C is 0xFFFF, runs of (triangles, surface) follow,
  for the triangles in that order; otherwise +0x3C is the surface of the whole
  tile.
- **Surfaces:** 404 powder snow (slow: 13 m/s on a 22 degree slope where 400
  gives 20), 403, 400, 151 rock, 150 on HD2.
- **Powder:** a float a vertex, metres, 0 to about 0.4; the cell's +0x40 is
  its first.
- **Vertex, 28 bytes:** position, normal (11:11:10), texture u and v (about
  0.15 a metre), 0. The sunlight picture is laid over the level by x and z:
  its u runs against x, its v with z, from `LightInfo` in `LevelInfo.lua`. It
  is white in the sun and black in the shade.
- **Winding:** the first triangle of a strip is anticlockwise seen from
  above with x to the right and z up. The other way round, the ground is
  drawn all the same, but the rider hangs under it, upside down.
- **After the names:** the draws, 48 bytes each: 0, first index, triangles, 6
  (a strip), two material numbers, ... One for each material in a tile. Then a
  record a buffer, 12 words, from byte 4: places in the lists of vertex and
  index buffers, number of draws, place of the first, of its sphere, bytes a
  vertex, **vertices**. With the wrong number of vertices the tile gets
  colours from other memory.
- A draw's material numbers can't be swapped for others; pick the draw that
  has them.

### A ground of one's own

`ground.replace(model, Ground(...))` keeps a level's materials and sky, sets
the new tiles in the buffers of the old ones and moves the level's buildings,
lifts and rocks out of sight. NZ1 suits it: no trees. A tile is 40 x 40
quads, and NZ1 has room for 39 (36 of 210 m were used).

Ridden on 2026-12-23 on NZ1, 1.26 x 1.26 km, 115,200 triangles: the rider
follows the ground within 1 cm, flies off a kicker made in the ground, falls
on a bad landing, is stopped by a rock wall; a jump placed by `mountain.py`,
photographers, goals and the results screen work.

Still the level's own: its boundary (`<L>.bnd`; below it the run ends, so
that is where a finish belongs), other riders' lines, sounds, the view from
the start screen's camera, trees. More materials in a tile than the level's
buffer has draws for takes writing the draws and records anew.
