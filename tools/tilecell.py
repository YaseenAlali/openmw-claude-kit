#!/usr/bin/env python3
"""Build an interior cell from scratch out of a modular tileset (Imperial small or Hlaalu), from an ASCII map.

usage: tilecell.py layout.toml [-o records.json] [--kit FILE]
       (or import it: `from tilecell import build`; see docs/tilecell.md)

The layout TOML:
  cell = "My Cell"              # the interior's name (= its id)
  light = "xx_tile_light"       # id of the meshless light record it writes (use the mod's prefix)
  start = "A"                   # optional: room the --kit file puts the player in
  tileset = "impsmall"          # optional: "impsmall" (Imperial fort, default) or "hlaalu" (Hlaalu house)
  map = '''...'''               # one character per 256-unit tile, top row = north:
     .       nothing
     #       corridor (hall / corner / 3-way / 4-way / endcap chosen from its open sides)
     @       corridor end with a load door on its closed side (exactly one open neighbour)
     A..Z    room tile (each letter one rectangle, at least 2x2)
     a..z    a room's edge tile with a doorway, opening outward onto a corridor or another room's doorway
  [[exit]]                      # optional, one per '@' in reading order (left to right, top to bottom):
  cell = "Balmora"              # where that door leads (destination of the load door)
  pos = [x, y, z]
  rz = 0.0                      # radians
  # resting = true               # optional: allow resting (default: resting here is illegal, beds only)
  # optional look: ambient = [r,g,b], sunlight = [r,g,b], fog = [r,g,b], fog_density = 0.75,
  #                light_radius = 600, light_color = [255,190,120], light_every = 4 (corridor tiles per light)

Writes the Light record, the Cell (every piece, the lights, the doors) and a PathGrid (a point on the floor
of every tile, linked wherever you can walk), so tools/spots.py and placecheck.py work on the new cell.
The rotation facts are in docs/tilecell.md.
"""
import argparse, base64, json, math, struct, sys, tomllib
from compression import zstd
from pathlib import Path

T = 256          # tile size
FLOOR = -128.0   # floor height: piece origins sit at z 0, 128 above the floor
ORDER = "NESW"   # clockwise; rz = 90 deg * k turns a piece's sides N->E->S->W k times
DV = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}  # (col, row) step; rows grow southward

# Each piece with the sides that are open (corridors) or walled (rooms) at rz 0. Door pieces sit on a tile
# edge: the side given is the edge they stand on at rz 0. docs/tilecell.md says how these were found.
TILESETS = {
    "impsmall": {
        "hall": ("in_impsmall_hall_01", "NS"), "corner": ("in_impsmall_corner_01", "ES"),
        "3way": ("in_impsmall_3way_01", "NES"), "4way": ("in_impsmall_4way_01", "NESW"),
        "end": ("in_impsmall_endcap_01", "S"),
        "r_center": ("in_impsmall_r_center_01", ""), "r_side": ("in_impsmall_r_3way_01", "W"),
        "r_corner": ("in_impsmall_r_corner_01", "NW"), "r_entry": ("in_impsmall_r_entr_01", "W"),
        "r_jamb": None,
        "jamb": ("in_impsmall_doorjam_01", "W"), "loaddoor": ("in_impsmall_loaddoor_01", "W"),
    },
    "hlaalu": {
        "hall": ("in_hlaalu_hall_center", "NS"), "corner": ("in_hlaalu_hall_corner_01", "NE"),
        "3way": ("in_hlaalu_hall_3way", "NEW"), "4way": ("in_hlaalu_hall_4way", "NESW"),
        "end": ("in_hlaalu_hall_end", "S"),
        "r_center": ("in_hlaalu_room_center", ""), "r_side": ("in_hlaalu_room_side", "N"),
        "r_corner": ("in_hlaalu_room_corner", "SW"), "r_entry": ("in_hlaalu_room_entry", "W"),
        # a room doorway takes an open jamb on its wall edge (vanilla puts a door in it, or not)
        "r_jamb": ("in_hlaalu_doorjamb", "E"),
        "jamb": ("in_hlaalu_doorjamb_load", "E"), "loaddoor": ("in_hlaalu_loaddoor_01", "E"),
    },
}


