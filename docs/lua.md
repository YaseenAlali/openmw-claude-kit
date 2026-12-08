# OpenMW Lua: API overview + patterns from real mods

Sources (`<openmw source>` = a checkout of https://gitlab.com/OpenMW/openmw at the tag matching your
installed engine; optional but the best reference there is):
- the official docs: `<openmw source>/docs/source/reference/lua-scripting/*.rst`, the same content as
  openmw.readthedocs.io
- the API definitions: `<openmw source>/files/lua_api/openmw/*.lua` (grep here for exact signatures)
- the built-in Lua scripts, which are good examples: `<openmw source>/files/data/scripts/omw/`
- `docs/lua-patterns.md`: worked techniques from real mods

Type stubs for editor autocomplete: the community LuaLS stub packages for OpenMW (they lag the
engine; trust the source when they disagree).

## Versions (check before using an API)

These docs were written against **0.51.0 (Lua API revision 129)**. Run `python3 tools/doctor.py` (or
`openmw --version`) for the installed engine. On a newer engine everything here should still hold, but
re-check source line references and any "can't do X" claim marked (0.51): newer releases add API.

| Engine | Lua API revision | Notes |
|---|---|---|
| 0.50.0 | 97 | |
| 0.51.0 | 129 | adds the features below |
| 0.52+ | check `core.API_REVISION` | add a row and its features here when you move to it |

**0.51+** (not in 0.50): the `LOAD` context and `openmw.content`, `onContentFilesLoaded`,
the `DialogueResponse` event, `DialogueRecordInfo.conditions` + `core.dialogue.CONDITION_TYPE`,
`createRecordDraft` for Creature/Container/Door/Static/Probe, `Actor.get/setBarterGold`,
`NPC.setWerewolf`, `camera.setProjectionOffset`.

**Already in 0.50**: `types.Player.addTopic`, `types.Player.quests`, `types.Player.journal`,
`onQuestUpdate`, `world.mwscript.*`, `obj:addScript/hasScript/removeScript`,
`world.createRecord`, `core.dialogue.*` records (read-only), `I.Settings`, `I.ItemUsage`, `I.AI`.

To check a feature yourself, compare tags:
`cd <openmw source> && git grep -l <name> openmw-0.50.0 -- files/lua_api`.
To guard at runtime: `if core.API_REVISION < 129 then return end`.

## Language and sandbox
- **Lua 5.1 (LuaJIT)** plus `goto`, `utf8.*`, `table.unpack` and a few 5.2 bits.
- Only these libraries are available: `coroutine`, `math` (no `randomseed`), `string`, `table`,
  and `os.date/time/difftime`. There is no `io`, no file access and no DLLs.
- `require('x.y')`: first the standard libraries, then `openmw.*` packages, then `x/y.lua` or
  `x/y/init.lua` from any data folder. So `require('scripts.MyMod.util')` works for shared modules.
- `print` goes to `openmw.log` and to the F10 Lua console.

## Script kinds and the .omwscripts manifest
```
# comment
GLOBAL: scripts/MyMod/global.lua            # one instance, always active, can't be stopped
PLAYER: scripts/MyMod/player.lua            # local script auto-attached to the player (UI, input, camera)
NPC, CREATURE: scripts/MyMod/actor.lua      # auto-attached to every object of those types
CUSTOM: scripts/MyMod/probe.lua             # attached at runtime by a global script: obj:addScript(path, initData)
CONTAINER, CUSTOM: scripts/MyMod/cont.lua   # auto + attachable elsewhere
MENU: scripts/MyMod/menu.lua                # runs even in the main menu; settings pages
LOAD: scripts/MyMod/load.lua                # 0.51+: runs while content files load; edits records via openmw.content
```
- The auto-attach types are ACTIVATOR, ARMOR, BOOK, CLOTHING, CONTAINER, CREATURE, DOOR,
  INGREDIENT, LIGHT, MISC_ITEM, NPC, POTION, WEAPON, APPARATUS, LOCKPICK, PROBE and REPAIR.
- **Line order is the script load order.** Across mods, the order of `content=*.omwscripts`
  lines in openmw.cfg decides it.
- Naming: `scripts/<ModName>/<script>.lua`. `scripts/omw/` is reserved.
- **Local scripts only run while their object is in an active cell.** Scripts on items inside
  inventories or containers are inactive.

