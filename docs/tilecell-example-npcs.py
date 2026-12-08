#!/usr/bin/env python3
"""Example for tools/tilecell.py: a layout plus random wandering NPCs (one to three per room, off the walls; they
wander into the corridors). Writes records.json and a kit into the current folder (a test mod whose TOML has
include = ["records.json"]). This made the "Mazecell Test" cell with 12 wandering NPCs.

  python3 <kit>/docs/tilecell-example-npcs.py [layout.toml] && python3 <kit>/tools/build.py <mod>.toml
"""
import json, math, random, subprocess, sys, tomllib
from pathlib import Path

HERE = Path.cwd()
LAYOUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().with_name("tilecell-example.toml")
TOOLS = Path.home() / "Source/openmw/mods/tools"
sys.path.insert(0, str(TOOLS))
import tilecell

rng = random.Random(7)
p = subprocess.run([sys.executable, str(TOOLS / "ids.py"), "path", "Morrowind.esm"], capture_output=True, text=True, check=True)
recs = json.load(open(p.stdout.strip()))

RACES = ["Dark Elf", "Imperial", "Nord", "Breton", "Redguard", "High Elf", "Wood Elf", "Orc", "Khajiit", "Argonian"]
CLASSES = ["Commoner", "Pilgrim", "Monk", "Merchant", "Scout", "Agent", "Healer"]
FIRST = ["Aren", "Brelyn", "Corvus", "Dalsa", "Erith", "Fjola", "Gavas", "Hlavora", "Ilmeni", "Jorvan", "Kiria",
         "Lleras", "Marcia", "Nalos", "Olvys", "Pelena", "Quintus", "Ralis", "Sevilo", "Tirvel"]
CLOTHES = [["common_shirt_01", "common_pants_01", "common_shoes_01"], ["common_shirt_02", "common_pants_02"],
           ["common_robe_01"], ["common_shirt_03", "common_skirt_01", "common_shoes_02"]]
faces = {}
for r in recs:
    if r["type"] == "Npc" and r.get("head") and r.get("hair") and r["race"] in RACES:
        faces.setdefault((r["race"], "FEMALE" in r["npc_flags"]), []).append((r["head"], r["hair"]))


def npc(i):
    race, female = rng.choice(RACES), rng.random() < 0.5
    head, hair = rng.choice(faces[(race, female)])
    return {"type": "Npc", "flags": "", "id": f"mzc_npc_{i:02d}", "name": f"{rng.choice(FIRST)}", "script": "",
            "mesh": "", "inventory": [[1, c] for c in rng.choice(CLOTHES)], "spells": [],
            "ai_data": {"hello": 30, "fight": 0, "flee": 0, "alarm": 0, "services": ""},
            "ai_packages": [{"type": "Wander", "distance": 768, "duration": 5, "game_hour": 0, "idle2": 40,
                             "idle3": 20, "idle4": 10, "idle5": 0, "idle6": 0, "idle7": 0, "idle8": 0, "idle9": 0,
                             "reset": 1}],
            "travel_destinations": [], "race": race, "class": rng.choice(CLASSES), "faction": "", "head": head,
            "hair": hair, "npc_flags": ("FEMALE | " if female else "") + "IS_BASE | AUTO_CALCULATE", "blood_type": 0,
            "data": {"level": rng.randint(1, 6), "disposition": 50, "reputation": 0, "rank": 0, "gold": rng.randint(0, 40)}}


lay = tilecell.build(tomllib.loads(LAYOUT.read_text()))
start = lay.room_center(lay.spec["start"])
spots = []
for L in sorted(lay.rooms):  # pathgrid points on room tiles off the walls (corridors fail placecheck's boxed-in test)
    inner = [t for t in lay.room_tiles(L) if not lay.walls(t)] or lay.room_tiles(L)
    spots += rng.sample(inner, min(len(inner), rng.randint(1, 3)))
spots = [t for t in spots if lay.floor(*t)[:2] != start[:2]]  # not on the player

npcs = []
for i, t in enumerate(spots, 1):
    n = npc(i)
    npcs.append(n)
    lay.ref(n["id"], lay.floor(*t), rng.uniform(-math.pi, math.pi))
(HERE / "records.json").write_text(json.dumps(npcs + lay.records(), indent=1))
x, y, z = start
(HERE / "kit").write_text(f'coc "{lay.name}"\nplayer->positioncell {x:.0f} {y:.0f} {z + 8:.0f} 0 "{lay.name}"\n')
print(f"{len(npcs)} NPCs, {len(lay.refs)} refs")
