# Player-made mountains

A mountain is either a set of things placed on one of the game's own slopes
(jumps, half-pipe pieces, rails, scenery), or a **blank mountain**: ground
you shape yourself, with a start, a finish, runs and the same things on it.
It has a name, a creator and score goals. It is a JSON file with heights,
placements and names in it and nothing else, so it can be shared, checked and
shipped. Everything of the game's comes
from the player's own copy when the mountain is built into a mod pack.

## Making one

1. Open `tools/mountain-editor/index.html` in a browser (Chrome, Edge or
   Firefox; it needs no server and sends nothing anywhere).
2. *New blank mountain…* asks for a size, a shape and a steepness, and needs
   nothing from the game. See "A blank mountain" below. Or build on one of
   the game's slopes: *Open level…*: `game\Levels\ML1\ML1.gfx` from your own copy, or any
   other level. Add `ML1.res` to see the level's own rails in blue.
3. Pick a thing, click on the slope, drag it, turn it with R. The side view
   shows how it sits on the snow.
4. Give it a name, a creator and its goals, and save it.
5. *Copy and submit…* opens the *Submit a mountain* form on GitHub. A blank
   mountain can be too long to paste there; the page says so, and then you
   attach the saved file.

The page keeps your last mountain in the browser. *Go on with…* on the first
screen brings it back. Save it to a file all the same.

### A blank mountain

- **Shape:** raise, lower, smooth, flatten (to the height where you press),
  even slope (to the slope where you press), widen, narrow, roughen. Hold the
  left button and move. Ctrl and wheel sets the size, Shift and wheel the
  strength; Shift while pressing does the opposite of raise and widen. The
  right button turns the view.
- **Paint:** powder, groomed, ice, rock. *Rock where it's steep* does every
  face over 38 degrees.
- **Draw a run:** click a line down the hill and double-click at its end. It
  is carved in: level from side to side, always downhill, groomed, and the
  start and the finish go to its ends.
- **Trees:** plant them with a brush, mixed or one kind at a time, or *Plant
  the whole mountain* at once, with denser and thinner patches and none on
  rock or cliffs. There are six forests: firs, spruces and pines, gum trees
  and so on. Runs, marks and what you place stay clear; a run you draw, or a
  thing you place, takes away the trees in its way, and *Clear the way* does it
  for all of them. T hides the trees while you work. At most 5000.
- **Sky and mountains around:** any of the game's ten slopes lends its own,
  with its time of day, light and weather. Millicent 2 and Mt. Buller 2 are
  nights.
- **Lamps** shine under those two. They light the snow, the rider and what is
  placed near them, in warm, white, blue or red; the ring on the map shows how
  far. *Light the runs* puts them down both sides of every run you have drawn.
- **Vehicles** stand on the slope the way it goes, on their wheels or tracks.
- **Marks:** up to four starts, one finish (a ride ends inside its frame), and
  photographers, up to 60. Where a run has none for 80 m, one is put there,
  as the game's own mountains have them. A photographer's icon hangs over the
  nearest point of a run, so 6 to 11 m from the run is a good place.
- **Steepness** (G) colours the mountain by how steep it is. **Ride preview**
  (P) works out a ride down the first run: speed, time, jumps, how far and
  how high they go.

### A real mountain

*Real mountain...* makes a blank mountain out of measured heights, for example a
run in Trysil. It takes GeoTIFF files, the kind mapping agencies hand out:

- a **ground** model (DTM), in metres and on a map grid in metres (UTM);
- if there is one, a **surface** model (DOM or DSM) of the same place. What
  stands over the ground in it becomes the forest: trees where the real ones
  are, of about their height, at most 5000. The page tells the two apart by
  itself.

For Norway, this fetches both around a latitude and longitude, some 40 MB:

    python tools/mountain-editor/norway.py 61.3096 12.2154 --name trysil

In an installed RE-Amped2 it is `mountain-editor/norway.py`.

Or take the files from hoydedata.no. The page reads only the parts it needs,
so Kartverket's 15 x 15 km files of 1 GB open as well. It sends nothing.

Move the frame over the run. It turns so that the arrow points down the hill.
The finest heights, every 2.5 m, fit up to 1300 x 300 m; every 6 m, 3120 x 720 m.
*Snow evens out* smooths what snow would cover: stones, ditches, ruts. The snow
between the trees is groomed, and a first run finds its way down the open
ground. Then it is a blank mountain like any other.