### Multiplayer-shaped rules (these explain most "why can't I" errors)
1. A **local** script can modify **only its own object** (`openmw.self`). Every other object is
   read-only to it (`openmw.nearby` = what's around it).
2. A **global** script can modify anything (`openmw.world`), including unloaded cells, but has
   no `self`, `nearby`, `ui` or `camera`.
3. UI, camera and input exist only in **player** (and menu) scripts.

So the usual flow is: a local or player script detects something, sends an event to global,
global changes the world, and global sends an event to the player to show UI.

## Script shape
```lua
local core = require('openmw.core')
return {
    interfaceName = 'MyMod', interface = { version = 1, doThing = doThing },  -- optional → I.MyMod
    eventHandlers  = { MyMod_Something = function(data) ... end },
    engineHandlers = { onInit = ..., onUpdate = ..., onSave = ..., onLoad = ... },
}
```

## Engine handlers (engine → script)
| Context | Handlers |
|---|---|
| any | `onInterfaceOverride(base)` |
| global + local | `onInit(initData)`: created, not loaded · `onUpdate(dt)`: every frame, **even when paused** · `onSave() → data` · `onLoad(data, initData)` |
| global only | `onNewGame` · `onPlayerAdded(player)`: new game **and** load · `onObjectActive(obj)` · `onActorActive(actor)` · `onItemActive(item)` · `onActivate(obj, actor)` · `onNewExterior(cell)` |
| local only | `onActive` · `onInactive` · `onTeleported` · `onActivated(actor)` · `onConsume(item)` |
| player + menu | `onFrame(dt)`: latency-critical and UI only · `onKeyPress/Release(key)` · `onMouseButtonPress/Release` · `onMouseWheel` · `onControllerButtonPress/Release` · `onConsoleCommand(mode, cmd, selected)` · touch handlers |
| player only | `onQuestUpdate(questId, stage)` |
| menu only | `onStateChanged` |
| load only (0.51) | `onContentFilesLoaded` |

If several scripts define the same engine handler, all of them run in load order.

**Cell changes without polling:** the player's `onTeleported` runs at once (synchronously) on every
interior move: load doors, travel, Mark/Recall, `coc`/`PositionCell` and Lua `teleport`
(`luamanagerimp.cpp`). Walking between exteriors doesn't fire it, and neither does a load, so
also send from `onInit`/`onLoad`. Send a global event from the handler: it arrives a frame later,
once `player.cell` is the new cell (tested).

## Saving state
- `onSave` returns serializable data: nil, numbers, strings, game objects, `openmw.util` types,
  and plain tables. Functions, metatables, shared references and cycles are not allowed.
- Include a `version` field and migrate old data in `onLoad`, following the docs' example.
- `onLoad` isn't called if the script didn't exist when the game was saved; `onInit` runs
  instead. That's how a mod gets added to an existing save.
- `openmw.storage` is for data outside the save: `globalSection`/`playerSection` for settings and
  cross-save data.

## Events (script ↔ script, across contexts)
- `core.sendGlobalEvent(name, data)` goes to global scripts. `obj:sendEvent(name, data)` goes to
  the local scripts on that object. `types.Player.sendMenuEvent(player, name, data)` goes to menu
  scripts.
- Events are delivered **one frame later**, carry one serializable argument, and **can't return
  values**. To get an answer, send an event back (request/reply with ids).
- Multiple handlers run in **reverse** load order. Returning `false` stops the rest, which is how
  mods intercept each other's events.
- Add-on pattern: when a base mod's Lua routes on a pinned info id, an add-on's new opener isn't
  recognized. Instead of changing the base, the add-on ships its own global script that handles the
  same forwarded event for its own info id only and returns nothing, so the base handler still runs
  (ship it as `scripts/<mod>_td/` in the add-on's own `.omwscripts`).
- Prefix event names with the mod name.
- Built-in events you can send: `StartAIPackage`, `RemoveAIPackages`, `UseItem` (global),
  `ModifyStat`, `Unequip`, `Hit`, `AddVfx`, `PlaySound3d`, `ShowMessage` (to player),
  `AddUiMode`/`SetUiMode` (to player), `Pause`/`Unpause`/`SetGameTimeScale` (global),
  `SpawnVfx`, `ConsumeItem`, `ModifyItemCondition`.
- Built-in events you can listen for: `Died` (actor), `UiModeChanged` (player), and
  `DialogueResponse` (player, 0.51+) with `{actor, type, recordId, infoId}`.

## Interfaces (script → script, same context)
Only global↔global, or local↔local scripts on the same object. Everything else uses events.
Define one with `interfaceName`/`interface`. Override another mod's interface with
`onInterfaceOverride(base)` and call `base.fn`, not `I.X.fn`, which would recurse. Built-in
interfaces:

| Interface | Context | Use |
|---|---|---|
| `I.Activation` | global | add or override activation handlers |
| `I.ItemUsage` | global | `addHandlerForType(types.Armor, fn(item, actor))` on equip or use |
| `I.Crimes` | global | commit crimes |
| `I.AI` | local | `startPackage`, `removePackages`, `getActivePackage`, `forEachPackage` |
| `I.Combat` | local | hits and combat |
| `I.AnimationController` | local | animations |
| `I.UI` | player | `getMode/setMode/addMode`, override windows |
| `I.Camera`, `I.Controls`, `I.GamepadControls` | player | adjust the built-in camera and controls |
| `I.SkillProgression` | player | skill-up hooks |
| `I.MWUI` | player/menu | Morrowind-style UI templates |
| `I.Settings` | global/menu/player | settings pages: `registerPage`, `registerGroup` (MENU script) |

## API packages (`require('openmw.X')`)
| Package | Context | What for |
|---|---|---|
| `core` | all | `sendGlobalEvent`, `API_REVISION`, `getGameTime`, `getGMST`, `l10n`, `sound`, `magic`, **`dialogue`** (read-only topic/journal/greeting records and their infos) |
| `world` | global | `players`, `activeActors`, `cells`, `getCellByName`, `createObject(recordId, count)` → `obj:teleport(cell, pos)` / `moveInto(inv)`, `createRecord`, `mwscript.getGlobalVariables(player)`, `mwscript.getLocalScript(obj)`, `pause`, time scale, `vfx` |
| `types` | non-load | per-type helpers and records: `types.NPC.record(obj)`, `types.Actor.inventory(obj)`, stats, equipment; **Player**: `addTopic(player, id)`, `quests(player)[id].stage`, `journal(player)` |
| `self` | local | the attached object with write access |
| `nearby` | local | read-only nearby actors, items, doors; raycasts |
| `async` | all | timers (below) and callbacks |
| `storage` | all | persistent sections, settings |
| `ui`, `input`, `camera`, `ambient`, `debug`, `postprocessing` | player (some also menu) | UI, input, camera, sound, debug |
| `animation` | local | animations and VFX on self |
| `util` | all | `vector3`, `transform`, `color`, math helpers |
| `vfs` | all | read-only access to data files |
| `markup` | all | YAML parsing |
| `menu` | menu | saves and game state |
| `content` | load (0.51) | edit records before the game starts: books, spells, potions, statics, globals, GMSTs, lights and so on. **No dialogue** |
| `openmw_aux.time/util/ui/calendar` | helpers | `time.runRepeatedly(fn, interval, {type=time.GameTime})` |

## Timers (openmw.async)
- **Reliable**, which survives save/load: register the callback at script init with
  `local cb = async:registerTimerCallback('name', fn)`, then call
  `async:newSimulationTimer(delay, cb, data)` or `newGameTimer`.
- **Unsavable**: `async:newUnsavableSimulationTimer(delay, fn)`. It's lost on reload, so never
  use it for anything that must happen, like restoring state or giving items back.
- Timers pause with the game. On inactive objects they fire once the object is active again.

## Dialogue ↔ Lua: what's possible
- **Reveal a topic**: `types.Player.addTopic(player, "spare work")` (0.50+). It's an alternative to
  a mwscript start script, e.g. called in a global `onPlayerAdded`. The topic itself (Dialogue +
  infos) must still come from a plugin, because Lua cannot create dialogue records.
- **Quests**: read with `types.Player.quests(player)[id].stage`, or set `.stage` (no journal
  text added). React in a player script with `onQuestUpdate(questId, stage)`.
- **Globals shared with dialogue filters and result scripts**:
  `world.mwscript.getGlobalVariables(player)[name]`, readable and writable from global scripts.
  The GlobalVariable record must exist in a plugin. This is how most Lua+dialogue mods (and Tamriel
  Data's `T_Glob_OpenMwLuaUsed`) bridge the two (`docs/lua-patterns.md`, "Dialogue driven by Lua").
- **NPC local mwscript variables**: `world.mwscript.getLocalScript(npc).variables.x`.
- **React to what an NPC said** (0.51+): the `DialogueResponse` event in a player script, then
  look the text up via `core.dialogue[e.type].records[e.recordId].infos`.
- **Light pattern: Lua gate + dialogue Cast**: `docs/lua-patterns.md`.
- Read-only dialogue data: `core.dialogue.topic.records['background'].infos`, and the same for
  `.journal`, `.greeting`, `.voice`, `.persuasion`. In 0.51+, `info.conditions` exposes the
  filters.

### Actor API notes
- A CUSTOM actor script can still change its own stats in `onInactive` (e.g. restore Fight and
  health when the player leaves the cell; tested). `types.Actor.stats.ai.fight(self).base` is the
  Fight value; `NPC.getFactionRank` is 1-based (an ESM rank 1 NPC reads 2).
- `activeSpells:remove(id)` takes the **activeSpellId**, not the record id, and works only on temporary
  spells: `for _, s in pairs(spells) do if s.id == X then spells:remove(s.activeSpellId) end end`.
- `types.Actor.getEncumbrance(a)` / `getCapacity(a)` exist in 0.51. Feather lowers `getEncumbrance`
  (100 → 75 with Feather 25). A fresh skip-menu character has 150 capacity and carries 10.
- The editor warning "Cannot assign `table` to `number`" on `activeSpells:add{ effects = { 0 } }` is the
  LuaLS stub's mistake; `effects` is a list.
- **Teleport switch**: `types.Player.setTeleportingEnabled(player, bool)` (player or global
  script) is the same switch as mwscript `DisableTeleporting`. Only Mark, Recall and the two
  interventions check it (`spelleffects.cpp`), plus Tamriel_Data's Kyne's Intervention; doors, travel and
  Lua `teleport` ignore it. It's **saved in the save file**, so a mod that turns it off must remember that
  in `onSave` and never turn it back on when something else turned it off.
- `types.Actor.setStance(self, STANCE.Spell)` does nothing for the player unless the selected spell is
  **known** (`spells:add` it first), and `clearSelectedCastable` while magic is readied drops the stance
  to Nothing a moment later, after any `setStance` you send in between.
- **A scroll leaves the inventory before its effect lands** (`spellcasting.cpp`: remove, then
  `inflict`; the effect applies next frame). Lua that gates on "a scroll is selected" sees nothing
  selected in between when the last one is read, so the gate drops just as the last scroll fires.
  Keep such a gate up a moment (~1 s) past the condition.
  The `spellcast` "release" text key also comes **after** the removal, so a release-key handler never
  sees the scroll it was for. To react to a cast that went off, watch for its active spell landing
  (`activeSpells`, keyed by `activeSpellId`; failed casts never land). Release-key handlers that check
  `getSelectedSpell` are fine for spells: a spell stays selected.
- **A real cast from a test**: in Spell stance, `I.Controls.overrideCombatControls(true)`, set
  `self.controls.use = self.ATTACK_TYPE.Any` for exactly one frame, then `NoAttack` and give the
  controls back. Faking the cast with `item:remove()` +
  `activeSpells:add` from global missed the scroll bug above.

## Optional add-ons extending a Lua mod without scripts
An add-on folder can ship a plain data module next to the base's scripts (e.g.
`scripts/xx_mod/catalog_tr.lua`; the VFS merges data folders). The base loads it with
`local ok, rows = pcall(require, 'scripts.xx_mod.catalog_tr')` and drops rows whose record isn't
loaded (`types[t].records[id]`), so a folder left installed with its plugin off is harmless. Saved
state should then key items by **id**, not by catalog index (indices shift when the add-on comes
and goes); on load, reset anything that names an id that no longer exists.

## Localization (l10n)
Put strings in `l10n/<Context>/en.yaml` (+ de, fr…) as `Key: "Text {var}"`. In Lua:
`local l10n = core.l10n('MyMod'); l10n('Key', {var = 1})`. Settings pages take the same context
through their `l10n` field.
- Messages are **ICU MessageFormat** (`components/lua/l10n.cpp`). Pass numbers as numbers: a plain
  `{price}` gets the locale's grouping (1,500 / 1.500), so no hand-made `commas()`. Fixed decimals:
  `{speed, number, 0.00}`. Plurals: `{d, plural, one {# sec} other {# secs}}`.
- Keep text out of GLOBAL state: store keys + args (e.g. log entries as `{ 'log_bid', who =, price = }`)
  and word them in the PLAYER script, so saves stay language-neutral and translators edit one file.
  Avoid lowercasing names to fit mid-sentence (English-only): phrase lines so the name starts them.
- Weekday/month names: `calendar.weekdayName(d)` / `monthName(m)` (openmw_aux) are already translated.
- Item/NPC names: read them from the record at runtime, not from a Lua copy, so a translated plugin shows.
- **Cell names are translated too, and they are the cell ids**: a Spanish Morrowind.esm has no
  `"Ald-ruhn, Ald Skar Inn"`, so `world.getCellByName` with an English name finds nothing. Never store cell names in Lua data: keep
  record ids + world coordinates and resolve at runtime (e.g. exterior grid of the door ->
  teleport doors -> the interior holding the NPC's record id, cached as `cell.id` for
  `world.getCellById`). Show `cell.name` from the running game. To group by town, match the name only
  as a first try and fall back to position.
- `core.l10n` also works in GLOBAL scripts: use it there only for text that must be fixed at creation
  (a generated Book's `text`) or one-off messages; keep both behind one shared `text.lua`.

## Debugging and dev loop
- **`reloadlua`** in the console hot-reloads `.omwscripts` and loose `.lua` files. It runs
  onSave→onLoad, so no restart is needed. `.omwaddon` changes still need a restart, and LOAD
  scripts don't re-run.
- Lua console: `luap` (player), `luag` (global), `luas` (selected object), `luam` (menu). You
  can run Lua expressions live there, which is great for probing the API.
- `luas` binds `self` to the object selected when you typed it; to switch, `exit()`, click another,
  `luas` again (with the player selected it acts as `luap`). The console env preloads `types`, `core`,
  `util`, `nearby`, `I`, `view` as globals and its `print` goes to the console (a mod script's `print`
  only reaches the log). Actor one-liners: `for _, s in pairs(types.Actor.spells(self)) do print(s.id, s.name) end`
  (same for `activeSpells`), `for _, e in pairs(types.Actor.activeEffects(self)) do print(e.id, e.magnitude) end`,
  `types.NPC.isWerewolf(self)`. mwscript equivalents on a selected ref: `GetSpell "id"`, `GetEffect sEffectVampirism`, `IsWerewolf`.
- Errors show in `openmw.log` (next to `openmw.cfg`, or the throwaway profile's own) and in the F10 window.

## Patterns from released mods
- **Check `API_REVISION`** at the top of a script that needs newer features and `return` early
  (Tamriel Data does this).
- **mwscript bridge**: in `onPlayerAdded`, write a global that tells plugins "the Lua part is
  active". If the global is missing, error with a clear message (Tamriel Data
  `global_mwscript_variable.lua`).
- **"Is plugin X loaded?" for dialogue**: filters can't check plugins, and a `Global` filter on a
  global that doesn't exist is skipped (passes, `filter.cpp:306`), so another mod's global is no use as a
  flag. Ship your own global and set it in `onPlayerAdded` from `core.contentFiles.has('x.omwaddon')`
  (e.g. to pick a line that mentions a TR place only when TR is loaded).
- **Settings**: see "Settings pages" below.
- **Optional integration** with another mod: `local x = I.OtherMod; if x and x.fn then pcall(x.fn, ...) end`.
- **Reuse game strings**: `core.getGMST('sNotifyMessage14')` gets text that's already localized.
- **Refresh the UI after changing equipment**: `I.UI.setMode(); I.UI.setMode(current)`.

## Performance
- `onUpdate` runs **every frame, even when paused**, on every instance. Avoid it on scripts that
  auto-attach to NPC/CREATURE or items.
- Throttle with a dt accumulator, starting from a random offset so instances don't all fire on
  the same frame: `timer = timer + dt; if timer < 1 then return end; timer = timer - 1`
- Prefer event-driven code: `onActorActive`, `onActivate`, events, and `time.runRepeatedly`.
- Prefer **CUSTOM scripts attached on demand** (`obj:addScript`) over blanket auto-attach. A probe
  script that only answers events needs no `onUpdate` at all.
- Check objects from events and older frames with `obj:isValid()`. They may have been removed.

## Worked patterns
`docs/lua-patterns.md` collects techniques from shipped mods by topic: dialogue driven by Lua,
spawning and AI, combat, reading the world (ownership, theft, kill credit), items and records, UI
windows (window over dialogue, list + card), settings, cross-save data, other mods, testing.

## Settings pages (Options > Scripts)

The common pattern in released mods (tested: global group, page from the player script).

```lua
-- PLAYER script (a MENU script also works, and shows the page from the main menu)
local I = require('openmw.interfaces')
local storage = require('openmw.storage')
local async = require('openmw.async')

I.Settings.registerPage({ key = 'XxMod', l10n = 'XxMod', name = 'name', description = 'description' })
I.Settings.registerGroup({
    key = 'Settings_XxMod', page = 'XxMod', l10n = 'XxMod', name = 'group_name',
    permanentStorage = true,          -- kept in player_storage.bin, across saves
    settings = {
        { key = 'price', renderer = 'number', name = 'price_name', description = 'price_desc',
          default = 100, argument = { integer = true, min = 0, max = 100000 } },
        { key = 'enabled', renderer = 'checkbox', name = 'enabled_name', default = true },
    },
})
local section = storage.playerSection('Settings_XxMod')
local price = section:get('price')
section:subscribe(async:callback(function() price = section:get('price') end))
```
- **Several groups on one page:** register each with the same `page` and an `order` (0, 1, 2…) to fix
  their order (e.g. Prices / Items / Timing). A `select` stores the chosen **item key** (`'pace_fast'`),
  and the item keys double as l10n keys for the labels. **PLAYER scripts can read a global group**
  (`storage.globalSection(key):get`, read-only), e.g. a pace setting a player-side clock uses.
- **Settings that change prices of saved, already-rolled things:** store the multiplier on each item
  and, when it differs from the current setting, rescale only what nobody has acted on yet. Things
  already in play keep their numbers.
- `name`/`description` are **l10n keys**, not text. The text goes in
  `<mod>/l10n/<l10n context>/en.yaml` (`name: Xx Mod`, `price_desc: ...`). Ship the `l10n/`
  folder in the release.
- Other renderers: `textLine`, `select` (`argument = { l10n = ..., items = {...} }`), `color`,
  `inputBinding`.
- **Settings a global script needs: register the group in the global script** (file body, every
  load; `permanentStorage = false`) and read `storage.globalSection(key)` there, no forwarding. The
  values then live in the save (each game has its own), and tests can `:set()` them directly. Only
  `registerPage` must come from a PLAYER (or MENU) script.
- **Global scripts can't read `playerSection`.** Either have the player script forward the values
  in an event (send them on `onInit`/`onLoad` and from the `subscribe` callback, and keep defaults
  in the global until they arrive), or register the group from a global script so it lands in
  `storage.globalSection`.

### Making plugin data configurable: what it costs
Making a plugin value (a price, a spell's duration) configurable is heavy for a tiny mod. If it's
worth doing:
- **Price in dialogue:** filters only compare against constants, and `Choice` labels are literal
  strings (no `%Global`, `mwdialogue/dialoguemanagerimp.cpp`). `RemoveItem`/`AddItem` counts
  are **not** limited to constants in OpenMW: the `l` argument is a full expression
  (`components/compiler/exprparser.cpp`), so `player->RemoveItem "Gold_001" mod_price` works
  (vanilla Morrowind only took a literal). Use price **tiers** instead of a free
  number so buttons keep their figures: `tiers = "<global>"` on an info in `tools/build.py`
  expands it into one copy per tier (`docs/build-spec.md`), and a few lines of Lua write the chosen
  tier into the global from an `I.Activation` handler.
- **One settings page shared by several mods:** `I.Settings.registerPage` with a key that's already
  registered lists the page twice (`components/lua_ui/scriptsettings.cpp` appends), so exactly
  one script may register it (ship one shared `.omwscripts` at the same path in every mod of the set). A group whose page was never registered is hidden, not an error. Moving a group to
  another page keeps its saved values: storage is keyed by the group key.
- **Spell duration/magnitude:** a plugin record can't change at runtime. Clone it in a global
  script: `world.createRecord(core.magic.spells.createRecordDraft({ template = rec, effects = {
  { id = 'fortifyattribute', affectedAttribute = 'personality', range = 0, magnitudeMin = 5,
  magnitudeMax = 5, duration = secs } } }))`, which gives a `generated:...` id that persists in
  the save. Cache ids per value in `onSave` state, and check every cached id in "already active"
  gates.
- Budget about as much again as the mod itself, plus tests for the forwarded values.

