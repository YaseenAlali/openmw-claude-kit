#!/usr/bin/env python3
"""Print the info chain of a dialogue from a tes3conv JSON dump.

usage: topic.py <plugin or .json> <dialogue id or type> [max infos] [text filter]
  topic.py Morrowind.esm "Greeting 5" 50 larrius   # find vanilla info ids to use as `after`
  topic.py ../mods/xx_mod/xx_mod.json Topic               # every Topic dialogue in a plugin
Plugins are resolved through openmw.cfg data dirs and read from the tes3lib cache.
"""
import json, sys
from pathlib import Path
from tes3lib import cached_json, die, find_plugin

if len(sys.argv) < 3:
    die(__doc__)
path, want = sys.argv[1], sys.argv[2].lower()
if not path.lower().endswith(".json"):
    path = cached_json(find_plugin(path) or die(f"plugin not found: {path}"))
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 20
needle = sys.argv[4].lower() if len(sys.argv) > 4 else ""

cur, shown = None, 0
for r in json.load(open(path)):
    if r["type"] == "Dialogue":
        cur = r if want in (r["id"].lower(), r["dialogue_type"].lower()) else None
        if cur:
            print(f"== {r['id']} ({r['dialogue_type']})")
            shown = 0
    elif r["type"] == "DialogueInfo" and cur and shown < limit:
        blob = json.dumps(r).lower()
        if needle and needle not in blob:
            continue
        shown += 1
        who = {k: r[k] for k in ("speaker_id", "speaker_race", "speaker_class",
                                 "speaker_faction", "speaker_cell", "player_faction") if r[k]}
        flt = [f'{f["filter_type"]}/{f["function"]}:{f["id"]} {f["comparison"]} {f["value"]["data"]}'
               for f in r["filters"]]
        print(f'  id={r["id"]} prev={r["prev_id"] or "-"} {r["flags"]} disp={r["data"]["disposition"]}'
              f'{" " + r.get("quest_state", "") if "quest_state" in r else ""}')
        if who: print(f"    who: {who}")
        if flt: print(f"    if:  {flt}")
        print(f"    say: {r['text'][:140]!r}")
        if r["script_text"]: print(f"    run: {r['script_text'][:140]!r}")