*Steeper than it is* stretches the heights. Real park runs are 10 to 15 degrees
steep, and feel flat in this game: its own slopes are 20 to 28 degrees where
they are ridden (NZ1 45). 1.8 times brings most of them there. 1 keeps the
hill as it is.

Know this about the result:

- The heights are of summer ground, as old as the survey. A park's jumps are
  of snow, so they aren't there: build them. Runs cut since then have trees.
- *Whose heights are they?* goes into the file as `credit`, and the game shows
  it with the mountain. Kartverket's are free to use (CC BY 4.0) when it says
  "© Kartverket". Only use heights you may share.
- Don't copy lines out of OpenStreetMap into a mountain you share: its licence
  (ODbL) would come along. Looking up where a park is, is fine.
- Leave out logos and sponsors.

With a thing picked: Ctrl and wheel turns it, Shift and wheel sizes it, Alt and
wheel pitches it, Ctrl+Shift and wheel raises it, the arrow keys nudge it.

### Jumps and half-pipes

They are heaps of snow: they slope down to the ground on every side, take the
snow's texture, light and shadows, and a line of dye marks the lip.

- **How hard a jump is:** green, blue, red or black, by the angle of its lip
  and by its height. The harder of the two decides:

  | | Lip up to | Height up to |
  |---|---|---|
  | Green | 14 degrees | 1.2 m |
  | Blue | 22 degrees | 2.2 m |
  | Red | 30 degrees | 3.6 m |
  | Black | steeper | higher |

  The four buttons set what new jumps and tabletops look like, and reshape the
  ones that are picked. Change a size yourself, and the grade and the colour of
  the lip follow. The grades are this project's own, after how parks mark them.
- **Draw a pipe:** click where it starts, click the points its middle follows,
  and click the last point again (or double-click, or press Enter) to end it.
  Begin or end at the end of another half-pipe and the two become one. It is
  red while a turn is too sharp. Drag the round marks of a picked pipe to bend
  it. Its walls rise out of the slope at the top and run out at the bottom.

  The game keeps you in it: go up a wall, and you land back inside. Its own are
  17 to 34 m wide and 4 to 12 m deep, on slopes of 15 to 30 degrees; a small
  one on a flat slope runs out of speed.
- **Shape of a rail:** straight, a curve to either side, an S-bend, a kink
  (down, flat, down) or a rainbow, under *Shape* with a rail picked.

### What the game's own slopes have

Measured on seven of them: ground of 20 to 28 degrees, rails mostly 15 to 28 m
long (some 60) and 1 to 2 m high, more than half of them bent, and 4 to 7 m down
behind a typical lip. Much of that is the ground itself: a lip that rises and
falls away to a steep landing, a hollow with high sides. The brushes make
those, and they do more for a run than one more jump on an even slope.

### Spacing

A run feels empty with more than 40 m between things. A rider who holds A does
about 20 m/s (72 km/h), one who doesn't 14 m/s, so 20 to 30 m of open snow after a
landing is a second or two: time to line up the next one. Put two or three
choices next to each other, 8 to 10 m apart: a jump with a rail on one side and
a box on the other. A deck is right when that rider lands 3 to 5 m past its
end, about 9 m of flight for blue and 12 m for red. Keep the ends of rails
under 1 m, or their posts stop whoever rides beside them. Trysil, Geilo and
Tryvann Park in `content/mountains` are made this way; open them to see.

### Saved groups

Pick several things with Ctrl and click, or with *Pick an area*, and drag, turn
or copy them together. Shift and wheel spreads them. *Save as a group* keeps
them under a name, to be placed again on this mountain or on another one; a
group turns to face downhill where you put it. Groups stay in the browser;
*Save to a file* and *Open file…* take them to another one or to a friend.
Trees and marks aren't part of a group. The page comes with three to start with.

## Trying one

In an installed RE-Amped2, drag the saved file onto `Add my mountains.cmd`.
On Linux, put it in `my-mountains` and run `./add-my-mountains.sh`. Both make
every mountain in `my-mountains` ready to ride, take out those whose file is
gone, and leave the mountains of the release alone. They need the RE-Amped2
menus. The installer makes them again after an update.

