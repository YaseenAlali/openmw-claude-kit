---
name: tile-cell
description: Build or change a new interior cell from scratch (rooms, corridors, a maze-like fort or dungeon) with tools/tilecell.py from an ASCII map of the Imperial small tileset (a fort or dungeon) or the Hlaalu house tileset (a manor, cellar or shop), then place things in it and teleport the player there. Use when the user wants a new interior that isn't a copy of a vanilla cell, or wants to change the layout of one made this way.
---

# Making an interior from scratch

Work from the kit root. **Read `docs/tilecell.md` first**: the map characters, the coordinates,
the Python API, and what is verified in game and what isn't.

## 1. Draw the map
- Start from `docs/tilecell-example.toml` (seven rooms and two corridor loops, checked in game). One
  character per 256-unit tile, north up: `#` corridor, `@` corridor end with a load door, `A`-`Z` room
  rectangles (at least 2x2), lowercase = a doorway on that room's edge (not on a corner).
- Leave a one-tile gap between a corridor and a room wall it shouldn't open onto, and between corridors
  that shouldn't join (adjacent `#` always connect).
- For "maze-like but easy": loops instead of long dead ends, every room reachable two ways, one or
  two short dead ends, a few rooms sharing a doorway directly.
- The cell name is its id, so check it's free first: `tools/ids.py find '^name' -t Cell`.
- Show the user the ASCII map when proposing or changing a layout. It's the quickest thing for them to
  comment on ("make B bigger", "link C to F").

## 2. Generate and build
- In a mod: a `layout.toml` in the mod folder; the mod's `gen.py` calls `tilecell.build(...)`, adds its
  refs with `lay.ref(...)`, writes `lay.records()` into the JSON its TOML includes. A cell on its own:
  `python3 tools/tilecell.py layout.toml -o records.json --kit kit`, plus a TOML with `include =
  ["records.json"]`.
- `python3 tools/build.py mod.toml` must say round trip OK. If tilecell stops, its message names the tile
  (col, row) to fix.
- A quick throwaway test goes in the scratchpad (mod folder with the TOML + records), the way
  the example's `Mazecell Test` was made.

## 3. Fill it
- NPCs and creatures: on room tiles off the walls (corridor spots FAIL placecheck as boxed in);
  random wanderers: `docs/tilecell-example-npcs.py`. Spots: `tools/spots.py "Cell" -p mods/<mod>/<mod>.omwaddon --near X Y`, then
  `tools/placecheck.py` (it runs hidden and muted; for wanderers check a copy with Wander distance 0).
- Doors in from another cell: the destination is `lay.exits[i][1]` or `lay.floor(col, row)`. The `@`
  door's own destination (`[[exit]]` or `door["destination"]`) must be an arrival spot from the
  target cell's pathgrid, never guessed.
- Clutter: inside the room, off tile centres, about 60 or more from the walls.

## 4. Show the user
- `python3 tools/play.py <mod or abs scratchpad path> --kit kit` (add `--fresh` for a clean profile). The kit
  puts them in the `start` room. Check `pgrep -a -x openmw` first: never start a second game over theirs.
- The first time a mod uses the pathgrid with NPCs, or an `@` door, look at it (or have the user look),
  and update "Verified vs not yet" in `docs/tilecell.md`.
- A new rotation fact, piece or gotcha goes into `docs/tilecell.md` right away.
