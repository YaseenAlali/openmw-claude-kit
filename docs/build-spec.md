# Mod spec format (tools/build.py)

`build.py mod.toml` turns a short TOML spec into `<name>.json` + `<name>.omwaddon`. Steps:
1. Generate info ids and link `prev_id`/`next_id`.
2. Fill the Header: masters with their real file sizes, and `num_objects`.
3. Encode the conditions, with the correct variable-type codes.
4. Lint.
5. Convert with tes3conv.
6. Verify the round trip.

A working example is `docs/build-example.toml` (a small publican fetch quest).

Anything the spec doesn't cover (NPCs, items, cells, …) can be added as raw tes3conv records,
either through `[[record]]` or `include`. See `records.md` for their shapes.

```toml
[mod]
name = "mymod"                 # output file names
author = "you"
description = "What it does"
masters = ["Morrowind.esm", "Tribunal.esm", "Bloodmoon.esm"]   # default
                               # an add-on can list its base plugin (e.g. "mymod.omwaddon"):
                               # run build.py from that mod's folder so it's found;
                               # a master not in openmw.cfg (e.g. Cyr_Main.ESM): --data <its folder>
prefix = "mm_"                 # lint notes new script/global/quest ids without it
include = ["extra.json"]       # optional: JSON arrays of raw tes3conv records, appended

[[global]]
id = "mm_state"
type = "Short"                 # Short | Long | Float
value = 0

[[script]]
id = "mm_init"
start = true                   # also emit a StartScript (runs on new game AND every load)
text = '''
AddTopic "my topic"
StopScript mm_init
'''                            # "Begin mm_init ... End" is added if missing

[[quest]]                      # Journal dialogue
id = "mm_quest"
name = "Quest Title"           # the quest_state Name entry
  [[quest.stage]]
  index = 10
  text = "Journal text for stage 10."
  [[quest.stage]]
  index = 100
  text = "Done."
  finished = true              # or restart = true

[[dialogue]]
id = "my topic"                # new topic, or a vanilla one (then keep its type)
type = "Topic"                 # Topic (default) | Greeting | Voice | Persuasion
after = ""                     # "" or "top": insert at the top (highest priority)
                               # "end": after the masters' last info
                               # "<master info id>": right after that vanilla line (also works
                               #   with a mod master's info id: an add-on can put its line before
                               #   the base mod's catch-all with after = "<base fallback info id>")
  [[dialogue.info]]            # listed top-to-bottom = evaluation order
  text = "What the NPC says. %PCName works."
  if = ["Journal mm_quest < 10", "Choice == 1"]          # up to 6 conditions
  script = '''
Journal mm_quest 10
ModDisposition 10'''
  # speaker restrictions (all optional):
  actor = "npc id"   race = "Dark Elf"   class = "Priest"   faction = "Temple"
  cell = "Balmora"   pc_faction = "Fighters Guild"   rank = 2   pc_rank = 1
  sex = "Female"     disposition = 30    # min disposition (Topic) / index (Journal)
  id = "123..."      # pin an id (keep released ids stable)
  deleted = true     # with a vanilla id: delete that line
```
(TOML needs each `key = value` on its own line; they're grouped above only for brevity.)

## Price tiers (`tiers = "<global>"`)
For a price players can change from a settings page (25/50/75/100/125 %). On an info,
`tiers = "hm_tier"` emits it once per tier (`TIERS` in build.py), each with an added condition
`Global hm_tier == k` (k = 0..4; 3 = 100%). In `text`, `if` and `script`, `{25}` becomes the scaled
price (half up, at least 1), `{25:words}` / `{25:Words}` the price in words ("twenty-five",
"two hundred fifty"; no "and"). Several bases in one info scale together (`{75}` and `{60}` in one line).
Declare the global in the spec (`type = "Short"`, `value = 3`, so old saves get today's price) and
write it from Lua (an `I.Activation` handler that copies the setting into the global before the dialogue opens).
- **Ids:** a plain `id` pins the 100% copy (the released id); the other four are generated. After
  the first build, pin all five with `tier_ids = [25%, 50%, 75%, 100%, 125%]`, copied from the JSON.
  Lua that routes on an info id matches the set of five.
- Choice labels can't show a global (`%Global` works only in response text), which is why prices
  are tiers instead of a free number: every copy carries its own `Choice "Eat (19 gold)"`.
- A generator that rewrites its TOML (a mod's own `gen.py`) pins from the previous build's JSON itself
  (`released_ids`), since hand-pinned ids would be lost on the next run.

An info holds **one** `class` (and one faction, race, …). To offer a topic to several classes, repeat
each opener per class (5 classes × 3 states = 15 openers). In Lua, `info.filterActorClass`
returns the class id in lowercase.

## Condition syntax (`if = [...]`)
| Write | Meaning |
|---|---|
| `Choice == 1` | answer to a `Choice` menu |
| `PcLevel >= 5`, `SameFaction == 1`, `TalkedToPc == 0`, `PcSex == 1` … | any Function (see `FUNCTIONS` in tools/tes3lib.py) |
| `Journal quest_id >= 10` | quest stage |
| `Global name != 0` | global. The Short/Long/Float encoding is taken from the global's declared type |
| `Local var == 1` / `NotLocal var == 0` | speaker's script local (a decimal value means float) |
| `Item Gold_001 >= 100` | player has N of an item |
| `Dead npc_id > 0` | dead count |
| `NotId "caius cosades"` | speaker is not X (same for `NotFaction`, `NotClass`, `NotRace`, `NotCell`) |

Operators are `==`, `!=`, `>`, `>=`, `<` and `<=`. Quote ids that contain spaces.

## Ids
- A generated info id is a hash of the mod name, the dialogue, and the info's content. It stays
  the same across rebuilds, but **changes when you edit that info's text, conditions or script**.
  The player's journal and topic history reference info ids, so once a mod is released and in
  saves, pin ids with `id = "..."`: copy them from the built `<name>.json`.
- Find vanilla ids with `tools/ids.py find` and vanilla info ids with `tools/topic.py`.
