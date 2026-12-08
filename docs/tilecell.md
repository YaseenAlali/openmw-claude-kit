# Building an interior from scratch (`tools/tilecell.py`)

New interiors don't have to be copies of a vanilla cell.
`tools/tilecell.py` lays out a cell from an ASCII map with the **Imperial small tileset**
(`in_impsmall_*`, the Ebonheart / Legion fort corridors and rooms) or, with `tileset = "hlaalu"`, the
**Hlaalu house tileset** (`in_hlaalu_*`, Balmora/Suran houses and Rethan Manor). It writes the pieces, meshless lights
and a **pathgrid**, so `spots.py` and `placecheck.py` work on the new cell just as they do on vanilla
cells. Example layout: `docs/tilecell-example.toml` (the "Mazecell Test" cell, walked and checked in game). Use the `tile-cell` skill.

## The map

One character per 256-unit tile, top row = north, column 0 = west:

| Char | Becomes |
|---|---|
| `.` | nothing |
| `#` | corridor: `hall_01` (straight), `corner_01`, `3way_01`, `4way_01`, `endcap_01` (dead end), chosen from which neighbours are open |
| `@` | a corridor end with a load door (`doorjam_01` + `loaddoor_01`) on its closed side; it needs exactly one open neighbour. `[[exit]]` entries give the destinations, in reading order |
| `A`..`Z` | room tile. One letter is one rectangle, at least 2x2: `r_corner_01` at the corners, `r_3way_01` along the walls, `r_center_01` inside. Any size works, because the room pieces tile |
| `a`..`z` | a room's edge tile with a doorway (`r_entr_01`) opening outward. Corners can't take one. The tile outside must be a corridor, or another room's doorway facing back (two rooms sharing a door, with no corridor between them: G↔A in the example) |

What connects: a corridor connects to every adjacent `#`/`@` and to doorways that face it. **Rooms only
connect through doorways**, so a corridor running alongside a room's wall stays sealed. Even so, leave a
one-tile gap there: the two wall meshes would overlap. The tool stops with a message naming the tile
for: a room that isn't a rectangle, a doorway on a corner or opening onto nothing, a corridor with no
open side, an `@` with more than one open side.

Coordinates: tile (col, row) has its centre at `x = col*256`, `y = (rows-1-row)*256`. **Every piece's
origin is at z 0; the floor is at z -128.** Ceilings are about 256 above the floor (vanilla stacks
levels 256 apart).

## Using it from a mod's gen.py

```python
import sys; sys.path.insert(0, str(WORKSPACE / "tools"))
import tilecell, tomllib
lay = tilecell.build(tomllib.loads(open("layout.toml").read()))   # pieces + lights laid out
x, y, z = lay.room_center("A")          # floor spot at a room's centre
x, y, z = lay.floor(col, row)           # floor spot at any tile's centre
lay.room_tiles("B")                     # [(col, row), ...];  lay.rooms["B"] = (col0, row0, col1, row1)
lay.ref("xx_chest", (x, y, z), rz)      # add your own ref to the cell (rz in radians), returns the dict
door, (ax, ay, az, arz) = lay.exits[0]  # '@' door ref (set door["destination"]) + arrival spot inside
records = lay.records()                 # [Light, Cell, PathGrid]: call it after your .ref()s
```

From the CLI, `python3 tools/tilecell.py layout.toml -o records.json --kit kit` writes the records and
a console kit (`coc` + `positioncell` into the `start` room) for `tools/play.py MOD --kit kit`. Include
`records.json` from the mod's TOML (`include = ["records.json"]`) and build with `build.py`.

- **NPCs:** place them on pathgrid points as always: `tools/spots.py "Cell" -p mods/<mod>/<mod>.omwaddon
  --near X Y`, then `placecheck.py`. The pathgrid has one point at every tile centre on the floor,
  linked to its walkable neighbours (inside a room, along corridors, through doorways). **Put them on
  room tiles off the walls** (`[t for t in lay.room_tiles(L) if not lay.walls(t)]`): corridors are one tile
  wide, so placecheck FAILs every corridor spot as "boxed in" (6 of 8 rays blocked within 150), and
  room edge tiles can warn. Wanderers placed in rooms walk the corridors anyway. Wander NPCs FAIL
  placecheck with "pushed N units" because they walk off: check a still copy (Wander distance 0, see
  `docs/pitfalls/testing-tools.md`). Example with random wandering NPCs: `docs/tilecell-example-npcs.py`.