def f32(v):
    """Shortest decimal that is the same float32 (tes3conv round trips need it)."""
    f = struct.unpack("f", struct.pack("f", v))[0]
    return next(x for x in (float(f"{f:.{p}g}") for p in range(1, 10)) if struct.pack("f", x) == struct.pack("f", f))


def fit(base, want):
    """k such that the piece's base sides turned k*90 deg clockwise are `want`."""
    for k in range(4):
        if {ORDER[(ORDER.index(d) + k) % 4] for d in base} == set(want):
            return k
    raise ValueError(f"no rotation of {base} gives {want}")


class Layout:
    def __init__(self, spec):
        self.spec = spec
        self.name = spec["cell"]
        self.ts = TILESETS[spec.get("tileset", "impsmall")]
        rows = spec["map"].strip("\n").split("\n")
        self.H = len(rows)
        self.grid = {(c, r): ch for r, line in enumerate(rows) for c, ch in enumerate(line) if ch != "."}
        self.refs, self.errors = [], []
        self.rooms = {}   # letter -> (col0, row0, col1, row1)
        self.exits = []   # (door ref, arrival (x, y, z, rz)) per '@'
        self.edges = set()  # walkable links between tiles, for the pathgrid
        self._rooms()
        self._pieces()

    # --- coordinates ---------------------------------------------------------------------------------
    def xy(self, c, r):
        """World x, y of a tile's centre."""
        return float(c * T), float((self.H - 1 - r) * T)

    def floor(self, c, r):
        """A spot on the floor at a tile's centre: (x, y, z)."""
        return (*self.xy(c, r), FLOOR)

    def room_tiles(self, L):
        c0, r0, c1, r1 = self.rooms[L]
        return [(c, r) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)]

    def room_center(self, L):
        c0, r0, c1, r1 = self.rooms[L]
        return ((c0 + c1) / 2 * T, (self.H - 1 - (r0 + r1) / 2) * T, FLOOR)

    def ref(self, rid, pos, rz=0.0, **extra):
        """Add a reference to the cell (pos in world units, rz in radians). Returns the ref dict."""
        r = {"mast_index": 0, "refr_index": len(self.refs) + 1, "id": rid, "temporary": False,
             "translation": [f32(v) for v in pos], "rotation": [0.0, 0.0, f32(rz)], **extra}
        self.refs.append(r)
        return r

    # --- layout ----------------------------------------------------------------------------------------
    def _rooms(self):
        tiles = {}
        for t, ch in self.grid.items():
            if ch.isalpha():
                tiles.setdefault(ch.upper(), []).append(t)
        for L, ts in tiles.items():
            cs, rs = [t[0] for t in ts], [t[1] for t in ts]
            b = (min(cs), min(rs), max(cs), max(rs))
            if len(ts) != (b[2] - b[0] + 1) * (b[3] - b[1] + 1) or b[2] == b[0] or b[3] == b[1]:
                self.errors.append(f"room {L} is not a rectangle of at least 2x2")
            self.rooms[L] = b

    def walls(self, t):
        c, r = t
        c0, r0, c1, r1 = self.rooms[self.grid[t].upper()]
        return {d for d, on in (("N", r == r0), ("S", r == r1), ("W", c == c0), ("E", c == c1)) if on}

    def step(self, t, d):
        return (t[0] + DV[d][0], t[1] + DV[d][1])

    def door_side(self, t):
        w = self.walls(t)
        if len(w) != 1:
            self.errors.append(f"doorway at col {t[0]} row {t[1]} is not on a plain wall edge (not a corner)")
            return None
        return next(iter(w))

    def _faces(self, n, t):
        """Is tile n a doorway that opens onto tile t?"""
        ch = self.grid.get(n, ".")
        return ch.islower() and self.door_side(n) and self.step(n, self.door_side(n)) == t

    def _link(self, a, b):
        self.edges.add((min(a, b), max(a, b)))

    def _put(self, role, pos, want):
        """Add the tileset's piece for a role, turned so its base sides become `want`."""
        rid, base = self.ts[role]
        return self.ref(rid, pos, math.radians(90 * fit(base, want)) if base else 0.0)

    def _edge(self, x, y, d):
        """World x, y of the middle of a tile's edge on side d."""
        return x + DV[d][0] * T / 2, y - DV[d][1] * T / 2

    def _pieces(self):
        exits = list(self.spec.get("exit", []))
        jambs = set()
        for t, ch in sorted(self.grid.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            x, y = self.xy(*t)
            if ch in "#@":
                opens = set()
                for d in ORDER:
                    n = self.step(t, d)
                    if self.grid.get(n, ".") in "#@" or self._faces(n, t):
                        opens.add(d)
                        self._link(t, n)
                if ch == "@":
                    if len(opens) != 1:
                        self.errors.append(f"door end at col {t[0]} row {t[1]} needs exactly one open side")
                        continue
                    o = next(iter(opens))
                    back = ORDER[(ORDER.index(o) + 2) % 4]
                    self._put("hall", (x, y, 0.0), {o, back})
                    ex, ey = self._edge(x, y, back)
                    self._put("jamb", (ex, ey, 0.0), back)
                    e = exits.pop(0) if exits else None
                    door = self._put("loaddoor", (ex, ey, 0.0), back)
                    if e:
                        door["destination"] = {"translation": [f32(v) for v in e["pos"]],
                                               "rotation": [0.0, 0.0, f32(e.get("rz", 0.0))], "cell": e["cell"]}
                    face = {"N": 0.0, "E": math.pi / 2, "S": math.pi, "W": -math.pi / 2}[o]
                    self.exits.append((door, (x, y, FLOOR, face)))
                    continue
                role = {1: "end", 3: "3way", 4: "4way"}.get(len(opens))
                if len(opens) == 2:
                    role = "hall" if opens in ({"N", "S"}, {"E", "W"}) else "corner"
                if not role:
                    self.errors.append(f"corridor at col {t[0]} row {t[1]} has no open side")
                    continue
                self._put(role, (x, y, 0.0), opens)
                continue
            if not ch.isalpha():
                self.errors.append(f"unknown map character {ch!r} at col {t[0]} row {t[1]}")
                continue
            w = self.walls(t)
            for d in ORDER:  # floor links inside the room
                n = self.step(t, d)
                if self.grid.get(n, ".").upper() == ch.upper() and self.grid.get(n).isalpha():
                    self._link(t, n)
            if ch.islower():
                d = self.door_side(t)
                if not d:
                    continue
                n = self.step(t, d)
                if not (self.grid.get(n, ".") in "#@" or (self.grid.get(n, ".").upper() != ch.upper() and self._faces(n, t))):
                    self.errors.append(f"doorway at col {t[0]} row {t[1]} opens onto nothing")
                self._link(t, n)
                self._put("r_entry", (x, y, 0.0), w)
                ex, ey = self._edge(x, y, d)
                if self.ts["r_jamb"] and (ex, ey) not in jambs:  # once on an edge two doorways share
                    jambs.add((ex, ey))
                    self._put("r_jamb", (ex, ey, 0.0), d)
            elif not w:
                self._put("r_center", (x, y, 0.0), "")
            elif len(w) == 1:
                self._put("r_side", (x, y, 0.0), w)
            else:
                self._put("r_corner", (x, y, 0.0), w)
        if exits:
            self.errors.append(f"{len(exits)} [[exit]] entries more than '@' doors")

    # --- records -----------------------------------------------------------------------------------------
    def lights(self):
        s, lid, z = self.spec, self.spec["light"], 60.0
        for L, (c0, r0, c1, r1) in self.rooms.items():
            for c in range(c0 + 1, c1, 3) if c1 - c0 > 2 else [(c0 + c1) // 2]:
                for r in range(r0 + 1, r1, 3) if r1 - r0 > 2 else [(r0 + r1) // 2]:
                    self.ref(lid, (*self.xy(c, r), z))
        corr = [t for t, ch in sorted(self.grid.items()) if ch in "#@"]
        for t in corr[::s.get("light_every", 4)]:
            self.ref(lid, (*self.xy(*t), z))

    def pathgrid(self):
        pts = sorted({t for e in self.edges for t in e} | {t for t in self.grid}, key=lambda t: (t[1], t[0]))
        idx = {t: i for i, t in enumerate(pts)}
        nb = {t: [] for t in pts}
        for a, b in sorted(self.edges):
            nb[a].append(idx[b])
            nb[b].append(idx[a])
        conns = [i for t in pts for i in sorted(nb[t])]
        raw = struct.pack(f"<{len(conns) + 1}I", len(conns), *conns)
        return {"type": "PathGrid", "flags": "", "cell": self.name,
                "data": {"grid": [0, 0], "granularity": T, "point_count": len(pts)},
                "points": [{"location": [int(self.xy(*t)[0]), int(self.xy(*t)[1]), int(FLOOR)],
                            "auto_generated": 0, "connection_count": len(nb[t])} for t in pts],
                "connections": base64.b64encode(zstd.compress(raw)).decode()}

    def records(self):
        """[Light, Cell, PathGrid]. Add your own refs with .ref() before calling this."""
        s = self.spec
        if self.errors:
            raise SystemExit("tilecell: " + "\n  ".join(self.errors))
        light = {"type": "Light", "flags": "", "id": s["light"], "name": "", "script": "", "mesh": "", "icon": "",
                 "sound": "", "data": {"weight": 0.0, "value": 0, "time": -1, "radius": s.get("light_radius", 600),
                                       "color": [*s.get("light_color", [255, 190, 120]), 0], "flags": ""}}
        cell = {"type": "Cell", "flags": "", "name": self.name,
                "data": {"flags": "IS_INTERIOR" + ("" if s.get("resting") else " | RESTING_IS_ILLEGAL"),
                         "grid": [2434075, 1065353216]},
                "water_height": 0.0,
                "atmosphere_data": {"ambient_color": [*s.get("ambient", [70, 60, 55]), 0],
                                    "sunlight_color": [*s.get("sunlight", [80, 60, 40]), 0],
                                    "fog_color": [*s.get("fog", [40, 40, 40]), 0],
                                    "fog_density": s.get("fog_density", 0.75)},
                "references": self.refs}
        return [light, cell, self.pathgrid()]


def build(spec):
    """Lay the pieces and lights out. Then add your refs with .ref(), and call .records()."""
    lay = Layout(spec)
    lay.lights()
    return lay


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layout")
    ap.add_argument("-o", "--out", default="records.json")
    ap.add_argument("--kit", help="also write a console kit that puts the player in the start room")
    a = ap.parse_args()
    spec = tomllib.loads(Path(a.layout).read_text())
    lay = build(spec)
    recs = lay.records()
    Path(a.out).write_text(json.dumps(recs, indent=1))
    print(f"{a.out}: {len(lay.refs)} refs, {len(lay.rooms)} rooms, {recs[2]['data']['point_count']} pathgrid points")
    if a.kit:
        x, y, z = lay.room_center(spec.get("start", sorted(lay.rooms)[0]))
        Path(a.kit).write_text(f'coc "{lay.name}"\nplayer->positioncell {x:.0f} {y:.0f} {z + 8:.0f} 0 "{lay.name}"\n')


if __name__ == "__main__":
    main()