From the source code it takes Python 3, Java, and `unluac.jar` in `tools/bin`
([tools/assets/README.md](../tools/assets/README.md)):

    python tools/mods/mountain.py build my-mountain.json --project "C:\Games\RE-Amped2"

`--project` is the folder of an installed RE-Amped2; without it, the
checkout's own `game` and `mods`. Start the game again, pick *Ride!* in Career
or Free Ride, then *Custom created runs*, and the mountain is in the list.
`mountain.py remove my-mountain` takes it out again. Without any mountain the
menus are the game's own.

A custom run has the mountain's name, its own start and its own two goals,
Pro and Photo score. The slope's sponsors, photo shoots, pros, gaps, tricks
and snowmen are left out. What you
reach there is kept for the career you ride with: the goals, your best scores
and the skill points, which count on the game's own runs too. The game's own
goals and your rank stay as they are.

On one of the game's slopes, the start is the slope's own start point that is
closest uphill of the first thing placed. With several lines down the slope
there is one start for each. A blank mountain has the starts you put on it.

## The file

    {
     "format": "re-amped2-mountain", "version": 1,
     "name": "My Mountain", "creator": "Me",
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
  `halfpipe`, `box` and `rail` (`endHeight`), which can have a `pitch`; and
  the scenery `gate`, `fence`, `lift` (it runs; chairs or gondolas) and `lamp`
  (`reach`, `colour`), both on a blank mountain only, `banner`, `snowcat`,
  `snowmobile`, `bus` and `helicopter`, which follow the slope and can have a
  `pitch` too, and `cabin` (`length`, `width`, `height` of its walls, `colour`:
  timber, red, dark or white), which stands upright on a stone foot and looks,
  with its door and terrace, where its `rotation` points. Their sizes and limits are in
  `KINDS` in `tools/mods/mountain.py`. A size left out takes its default.
- A `halfpipe` has a `length`, or `points`: `[[40, 0], [80, 12]]` are the points
  its middle goes through after `x` and `z`, in metres forward and to the right
  of its `rotation`. Up to 40, at least 4 m apart, 10 to 600 m in all, and no
  turn tighter than half the width and 2 m.
- A `rail` has a `length` and an `endHeight`, or `points`: `[[10, 0, 0.8], [16, 2, 1.5]]`
  are metres forward, to the right, and over the snow there. It starts at
  `height` and is straight between them. Up to 40, at least 1 m apart, 2 to
  150 m in all, and no more than 45 degrees of turn at a point.
- What a rider runs into stops them: vehicles, posts, fences, banners,
  cabins, lift masts, and the sides of boxes and rails where they stand more
  than 1 m over the snow (a rider gets on what is lower). Jumps and half-pipes
  are snow, and are ridden up from any side. The page's ride
  preview says when something stands in the way of the first run.
- At most 300 things, 6 lifts and 1 MB. Anything the format doesn't know, an
  unknown field included, is refused: a mountain can't carry anything else.

The page and the tool share these rules. `python
tools/mountain-editor/test.py` checks that they agree, and that every
mountain in `content/mountains` is good.

A blank mountain has these too:

     "level": "NZ1",
     "ground": {"tilesX": 5, "tilesZ": 5, "step": 5,
                "heights": "eJy...", "surfaces": "eJz..."},
     "starts": [{"x": 960, "z": 500, "rotation": -90}],
     "finish": {"x": 80, "z": 500, "rotation": -90, "width": 80, "length": 40},
     "runs": [[[960, 500], [700, 520], [80, 500]]],
     "photos": [{"x": 500, "z": 515}],
     "trees": {"forest": "ML1", "count": 2300, "places": "eJx..."}

- `level` is the slope whose sky, mountains around, light and snow it borrows:
  any of the ten above.
- `credit`, up to 80 characters, says whose heights a real mountain is made of.
  Any mountain can have it.
- `trees` can be left out. `forest` is the level whose trees they are: `ML1`,
  `LX1`, `BR2`, `BK1`, `AU2` or `HD2`, on any sky. `places` has 6 bytes a tree,
  then zlib and base64: its kind (u8, the place in the forest's list in
  `FORESTS` in `tools/mods/trees.py`), its size (u8, 0 to 255 for 0.5 to 1.5
  times the usual), x and z (u16, 0 to 65535 over the ground). Which model of
  its kind it is and how it is turned follow from the place.
- The ground is a grid of `tilesX` x `tilesZ` tiles of 40 x 40 squares, each
  `step` metres (2.5 to 6). A tile count is 2 to 13 each way and 39 in all.
- `heights` is one number for each corner, in steps of 2 cm, row by row (x
  first): u16, little-endian, each stored as what it adds to the corners
  before it (left + above - above left), then zlib and base64. `surfaces` is a
  byte a square: 0 powder, 1 groomed, 2 ice, 3 rock.
- All points are metres from the grid's corner and at least 6 m inside it.
- `runs` are lines downhill, at most 8 of 100 points. The first is the one the
  photographers and the preview follow.

## Taking a submission in

1. Copy the JSON from the issue into `content/mountains/<id>.json`, where
   `<id>` is the name in small letters with dashes. Take text only: pasted,
   or an attached `.json` file. Never an archive or anything else.
2. `python tools/mods/mountain.py check content/mountains/<id>.json`. This
   refuses anything that isn't names, goals and placements.
3. Read the name, the creator and the credit; they are shown to players. A
   real mountain needs a credit, and a licence that lets the project ship it:
   add both to `NOTICE.md`.
4. `python tools/mods/mountain.py build content/mountains/<id>.json`, then
   ride it: every element, both goals, and once past the last thing.
5. `python tools/mountain-editor/test.py`, commit the JSON file and close the
   issue. The installers build every file in `content/mountains`.

## Not yet (MVP2)

- Event mountains (`"type": "event"`): a start, gates, a time or a score to
  beat, on one line of the slope. With them, the game's event slopes.
- Names for the start points.
- Trees and rocks on a level's line can't be taken away; place around them.
- Lift chairs, cables and the arm of a lamp are ridden through. So is the bar
  of a rail, whose posts stop a rider only where it is over 1 m high.
- Lamps light no trees, and cast no shadows.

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
- `0x00040C40` is how far a ball gets: eax the level set, ebx where the answer
  goes (0 to 1, the share of the way), and on the stack the ray (from, way),
  the ball's radius, layers, hit, 0; `ret 20`. Layers: 1 the terrain, 2 and 4
  things and walls, 8 the trunks. The rider's body (`0x00194A80`, a ball of
  0.8 m) asks it each frame, on the snow as in the air, and does the rest: a
  brush, a push or a crash. `0x0003D950` asks too, with 0.5 m.