- **Furniture and clutter** have no floor-spot helper. Keep them off the tile centres (the pathgrid) and
  inside the room, at least ~60 from a wall edge (the walls sit on the tile's outer boundary).
- **A door into this cell from elsewhere:** its destination is `lay.exits[i][1]` (the floor tile in
  front of an `@` door, facing inward), or any `lay.floor(...)`.
- **Look:** `ambient`, `sunlight`, `fog`, `fog_density`, `light_radius`, `light_color`, `light_every` in the
  layout. **Interior fog can't be made thick by the record:** it always runs from the camera (start =
  view distance × (1 − density)) to the view distance (`mwrender/fogmanager.cpp`; with "use distant fog" it
  ends at 16384), so density 1.0 is the max and a 5000-unit cell barely fogs at 7168. Darken the fog colour
  to fade the distance, or cut `camera.setViewDistance` from Lua in that cell for a real wall of fog. The default (warm 600-radius invisible lights, one per ~3x3 of room and every 4th corridor
  tile, ambient 70/60/55) looked right in game. Visible fixtures (sconces, chandeliers) aren't placed:
  they need wall and ceiling positions that the tool doesn't know yet.

## Verified vs not yet

- **Seen in game:** rooms, doorways (room↔corridor and room↔room), every corridor piece
  except `4way_01` (the example has none), lights.
- **Checked by tools and automated runs:** the pathgrid (round trip, `spots.py` reads it, placecheck passes
  on it, and actors Wander, Follow and Travel on it, e.g. walking to loot and picking it up) and the `@` door
  (orientation matched to vanilla; not looked at closely in game). Check both by eye the first time a mod
  uses them.

Other layout keys: `resting = true` lets the player rest (the default flags the cell
RESTING_IS_ILLEGAL, so only beds work).

## Hlaalu tileset (`tileset = "hlaalu"`)

The same map and helpers; the pieces are 256 apart with the floor 128 below the origin too. Found with
the neighbour count below over every vanilla `in_hlaalu_*` ref. At rz 0:

| Role | Piece | rz 0 |
|---|---|---|
| straight | `in_hlaalu_hall_center` | open N, S |
| corner | `in_hlaalu_hall_corner_01` | open N, E |
| 3-way | `in_hlaalu_hall_3way` | open N, E, W |
| 4-way | `in_hlaalu_hall_4way` | open all |
| dead end | `in_hlaalu_hall_end` | open S |
| room centre / side / corner | `in_hlaalu_room_center` / `room_side` / `room_corner` | – / wall N / walls S, W |
| room doorway | `in_hlaalu_room_entry` | wall W, with a doorway |
| open jamb on a doorway's edge | `in_hlaalu_doorjamb` | on the W/E edge at 0 or 180 (symmetric), N/S edge at 90/270 |
| load door | `in_hlaalu_doorjamb_load` + `in_hlaalu_loaddoor_01` | on the E edge; vanilla: rz = the room entry's rz + 180 |

Every doorway gets an open `in_hlaalu_doorjamb` on its wall edge (vanilla always has one there, with or
without an `in_hlaalu_door` in it). Not used yet: `room_door1`..`4` (other doorway shapes), `hall_stairs*`,
`room_stairs*`, `hall_rail`, `room_post`/`rail`, `hallt_*`/`roomt_*` (taller variants), `wall`. **Seen in game:
once, in one cellar; look the result over yourself.** The `@` load door is untested with this set.

