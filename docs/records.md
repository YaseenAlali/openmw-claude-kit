# World records: cells, references, NPCs, scripts, globals

## tes3conv: plugin <-> JSON

Plugins are built with `tools/build.py` (or by hand, or in OpenMW-CS) and converted with
**tes3conv** (https://github.com/Greatness7/tes3conv/releases). The tools find it via `$TES3CONV` or
PATH; shell aliases don't expand in Claude's tool shell, so call it by name or full path:

```
T=tes3conv
$T xx_mod.omwaddon xx_mod.json   # plugin -> JSON (extension decides direction)
$T xx_mod.json xx_mod.omwaddon   # JSON -> plugin; existing output is backed up as xx_mod.000.omwaddon
$T xx_mod.omwaddon               # omit OUTPUT -> JSON to stdout ("-" as OUTPUT is rejected)
# flags: -c compact JSON, -o overwrite without backup
```

Workflow: edit the `.json`, rebuild the `.omwaddon`, then check it round-trips:
`diff <($T x.omwaddon) x.json`. tes3conv writes records in its own order, with Script records
before Dialogue, so after an edit re-save the JSON from the addon (`$T x.omwaddon > x.json`) to
keep later diffs clean. Clean up the `*.000.omwaddon` backups once a build is verified.

## JSON record reference (tes3conv)

The file is a JSON array. The first element is always the `Header`.

```json
{"type":"Header","flags":"","version":1.3,"file_type":"Esp","author":"","description":"",
 "num_objects":10,                       // = number of records after the header
 "masters":[["Morrowind.esm",79837557],["Tribunal.esm",4565686],["Bloodmoon.esm",9631798]]}  // [name, file size]
```

**Dialogue** (the topic) is followed immediately by its **DialogueInfo** responses:
```json
{"type":"Dialogue","flags":"","id":"donations","dialogue_type":"Topic"}   // also Greeting, Journal, Voice, Persuasion
{"type":"DialogueInfo","flags":"","id":"<unique numeric string>",
 "prev_id":"<previous info id or ''>","next_id":"<next info id or ''>",   // OpenMW orders by prev_id only; keep next_id consistent anyway
 "data":{"dialogue_type":"Topic","disposition":0,"speaker_rank":-1,"speaker_sex":"Any","player_rank":-1},
 "speaker_id":"","speaker_race":"","speaker_class":"","speaker_faction":"Temple","speaker_cell":"",
 "player_faction":"","sound_path":"",
 "text":"What the NPC says",
 "filters":[ ... up to 6 ... ],
 "script_text":"result script, lines separated by \n"}
```
- Info IDs can be any unique numeric strings. The editor generates random ones.
- **Order matters.** The engine walks the list and shows the first info whose conditions all
  pass, so put specific responses before generic ones. An info with empty speaker fields and no
  filters matches every NPC.
- Placement rules for adding to *vanilla* topics and greetings are in `docs/dialogue.md`: empty
  `prev_id` puts an info at the top, and an unknown `prev_id` puts it at the end.

**Filters** (`index` is the slot, 0–5):
```json
{"index":0,"filter_type":"Function","function":"Choice","comparison":"Equal","id":"","value":{"type":"Integer","data":1}}
{"index":1,"filter_type":"Item","function":"ItemType","comparison":"GreaterEqual","id":"Gold_001","value":{"type":"Integer","data":10000}}
{"index":0,"filter_type":"Global","function":"VariableCompare","comparison":"Equal","id":"xx_result","value":{"type":"Integer","data":1}}
```
Comparisons are `Equal`, `NotEqual`, `Greater`, `GreaterEqual`, `Less` and `LessEqual`. Other
filter types are Local, Journal, Dead, NotId, NotFaction and so on; for the exact spelling, convert a
plugin that uses them.

**Choice pattern**: a response runs `Choice "Label A" 1 "Label B" 2` in its `script_text`. The
follow-up infos filter on `Function/Choice == n`. Choice filters *always fail* when no choice is
active (`filter.cpp:268`), so they never match on the initial topic click.

**GlobalVariable**:
`{"type":"GlobalVariable","flags":"","id":"xx_result","value":{"type":"Short","data":0}}`

**Script** and **StartScript**:
```json
{"type":"Script","flags":"","id":"xx_addtopic",
 "header":{"num_shorts":0,"num_longs":0,"num_floats":0,"bytecode_length":0,"variables_length":0},
 "variables":"KLUv/QBYIQAAAAAAAA==","bytecode":"KLUv/QBYIQAAAAAAAA==",
 "text":"Begin xx_addtopic\r\n\r\nAddTopic \"spare work\"\r\nStopScript xx_addtopic\r\n\r\nEnd"}
{"type":"StartScript","flags":"","id":"xx_addtopic","script":"xx_addtopic"}
```
- `variables` and `bytecode` are base64 of zstd(u32 length + bytes). `KLUv/QBYIQAAAAAAAA==` is the
  empty blob. An empty string `""` fails with "decompress error"; a zstd frame of zero bytes fails
  with "load error".
- OpenMW compiles scripts from `text` and ignores the compiled bytecode, so empty blobs work there.
  Vanilla Morrowind.exe would need real bytecode, so save the script once in OpenMW-CS if that
  ever matters.

Derived from converting released mods. The JSON shapes are exactly what tes3conv emits.

## Record flags
`"flags"` is `""` or a `|`-joined list. Values seen: `PERSISTENT` (a persistent reference, needed
for objects that scripts address by id, like `"npc_id"->Enable`), `DELETED` (removes the record
from masters) and `BLOCKED`.

## Cell + references
```json
{"type":"Cell","flags":"","name":"Balmora","data":{"flags":"HAS_WATER | RESTING_IS_ILLEGAL","grid":[-3,-2]},
 "region":"West Gash Region","references":[ ... ]}
```
- Exterior cells are identified by `grid`. Interiors are identified by `name` and use flags like
  `IS_INTERIOR`.
- **A mod only includes the references it adds or changes.** OpenMW merges them into the
  master's cell.
- A reference:
```json
{"mast_index":0,"refr_index":1,"id":"xx_house_door","temporary":false,
 "translation":[x,y,z],"rotation":[rx,ry,rz],            // radians
 "scale":1.18,
 "destination":{"translation":[...],"rotation":[...],"cell":"Balmora, Gentlespire Manor"},   // doors
 "lock_level":100,"key":"xx_key_house","trap":"...","owner":"npc_id",
 "health_left":..,"object_count":..,"moved_cell":[x,y],"deleted":true}
```
- `mast_index: 0` means a new object added by this plugin; `refr_index` counts up from 1 per plugin.
- **Ownership fields** (tes3conv names): `owner` (NPC id), `owner_faction` + `owner_faction_rank`
  (0-based; `4294967295` = none, i.e. -1), `owner_global` (the rent-style global that lifts ownership
  while non-zero). A ref without any of them is unowned.
- **A ref's base record often lives in another master.** TR_Mainland bed refs point at Activator
  records from Morrowind.esm and Tamriel_Data, so a scan of cached JSON must build the id → record map
  from **every** master first (scanning TR_Mainland alone found 14 `Bed_Standard` beds instead of 5666).
- **Placing an actor:** choose the position from the cell's pathgrid (`tools/spots.py "Cell" --near X Y`),
  not from other refs' origins, and run `tools/placecheck.py mod.json` afterwards (see pitfalls.md).
  Interior pathgrid points are in the same coordinates as `translation`; their `z` is the floor.
  **Exterior** pathgrid points are cell-local: world = grid × 8192 + point.
  **Edges:** a `PathGrid`'s `connections` is base64 of zstd data: a u32 count, then that many u32 target
  indices, grouped per point in order by its `connection_count` (decode with Python 3.14+ `compression.zstd`, or
  the `zstandard` package). Points along an edge are walkable floor: to place a group, spread it along the
  corridors leaving a point, then let placecheck confirm each spot.
- `mast_index: N` (N ≥ 1) edits reference `refr_index` from master N in the Header's `masters`
  list. With `"deleted": true` it removes a vanilla object.
- **Editing a vanilla ref** (e.g. setting a `key` on a vanilla chest): copy every field of the master's ref, change only
  what you mean to, and leave out `object_count` when it's 1. The Cell record needs the master's header fields.
  The ref's master is the file it was added in: Tribunal/Bloodmoon refs all show `mast_index 0` in their own JSON,
  so key them by (file, refr_index) and map to the index in *your* `masters` list.
- **Positions must be floats.** A `translation` of ints (`[0, 4096, 20]`, e.g. copied from pathgrid points) makes
  build.py's round trip fail: tes3conv writes `0.0`.
- Placing objects by hand needs coordinates. Get them in game with the console (`GetPos X`,
  `GetAngle Z` on a clicked object) or place them in OpenMW-CS and re-convert.

## NPC
```json
{"type":"Npc","flags":"","id":"xx_borga","name":"Borga gra-Shul","script":"xx_borga_script",
 "mesh":"base_anim_female.nif","race":"Orc","class":"Barbarian","faction":"xx_gang",
 "head":"b_n_orc_f_head_03","hair":"b_n_orc_f_hair05","npc_flags":"FEMALE | IS_BASE",
 "inventory":[[1,"iron war axe"],[1,"common_shoes_03"]], "spells":[],
 "ai_data":{"hello":30,"fight":30,"flee":30,"alarm":0,"services":""},
 "ai_packages":[{"type":"Wander","distance":0,"duration":5,"game_hour":0,"idle2":60, ... ,"reset":1}],
 "travel_destinations":[], "blood_type":0,
 "data":{"level":1,"stats":{"attributes":[8 values],"skills":[27 values],"health":50,"magicka":20,"fatigue":172},
         "disposition":50,"reputation":0,"rank":4,"gold":0}}
```
`npc_flags: AUTOCALCULATE` lets the engine derive stats; autocalculated NPCs use a shorter `data` block.
Convert an existing NPC to see that shape before writing one.

Spells: mwscript `AddSpell`/`RemoveSpell` and character creation change the actor's **base record**
(`Spells::add(..., modifyBase = true)`); Lua `types.Actor.spells(a):add` changes only the instance
(`magicbindings.cpp:644`). So `types.NPC.record(player).spells` holds every mwscript-given spell (pitfall:
never template drafts on it). A clean never-placed NPC written inline in a build.py `[[record]]` makes a
safe `createRecordDraft` template (`inventory = []`, `spells = []`, `npc_flags = "IS_BASE"`,
full `data.stats`); lint and the round trip pass.

Services: the engine uses `ai_data.services`, except for `AUTOCALCULATE` NPCs, which take the
class record's `services` (`mwclass/npc.cpp` `getServices`; Lua `servicesOffered` does the same). Useful vanilla NPCs for tests: Mages Guild
spellmakers `estirdalin` (Balmora Guild of Mages), `heem_la`, `malven romori`, `uleni heleran`; a
guild NPC without Spellmaking: `ajira` (same cell); a spellmaker outside the guild: `llarara omayn`
(Balmora Temple).

## Script (mwscript)
```json
{"type":"Script","flags":"","id":"xx_script_firedead",
 "header":{"num_shorts":1,"num_longs":0,"num_floats":0,"bytecode_length":135,"variables_length":7},
 "variables":"<b64 zstd>","bytecode":"<b64 zstd>",
 "text":"Begin xx_script_firedead\r\n\r\nShort DoOnce\r\n\r\nif ( DoOnce == 0 )\r\n\tDisable ..."}
```
- OpenMW compiles `text` itself and gets local variables from the compiled text
  (`mwscript/scriptmanagerimp.cpp`). The header counts and blobs are only needed by vanilla
  Morrowind.exe.
- For a hand-written script, use `KLUv/QBYIQAAAAAAAA==` (the empty blob) for both `variables`
  and `bytecode`, and zeros in the header.
- Script kinds:
  - **Object/local scripts** are attached through `"script"` on an NPC, activator or item. They
    run every frame while the object's cell is active. Gate them with a `DoOnce` short, as above.
  - **Global scripts** run via `StartScript` (result script or console) until `StopScript`.
  - **Start scripts** are StartScript records. They run on new game and on every load.
- Common start-script uses in released mods:
  - `AddTopic` all new topics
  - set a "mod installed" global that other mods and patches can check (e.g. `xx_ModPresent = 1`;
    Project Tamriel's Skyrim sets `T_Glob_Installed_SHotN`)

## GlobalVariable
`{"type":"GlobalVariable","flags":"","id":"xx_result","value":{"type":"Short","data":0}}`.
The type is one of `Short`, `Long` or `Float`. Globals are the shared state between dialogue
(filters and result scripts), mwscript and Lua (`world.mwscript.getGlobalVariables`, see `lua.md`).

## Other record types seen
Items: `Weapon`, `Armor`, `Clothing`, `Book`, `MiscItem`, `Alchemy`, `Ingredient`,
`Enchanting` (enchantments), `Light`, `Apparatus`.
World: `Activator`, `Container`, `Door`, `Static`, `Landscape`, `LandscapeTexture`, `PathGrid`,
`Region`.
Actors: `Creature`, `LeveledCreature`, `LeveledItem`, `Bodypart`, `Race`, `Class`, `Faction`,
`Spell`, `Sound`, `SoundGen`.
Detect Animal/Creature/Key magnitude is in feet: vanilla Beggar's Nose is 200 ft, and 60 ft barely
reaches past the room you're in (100 covers a building).
Shrines and altars (Temple, Imperial Cult, Nine Divines) are Activators recognised by their mwscript:
vanilla `shrine*` (`shrineTribunal`, `shrineImperial`, …), Tamriel_Data `T_ScObj_Shrine*`; TR's wayside
rock shrines reuse `shrineNerevar`. Many temples hold two copies of a
shrine, so dedupe by name + cell before listing them.
Room rental: every vanilla, Tribunal and Bloodmoon Publican rents rooms; the `Rent_*` globals are set
by the publican's own NPC script (`Pub_Balmora_Eight`…), not in dialogue. TR_Mainland: 57 of 97
publicans have a rent script (plus a few room Doors), so "publican" ≠ "inn" there.
To learn a record's shape, convert a master and pull one example:
`python3 -c 'import json;d=json.load(open("base.json"));print([r for r in d if r["type"]=="Faction"][0])'`.

## Patches and dependencies
- Masters are listed in the Header as `[name, file size]`. Compatibility patches list the base mod
  **and** the other mod as masters, and contain only the few conflicting records (typically
  Cell/Door/Book).
  Worked example (moving another mod's NPC): a patch that is one Cell record (the vanilla cell's header
  fields) with one ref `{mast_index: 2, refr_index: 2, id, translation, rotation}`; that's enough,
  build.py and tes3conv round-trip it. Keep such a patch out of the mod's root folder: `play.py` loads
  every plugin in it (put it in `patches/`).
- Tamriel_Data.esm is a pure asset/record library that other mods build on. OAAB_Data.esm is similar.
- **Class filters and Tamriel_Data.** TR_Mainland's service NPCs use the *vanilla* classes (Healer,
  Publican, Smith, Trader Service…), so vanilla class filters already cover TR. Project Tamriel's
  landmasses (Skyrim: Home of the Nords, Province: Cyrodiil) use TD's own `T_Glb_*` classes heavily
  (NPC counts, late-2026 releases): `T_Glb_Healer` 18,
  `T_Glb_Publican` 26, `T_Glb_Scout` 46 (+5 in TR), `T_Glb_Trader`/`T_Glb_TraderService` 68 (+1 in TR),
  `T_Glb_ApothecaryService` 6. TD has no smith, clothier, wise-woman or healer-service class. All 36 TD
  classes: `ids.py find '^t_' -t Class`.
- A filter on a TD class is only a string compare at runtime (`filter.cpp:118`), but lint rejects a
  class that isn't in the masters. So it goes in an add-on with `Tamriel_Data.esm` + the base plugin as
  masters, `after = "end"`, copying only the opener infos (the base's Choice follow-ups have no class
  filter). Release it as its own optional file (CLAUDE.md "Releasing").
- To count record use in a plugin that isn't cached, convert it to stdout (nothing written):
  `tes3conv -c X.ESM | python3 -I -c 'import json,sys,collections; d=json.load(sys.stdin); print(collections.Counter(r.get("class") for r in d if r["type"]=="Npc"))'`.
