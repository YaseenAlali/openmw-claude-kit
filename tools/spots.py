#!/usr/bin/env python3
"""Suggest safe spots to place an NPC in an interior cell: its pathgrid points.

Pathgrid points are where NPCs already walk, so they sit on open floor, not inside walls (a ref's
origin says nothing about where its mesh ends: NPCs placed next to other refs end up
inside walls). Pick one here, then confirm in the engine with tools/placecheck.py.

usage: spots.py "Cell Name" [--near X Y] [-n 15] [-p PLUGIN ...]
  --near X Y   sort by distance to this point (e.g. next to an existing NPC)
  -p           plugins to read (default: Morrowind/Tribunal/Bloodmoon; add TR masters for TR cells)
Output: x y z of each point, its pathgrid connections (more = more open), distance to --near,
and the nearest NPC/creature ref (stand-clear hint; actors block each other).
"""
import argparse, math
from tes3lib import DEFAULT_MASTERS, cached_json, die, find_plugin, load_json


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cell")
    ap.add_argument("--near", nargs=2, type=float, metavar=("X", "Y"))
    ap.add_argument("-n", type=int, default=15)
    ap.add_argument("-p", nargs="+", default=DEFAULT_MASTERS)
    a = ap.parse_args()

    points, refs, actors = None, [], set()
    for name in a.p:
        p = find_plugin(name) or die(f"plugin not found: {name}")
        for r in load_json(cached_json(p)):
            t = r.get("type")
            if t in ("Npc", "Creature"):
                actors.add(r["id"].lower())
            elif t == "PathGrid" and r.get("cell", "").lower() == a.cell.lower():
                points = r["points"]  # a later plugin's pathgrid replaces the earlier one
            elif t == "Cell" and r.get("name", "").lower() == a.cell.lower():
                refs += r.get("references", [])
    if points is None:
        die(f"no pathgrid for '{a.cell}' in {', '.join(a.p)} (a TR cell? add -p Morrowind.esm Tribunal.esm Bloodmoon.esm "
            "Tamriel_Data.esm TR_Mainland.esm; exterior cells and pathgrid-less interiors aren't supported)")
    actor_refs = [r for r in refs if r["id"].lower() in actors and not r.get("deleted")]

    rows = []
    for pt in points:
        x, y, z = pt["location"]
        near = math.dist((x, y), a.near) if a.near else 0
        closest = min(((math.dist((x, y), r["translation"][:2]), r["id"]) for r in actor_refs), default=(0, "-"))
        rows.append((near, x, y, z, pt["connection_count"], closest))
    rows.sort(key=lambda r: r[0] if a.near else -r[4])
    print(f"{len(points)} pathgrid points in {a.cell}" + (f", nearest to {a.near[0]:.0f} {a.near[1]:.0f}" if a.near else ", most connected first"))
    print(f"{'x':>7} {'y':>7} {'z':>6}  conn  {'dist':>6}  nearest actor")
    for near, x, y, z, conn, (d, rid) in rows[:a.n]:
        print(f"{x:7.0f} {y:7.0f} {z:6.0f}  {conn:4}  {near:6.0f}  {rid} ({d:.0f})")


if __name__ == "__main__":
    main()