**Hlaalu wall faces** (from the meshes, distance in from the tile edge): mid-tile 26 at the floor, 5 at
96..128 above it (where wall shelves hang), a cornice 73 in near the ceiling; **pilasters at the tile joints and
corners stand 41 in at the floor**, so anything on the floor across a joint needs 41+ from the edge (a trapdoor
at 17 clipped one). **Furnishing a Hlaalu room:** measure vanilla, don't guess. Sizes: `tools/meshbounds.py id ...`; check a new piece clears every floor object around it, vanilla's included (a trapdoor put in by eye went through a barrel). Heights above the floor and facings in
vanilla Hlaalu rooms (facing = the wall's angle N 0 / E 90 / S 180 / W 270, plus the turn): chest
`de_p_chest_02` +22, 70 off the wall, turn 0; wall shelf `furn_de_p_shelf_02` +108, 28 off, turn 0 (things
on it as deep as the shelf's origin, 28 off: redware +10, a small chest +16 with the shelf's facing; bottles' origins
are mid-bottle, so Cyrodiilic brandy +20, flin +18: at +10 they sink into the shelf); `furn_de_r_bookshelf_02` +85, 65 off in vanilla but **72 off** in ours (its legs, 206 x 52, then clear
the pilasters; at 65 they stood in one at a tile joint), and **12 out of a corner** (centred on a corner tile, its legs hit the side
wall), turn 180; barrels +38; `furn_de_r_table_07` +34
(things on it +32 above its origin, a candle's flame +47), chairs +46, 77 out from a long side; rugs +3;
`furn_uni_weaponrack_01` +130 (wall-mounted), 14 off, turn 9, scale 1.42; `furn_de_rm_winerack` +83, 56
off, turn 0; wardrobe `de_r_closet_01_empty` +85, 80 off; dresser `de_r_drawers_01_empty` +54, 64 off;
crates `crate_01_*` +37 (one stacked on another +101), 78 off; urns +47; baskets +40; sacks +12..+28;
tapestries `furn_de_tapestry_*` +236, 21 off, turn 180; a lantern on a hook: `furn_hook_01` +187, 30 off,
`light_de_lantern_05_128_s` +172, 38 off. **A trapdoor in a floor:** `ex_h_trapdoor_01` (its frame is 0..38
above its origin; sink it a few units), not `in_h_trapdoor_01` (that one hangs below its origin, a ceiling
hatch with a ladder: on a floor only its rim shows). Copy vanilla's height: floor -18 (Balmora Fighters Guild); floor -6 still stood proud. Measured from the meshes in Morrowind.bsa. **A garden that regrows:** vanilla's harvestable fungi (`flora_bc_mushroom_01..08`, `flora_bc_podplant_*`,
`flora_bc_shelffungus_*`) already have the RESPAWNS flag, so placing them is enough: the engine restocks them when the
cell loads after `iMonthsToRespawn` (`CellStore::respawn`). Vanilla planters full of them to copy: Vivec Telvanni
Alchemist, Tower of Tel Fyr Onyx Hall, Vos Varo Tradehouse, Tel Mora Berwen.
**To fill a room, copy whole vanilla corners** rather than placing pieces one by one (hand-placed rooms
look empty): in a small `gen.py`, take every ref inside a box of a vanilla cell, express its position and
rotation relative to the room piece it stands in, then rotate that onto the target room piece's wall. Whole
groups (a bed with its pillows, a wine rack with its bottles) copy the same way. Script to measure more: take each ref's
nearest room piece, its walls from the table above, and the ref's distance to them.

## How the rotation facts were found (to add another tileset)

Vanilla refs only (mesh sizes can now be read with `tools/meshbounds.py`, but openings can't): for every ref of a piece in every
vanilla cell, on a 128-aligned grid with rz a multiple of 90, count which of its four 256-away neighbours
hold another piece of the set, turned back into the piece's own frame. The open sides stand out clearly
(`hall_01` N 75 / S 71 / E 2 / W 2). The convention: **rz turns the piece clockwise seen from above**
(N→E→S→W). At rz 0 the pieces are:

| Piece | rz 0 |
|---|---|
| `hall_01` | open N, S |
| `corner_01` | open E, S |
| `3way_01` | open N, E, S |
| `4way_01` | open all |
| `endcap_01` | open S |
| `r_corner_01` | walls N, W |
| `r_3way_01` / `r_entr_01` | wall W (entr: with a doorway in it) |
| `doorjam_01` / `loaddoor_01` | on the W edge of a tile (offset 128 from the centre); 90 = N edge |

Unused so far: `r_entr_02`/`_03` (other doorway shapes), `r_pillar_01`, `stairs_01`, `spiral_*`
(stairs between levels 256 apart), `hall_02`/`_03`, `shutter_01`, `wall_01`. Velothi tombs
(`in_velothismall_*`) and Dwemer ruins (`in_dwrv_*`) are modular too, but their rooms are fixed meshes.
The same neighbour count would map their openings.

## Record gotchas (each hit while building this)

- Write floats as the shortest decimal for their float32 (`tilecell.f32`), and **leave `scale` out when
  it's 1.0** (tes3conv drops it). Either one breaks the build.py round trip.
- PathGrid `connections` is base64 of a **zstd** blob of little-endian u32s: `[total, neighbour indices of
  point 0, of point 1, ...]` (each point's `connection_count` says how many are its own). tes3conv
  re-compresses it with other settings, so `build.py` compares the decoded bytes. Python 3.14's
  `compression.zstd` reads and writes it.
- `coc` into an interior with no door leading in lands on an arbitrary spot, so kits follow it with
  `player->positioncell x y z rz "Cell"`.