- What a wall is made of (hit +0xC) gives the sound. By the order of the
  game's sounds and by where the levels have them: 200 wood, 201 to 203 trees,
  205 a padded pole, 206 a mesh fence, 207 metal, 150 to 155 rock.
- Which way round a hit's three corners go, `mountain.c` finds out from the
  game's own `0x000411C0` at the first hit.
- A placed model can have a collision of its own, one more in the level set
  with its node's matrix. The snowcat, the bus, the snowmobile and the
  helicopter have; the game's banners don't (and their picture is laid on
  askew, so a mountain's banners are drawn by the tool). It only fits a
  model in its own size, so for any other the game is told to pass over it
  (`mountain.bin` lists the places) and the tool's boxes stand in.
- `ObjectScale` in a level's script is for the height alone (`0x00240850`
  makes the matrix with 1, scale, 1). `mountain.c` gives a mountain's own
  objects the same for length and width.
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
- **Photographers** hang 9 to 10 m over the snow in the game's own mountains,
  18 to 43 of them, 65 to 115 m apart.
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
the new tiles in the buffers of the old ones and leaves one triangle without
an area of the level's buildings, lifts and rocks. A tile is 40 x 40 quads.
NZ1 has room for 39, the others for more.

**Memory:** the game loads a level into a heap of 20 MB. It holds the `.pgf`,
the light pictures and the trees, and when it is full the game ends as if you
had quit (the log says `Boom.xbe`). What is hidden has to go from the file,
and a tile only has the corners its surfaces use: 25 tiles on ML1 with 2500
trees make a `.pgf` of 7 MB, against the level's own 12.

The largest there is has been ridden too: 3.1 x 0.7 km, 39 tiles with all four
surfaces in each, a lift 2.4 km long.

Ridden on 2026-12-23 on NZ1, 1.26 x 1.26 km, 115,200 triangles: the rider
follows the ground within 1 cm, flies off a kicker made in the ground, falls
on a bad landing, is stopped by a rock wall; a jump placed by `mountain.py`,
photographers, goals and the results screen work. The draws are written anew
(a record has their number and place), so a tile can have any mix of surfaces.

**Snow on top of it:** `ground.dress(model, piled)` draws jumps and half-pipes
as part of the level's own tiles, with its packed snow. As objects of their own
they looked like grey slabs, because the game lights objects another way than
the slope. It works on a blank mountain and on the game's levels. The lookup for
riders isn't touched; what is ridden comes from `mountain.bin`. On a blank
mountain `shade` puts their shadows in the light picture.

`tools/mods/blank.py` makes the rest of the level fit:

- **`.bnd`, the boundary.** Three polygons, `{u32 n, n x (x, y, z)}`: the
  finish (inside it the run ends), the edge that warns, the hard edge. Then
  `{u32 n, n x (from xyz, to xyz)}`: the lines of the runs, downhill.
- **The mountains around** are one mesh that goes on under the level, a
  corner every 30 m or so. `ground.py` moves it round the new ground, hides
  what is under it and bends the rest to meet its edge within 900 m.
  Whatever else stood within the level (ponds, fences, cables, strips of lit
  snow, some over 100 m long) is hidden too.
- **The hole in them:** they stop where the level's own ground was, 28 to 72%
  of what lies around a small mountain. The game doesn't clear the picture
  before it draws, so a hole shows what was there a moment ago: smeared trees,
  repeated lamps, white slabs that crawl as the view moves. `fill` closes it
  with a corner every 24 m, in the mountains' own picture, which lies on them
  straight from above.
- **Textures:** snow repeats every 5 to 7 m, ice every 12, rock every 20 to 60.
  Rock laid like snow turns into rows of dots.
- **`.rl`** (rails) with nothing in it: `{1, 0, 12}`, and then the mountain's.
- **`.hp`** (half- and quarter-pipes): `{1, count, bytes}`, then 41 bytes for
  each: a sphere (4 floats), the number of points, where the points and the
  flags are (from byte 12), a direction along the lip (uphill, with x turned
  round), and 1 for a quarter-pipe or 0 for a half-pipe. The points are an
  outline: down along one lip and back along the other, always the same way
  round. A flag a side of it: 1 for a lip, 0 for an open end. In the air over
  an outline the game steers a rider back inside it. Without one a wall is a
  jump like any other, and the rider lands outside. `add_pipes` writes them,
  on the game's own slopes behind those they have.
- **Shadow outlines** (16 bytes a corner, only in AU2 and HD2): a corner with 0
  as its fourth number is a direction of the light, not a place. Moved like a
  place it throws a shadow a kilometre long, so `surround` hides them.
- **Photographers:** two lists `ScriptedObjectData` of one length in
  `<L>_MediaObjectsMap`: the icons, about 10 m up, and the people.
- **Lifts:** a `LiftChairManager` in the level's objects names a chair model,
  how far apart, a speed and a path; `<L>_Lifts.pth` has the paths as closed
  loops of nodes. Plain Lua text is read as well as compiled.
  On another sky the level's own `LiftChairManager`s are taken out.
- **Where it is:** each level's box is in another place and at another height,
  and the mountains around are made for it. The lowest snow goes a quarter up
  that box. `MinPanoExt` and `MaxPanoExt` in `LevelInfo.lua` say what the light
  picture of the mountains around covers, and move with them.
- **Light:** `Lightmap.xpr` is DXT1 or, on the two night slopes, DXT3: there the
  moon's light is the alpha, and the colours are the lamps, black without any.
  ML2's has smaller copies too. The shadows of the hill and of the trees are
  drawn into it. The sun is where `LensFlare` says; LX1, ML2 and AU2 have none.
  The alpha is the brightness of everything there, so it is raised in a lamp's
  light too, or no lamp would show in a shadow.
- **Ice** (400) has no look of its own on LX1, LX2 and BK1: it is drawn as
  packed snow there, and rides as ice.
- **The start screen's camera** is `CamLoc` and `CamDir` in the drop points.
- **`<L>_BlowingSnow.lua` has to be empty.** Its emitters are placed on the
  ground, and one with no ground under it crashes the game as a ride starts,
  without a crash report.
- A level with nothing in the extra ground to ride (`src/mountain.c`) is fine.

Still the level's own: sounds, the sky, the mountains far away, the weather.

### Lamps

`tools/mods/lamps.py`; `lamps_test.py` checks it without the game's files. A
lamp is four things: a post among the mountain's shapes, a pool of colour in the
light picture, a record in `DynamicLights.CFG` and its glow.

- **`DynamicLights.CFG`** is in `<L>.res` of ML2 (65 lamps) and AU2 (245) only.
  A count, then 140 bytes a lamp: nine rows of red, green and blue (spherical
  harmonics: even; along y, z, x; xy, yz, 3zz-1, xz, xx-yy), the place, the
  direction, the cosine of half the cone, and the range. How bright: `(cos -
  edge) / (1 - edge) * (1 - (depth / range)^2)`.
- Then a grid: how many cells along x and z, the largest x and z, the size of a
  cell, how many bytes of lists. The lists (a count and the lamps' numbers, 16
  bits each), and an offset to one for every cell. Both ways count down from
  the largest x and z.
- A mountain without lamps gets one black lamp far below, or the level's own
  would light its riders.
- **Only people are lit by it.** The level's scenery has its lamplight painted
  in. `src/mountain.c` works out the same light at the place of what a mountain
  has, and adds it while that is drawn ("Light on models" in
  [DEVELOPING.md](DEVELOPING.md)).
- A model is lit as a whole, at its place. So with lamps about, what stands in
  the same 40 m is a model of its own, and its place is moved to where the lamp
  is as bright as on the snow under the model on average.
- **The glow** is a halo and a beam on the game's additive material, with
  `ProChallengeBeam.PGF` as the template and a picture drawn by the tool.

### Vehicles

An object in the level's script only has a turn round the upright. The way up
is at the end of its name (`REA_7_T-0.1204_0.2210`, x and z of a unit vector),
and `src/mountain.c` turns its matrix once. The way up is that of the snow under
the wheels, `FOOT` in `mountain.py`. The game's snowmobile is 9 m long; the
tool makes it about 3.

### Trees

`tools/mods/trees.py` reads and writes them; `trees_test.py` checks it for all
six forests. Every level but NZ1 has two files in its `.res`. NZ1 has none, but
its `.LVL` names them, and with them in place it shows them.

**`<L>.trees`**, what is drawn: version 2.3 (f32), number of models, groups and
textures, a mark `0xFF000000`, a texture pack (XPR0), a mark, then vertices for
the flat pictures (count, 20 bytes each, a declaration), a mark, the models, a
mark, the groups, a mark, and the trees' own light picture.

- A group: 7 floats (middle and top, middle and bottom, radius), u16 trees,
  22 bytes a tree (u16 model, turn, size, place), u32 first vertex, u32
  triangles, u8 1. The largest on the disc has 60 trees and is 93 m wide.
- The flat pictures are what is seen beyond 200 m, where the models aren't
  drawn, up to 1200 m. A tree has the same number of triangles as every other
  of its model, in the order of the group's trees. A corner has its place, two
  i16 that go with the light and the tree's turn, and its place in the picture
  (u16 / 65535). A new tree takes those of the tree that is turned most like it.

**`<L>.treehit`**, the trunks: `{4, size, nodes, 24, items, where}`; nodes of 40
bytes: box, then axis, where it splits and two nodes, or a count and the first
item; items of 24 bytes: place, radius, what it is made of (200 to 202), height.
Each item is in one leaf, on the side of its near edge. HD2 has version 3, with
a turn in place of the material; version 4 works there. BK1's count is too low.

### How fast a rider goes

Measured on 2026-12-23 in the running game (position 30 times a second,
straight down, no input). The preview in the editor uses these.

- On a slope the rider speeds up by 12 m/s2 times its sine, less 0.17 (flat
  snow takes 14.4 m/s down to 12.3 in 12 s; a 20 % climb stops a rider in 35 m).
- Each surface has a top speed, the same from 6 to 31 degrees: powder (404)
  13.5 m/s, groomed (403) 14.4, ice (400) 19.3, rock (151) 11.7.
- On groomed snow, the stick forward gives 17.1 and A held 20.3. Letting go
  brings it back to 14.4 in about 2 s. The stick back brakes to a stop.
- In the air a rider falls with 15.5 m/s2, so jumps are shorter than one would
  think: the default jump on a 17 degree slope gives about 10 m.

