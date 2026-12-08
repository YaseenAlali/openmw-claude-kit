# Lua patterns from real mods

Worked techniques, each used in a shipped mod and checked in game or in automated tests. Read the
section that matches the task. `docs/lua.md` is the API overview; `docs/pitfalls/lua.md` and
`docs/pitfalls/ui.md` list what goes wrong. Source references are to the OpenMW 0.51 tree.

## Dialogue driven by Lua

**The basic bridge.** A PLAYER script forwards `UiModeChanged` (`newMode == 'Dialogue'`, `arg` = the
NPC) and `DialogueResponse` to a GLOBAL script as events. The global script writes mwscript globals that
the dialogue filters read. No `onUpdate` polling.
- `DialogueResponse` is sent **before** the info's result script runs, and Lua handles it a frame
  later. So route on `infoId` (pin the ids in the TOML), not on globals the result script changes.
- `infoId`/`recordId` arrive lowercased (`RefId::serializeText`).
- Gate the intro line on a global set when dialogue opens. A `Choice` line then gives Lua time to
  write a result global before the follow-up infos are filtered.

**Set dialogue globals in `I.Activation.addHandlerForType(types.NPC, fn)`**, not on `UiModeChanged`.
Activation handlers run before `world._runStandardActivationAction` opens the dialogue and builds the
topic list (`files/data/scripts/omw/activationhandlers.lua`), so the list sees this NPC's values. Keep
the `UiModeChanged` path as a fallback for dialogue opened without activation (ForceGreeting).
Returning nothing from the handler lets the normal activation continue.

**A topic only some NPCs answer, its line picked by Lua.** A new Topic whose infos are each filtered
only on a global (`xx_line == n`), with **no catch-all**, so it lists only while the global is above
0. The activation handler sets it for this NPC (0 for every other NPC) and calls
`types.Player.addTopic(player, 'x')`; the player script's `DialogueResponse` (`recordId == 'x'`) asks the
global script for the next line, so asking again tells another; `UiModeChanged` (old mode `Dialogue`)
clears it. This leaves greetings alone.

**Route on globals the result script sets, not on info ids**, when a menu has hundreds of generated
infos (material → item → pay). Each result script does `set xx_mat to n`; the GLOBAL script reads them
on `DialogueResponse`. This works because Lua handles the event a frame later, after the result script
ran (event tests set the globals themselves, so playtest it once).

**A value shown in a line must be written one step earlier.** "Steel longsword: %xx_p3 gold" is
filtered and printed when you click the item, before Lua sees that click. So the response to the
*previous* pick (the material) fills every item's price global, and the item's response fills the
global for the Pay step. A value that depends on no pick at all can go in the activation handler.
Reuse globals per step (`xx_p1..25` for item slots, then batch sizes); an add-on's items can number
from 1 per material and filter on `xx_mat == n` on top, reusing the base's globals and Choice numbers.

**Decide every branch at the intro.** Answer infos are filtered the moment a Choice is clicked,
before Lua sees it. So on the intro's `DialogueResponse`, compute the result for *every* choice and
write one global per choice (e.g. 0 nobody / 1 the speaker / 2 one / 3 several). Each answer info
filters on `Choice == n` + its own global.

**Lua can't put a string into dialogue text.** The dialogue bindings are read-only, and `%` macros only
print numbers (`%Global`) or speaker/player fields. To "say" a computed name, show it with
`ui.showMessage` during the dialogue: it lands **in the dialogue log**, and `\n` gives separate lines.

**Many near-identical infos: generate them.** A small `gen.py` writes the TOML and a Lua map
(`infos.lua`: pinned id → category). Make the ids a hash of a fixed key, so they stay stable across
reruns and text edits, and the TOML and the Lua never drift.

**Light pattern: Lua gate + dialogue Cast.** Lua only sets a state global in an `I.Activation`
handler. The paid info's result script does `player->RemoveItem "Gold_001" N` + `Cast "spell" player`
(a Touch spell). No Lua spell code and no info-id routing. Tests can't click the paid info, so cover it
with a hand test.

**Goods orders** (deliver N items to a named NPC): Lua sets the dialogue global on activation only
when the player carries the full count; the pinned hand-over info pays. Take unequipped stacks first
(`types.Actor.getEquipment` ids).

**Room rentals, generically:** every rent info's result script runs `set rent to 1` on the publican's
`rent` local (`DialogueRecordInfo.resultScript`, readable in the `DialogueResponse` handler); the
publican's own mwscript then sets the inn's owner global a frame or more later, so snapshot the rented
beds when the NPC is activated and look for the new one after the dialogue closes. `Local rent == 1`
filters a topic to publicans with a live rental.

**Companion orders for runtime NPCs.** There is no shared follower class. Vanilla's "travel together"
has 145 infos, each filtered to one companion (`AiWander 0 0 0` / `AiFollow Player`). For NPCs made at
runtime (no fixed id to filter on), add infos to that vanilla topic at the top, each filtered only on a
global the activation handler sets for this NPC (0 for everyone else), `addTopic` it, and route the
answers on pinned info ids in `DialogueResponse`. Follower frameworks count any actor with an active
`Follow` package, so Wait = a `Wander` 0 package, which also takes it off their lists.

`types.Player.journal(p).topics` lists only topics with journal entries: there's no Lua read of "known topics".

## Actors: spawning, AI, combat

**Spawn an actor "walking in".** For an interior, take a teleport door in the cell, look in its
destination cell for a door leading back, and use that door's `Door.destPosition`: where the player
would arrive, always on valid floor. Then `createObject` + `teleport(..., { onGround = true })`,
`addScript` a CUSTOM actor script and send it an event (e.g. to start combat).

**Spawn points out of sight:** `nearby.findRandomPointAroundCircle(pos, r)` (navmesh) in a player
script, plus `nearby.castRay` from eye height to pick a point the player can't see.

**Generated records.** `types.NPC/Creature/Book/Miscellaneous.createRecordDraft({ template = rec,
name = ... })` + `world.createRecord`. The template is copied whole (inventory, AI, race, face), so an
NPC draft only needs a new `name` (template on a clean NPC record from your plugin, never the player's:
`docs/pitfalls/actors-placement.md`). Creature drafts can't set health, and NPC drafts can't carry
attributes, skills or level: set them from a CUSTOM script on the spawned actor on its first active
frame (`onUpdate`, guarded by a saved flag). Book drafts take `text` (book markup), so notes and letters
can be written at runtime. A Container draft's `weight` is its **capacity**
(`mwlua/types/container.cpp`): a vanilla crate template holds little, so set e.g. `weight = 10000`.

**NPC magicka** is always `fNPCbaseMagickaMult` (2) × Intelligence, recalculated whenever Intelligence
or Fortify Maximum Magicka changes (`CreatureStats::recalculateMagicka`), so a player's magicka (1×)
can't be copied onto an NPC. Fatigue is recalculated from attributes too; health is not.

**Classes:** `types.NPC.classes.records[id].isPlayable` separates the 21 player classes from service
classes (Smith, Publican…), useful when a generated NPC must not pull in other mods' class-filtered
topics. There is no class draft.

**Summon effects:** `world.vfx.spawn(types.Static.records['VFX_Summon_end'].model, pos)` from the
global script where something leaves; on arrival the actor's own script does
`animation.addVfx(self, model)` + `core.sound.playSound3d(id, self)` on its first active frame (the
global teleport is deferred, so a sound attached in the spawn frame can miss).

**Local events reach actors in inactive cells** (`LuaEvents::callEventHandlers` only needs the object
to have scripts), but AI changes belong in `onUpdate`. To send an actor home: teleport it away and send
an event whose handler only stores the order; `onUpdate` (active only) starts the package once the
actor is loaded there.

**Leading an NPC somewhere.** `I.AI.startPackage{ type = 'Escort', target = player, destPosition = p,
cancelOther = false }` stacks over the NPC's own Wander (equal priority goes on top) and Wander
resumes when it ends. AiEscort waits while the player is over ~450 units away, works only within one
cell (the Lua binding fills the cell from `self.cell`) and ends a little short (~200 units from a
`nearby.findNearestNavMeshPosition` target). Detect the end by `I.AI.getActivePackage().type` no
longer being `'Escort'`. To face the counter again afterwards, teleport from GLOBAL with
`{ rotation = savedRotation, onGround = true }`. Actors can't levitate: a room reached only by Levitate
never ends the Escort, so always give it a timeout.

**A non-lethal fight with an existing NPC.** A CUSTOM script on the NPC runs `I.AI.startPackage{
type = 'Combat', target = player }`. The NPC is then engaged with the player, so
`canCommitCrimeAgainst` is false (`mechanicsmanagerimp.cpp`): the player's hits are no assault, no
guards come, bystanders don't join (only actors siding with the target do). Killing it is no crime
either, so any penalty is the mod's own (`NPC.expel`, `Player.setCrimeLevel`). End it the way Tamriel
Rebuilt's arenas do: check both health ratios every frame, and at the threshold set the NPC's Fight low
(`types.Actor.stats.ai.fight(self).base`) and `I.AI.removePackages('Combat')`; restore Fight later
(in `onInactive`, after the player leaves; a CUSTOM actor script can still change its own stats there).
`I.Combat.addOnHitHandler` can't make a fight fully safe: `attack.damage` is before armor and
difficulty scaling, and **on-strike enchantments and other magic never go through it**
(`mwclass/npc.cpp` `applyOnStrikeEnchantment`), and a per-frame check can't stop one huge hit.

**Kill credit:** `Died` carries no killer. An NPC script's `I.Combat.addOnHitHandler` sees every
melee, ranged and spell hit with `attack.attacker`; keep the last attacker (ignore hits with no
attacker, and hits on a corpse), report on `Died` plus `onInactive` (`Died` can be late). Also poll
`types.Actor.isDead` in a throttled tick, and count a disposed corpse (`not obj:isValid()` or
`obj.count == 0`, persisting a few ticks) as dead.

**Faction API.** `NPC.getFactions(actor)` returns every faction id (lowercase), not just the primary.
`get/setFactionRank` are 1-based (0 = not a member; only the player's rank can change). Also
`isExpelled`, `expel`, `clearExpelled`, `getFactionReputation`, `set/modifyFactionReputation`. Top rank:
`types.NPC.getFactionRank(p, id) >= #core.factions.records[id].ranks` (pcall: it throws for a faction
that doesn't exist). **Expulsion only follows reported crimes** (`mechanicsmanagerimp.cpp`), so a quiet
kill keeps you in. Stage one with `I.Crimes.commitCrime(player, { type =
types.Player.OFFENSE_TYPE.Murder, victim = npc })` → `{ wasCrimeSeen }`.

## Reading the world

**Global scripts can search unloaded cells.** `cell:getAll(types.NPC)` works. Find an object once and
cache it in the saved state; it stays trackable after it moves.

**Walking a whole town is cheap from a global script.** Exterior cells around a grid
(`world.getExteriorCell(x, y, cellInSameWorldspace)`; the 3rd argument picks the worldspace) plus a BFS
through teleport doors into interiors, reading `getAll(types.NPC)` in unloaded cells: ~10 ms for a town
of 100-250 NPCs. Cache it per town for the session; check liveness at answer time.

**Ownership, the engine's rule** (`mechanicsmanagerimp.cpp` `isOwned`; beds go through `sleepInBed`):
an object is "yours to use" when it has no NPC owner (or owner `player`) **and** either no owner faction
or you're in it at the required rank, **or** its owner global is non-zero, which overrides both. A dead
NPC owner still owns. An owned bed is only refused (crime, `sNotifyMessage64`) when someone sees you;
unseen, the rest menu opens anyway, so "the rest menu opened" doesn't mean "allowed". The engine also
lets **expelled** members use faction beds. Lua fields: `obj.owner.recordId` (NPC), `.factionId`,
`.factionRank` (1-based; `nil` = any rank), `obj.globalVariable` (read the value with
`world.mwscript.getGlobalVariables(player)[id:lower()]`). `NPC.getFactionRank` ignores expulsion: pair
it with `NPC.isExpelled`.

**Theft:** Lua has no theft or crime event, and an item's owner is cleared once it's in an inventory
(`containerstore.cpp`), so mirror `isOwned` above. World items: activation handler + "gone 0.2 s
later". Containers / pickpocketing: snapshot the inventory (`inv:resolve()` first) **when the Container
window opens** (player `UiModeChanged` → global) and diff when it closes. A snapshot taken on NPC
activation goes stale (talk now, kill and loot later → a false theft).

**What the player has done:** `types.Player.quests(p)[id]` is case-insensitive and returns nil when
that quest's master isn't loaded (skip, no error); compare `.stage >= n` rather than `.finished` (many
vanilla endings, `C3_DestroyDagoth` 50 among them, carry no finish flag). Bounty:
`types.Player.getCrimeLevel(p)`. Vampirism: the `pcvampire` global. Level:
`types.Actor.stats.level(player).current`.

**Bed data** (vanilla + Tribunal + Bloodmoon `Bed_Standard` refs): 722 NPC-owned, 491 unowned (mostly
caves, shrines, ruins, tombs), 124 faction-owned (guild halls, Temple, Legion, Blades, Ashlander yurts;
Great House strongholds need rank 2), 19 rent globals. TR inns use the same pattern (`Bed_Standard` +
`TR_*_Rent_*`); a few TR beds use quest globals.

**The rest/wait dialog** (`mwgui/waitdialog.cpp`): pressing Rest autosaves first (when the setting is
on; saving pushes and pops `Loading`/`LoadingWallpaper`), then advances 1 hour per tick, then removes
`Rest`; a due level-up pushes `LevelUp` right after. All hours are applied before `Rest` closes, so game
time between `Rest` opening and closing is the time slept. Lua mode names: `Rest`, `LevelUp`,
`Loading`, `LoadingWallpaper` (`mwlua/uibindings.cpp`).

**Cell changes without polling:** see `docs/lua.md` (`onTeleported`).

**Reference implementations in Tamriel Rebuilt / vanilla:** load the converted master JSON from
`~/.cache/openmw-modding/` in Python and grep Script `text` (e.g. `GetHealthGetRatio` + `StopCombat`
finds TR's non-lethal arena).

## Items, gold and records

**Gold.** Take it with `inventory:findAll('gold_001')` + `item:remove(n)` across stacks (copy the
userdata list into a table before sorting); give it with
`world.createObject('gold_001', n):moveInto(inventory)`.

**Soul gems:** `types.Item.itemData(obj).soul = 'creature id'` works on a fresh `createObject` before
`moveInto` (global script; throws on an unknown creature). A creature's soul is
`types.Creature.records[id].soulValue`; vanilla prices a filled gem at gem value × soul.

**Items from an optional add-on can vanish from a save** (add-on removed). `world.createObject` on a
missing record throws, so check `types[t].records[id]` before handing anything over and drop that line
quietly.

**Holding the player's item for a while** (consign, store, repair): read what you need (`recordId`,
`itemData.condition`, `itemData.enchantmentCharge`), then `obj:remove(1)`; giving it back is
`world.createObject(recordId)` + the itemData fields restored + `moveInto`. No holding cell or
container needed. Works for self-made items too: `ESMStore::write` saves every runtime (`Generated:`)
record whether anything references it or not.

**Player-made records** have ids `Generated:0x…` and exist only in that save. To carry one into another
game, store its fields and rebuild it with `createRecordDraft` + `world.createRecord` (cache the new id
per save). Armor, clothing and weapon drafts can't set body parts, so template them on a static record
with the same `model` (and `type`), then override name, enchant, value and so on. Spell and enchantment
drafts take `effects` as plain tables (`id`, `affectedSkill`, `affectedAttribute`, `range`, `area`,
`magnitudeMin/Max`, `duration`). `core.magic.effects.records` is keyed by string id. To make a
self-enchanted item in a test: `world.createRecord(types.Weapon.createRecordDraft{ template = ...,
enchant = ..., name = ... })`.

**Pricing a self-made item:** record value (= the plain item's) + enchant points × a per-type factor
fitted to vanilla enchanted gear. Vanilla/TR loot keeps its record value (it already prices the
enchantment). Enchant points: `docs/pitfalls/lua.md` (the `cost` field is the cast cost).

**Item cards.** `types.Weapon/Armor/Clothing.record(id).icon` is already a full VFS path, so
`ui.texture{ path = rec.icon }` works as is; magic effect records have `.icon` too. Enchantment effects:
`core.magic.enchantments.records[id].effects`, each with `.effect` (the MagicEffect record: `name`,
`hasMagnitude`, `hasDuration`, `isAppliedOnce`, `hasAttribute`, `hasSkill`, `baseCost`),
`magnitudeMin/Max`, `duration`, `area`, `range`, `affectedAttribute/Skill`.
- **Autocalc enchantments report `charge = 0` and `cost = 0` in Lua** (the raw record). The engine
  computes them (`mwmechanics/spellutil.cpp` `getTotalCost`); port it. Armor class (Light/Medium/Heavy)
  isn't a record field either: weight vs `i<Slot>Weight` × `fLightMaxMod`/`fMedMaxMod` (`mwclass/armor.cpp`).
- **Engine wording for effects** lives in `apps/openmw/mwgui/widgets.cpp` (`MWSpellEffect::updateWidgets`:
  "25 to 45 pts", "for 5 secs", "in 10 ft", "on Touch"; constant effects get no duration or range) and
  `components/esm3/loadmgef.cpp` `getMagnitudeDisplayType` (percent: resists, weaknesses, Chameleon,
  Blind, Dispel, Reflect; feet: Telekinesis, Detect *; x INT: Fortify Maximum Magicka). Fortify/Drain
  Attribute/Skill: replace the word in `effect.name` with `core.stats.Attribute/Skill.record(id).name`,
  guarded by `effect.hasAttribute/hasSkill`.

## UI windows

**A custom window over dialogue.** `I.UI.addMode('Interface', { windows = {} })` on top of Dialogue
hides the dialogue window, and `removeMode('Interface')` brings the conversation back. To refresh the
window, destroy and recreate only the element; don't remove and re-add the mode: the `UiModeChanged`
from the remove arrives a frame later and destroys the new window. Destroy the element on any
`UiModeChanged` whose `newMode ~= 'Interface'` (Escape). Open the window by the player clicking the
real topic, not by an event on the same frame as `activateBy`.

**Open a book or scroll from Lua:** `I.UI.addMode('Scroll', { target = item })` (player script) shows
it as if the player read it.

**List + card window** (a shop, a catalog, a job board, a live event):
- One `ui.create{ layer = 'Windows', template = T.boxSolidThick }` centered with
  `anchor`/`relativePosition` 0.5, holding a column: title, then **fixed-size framed panels** (list |
  card side by side, then actions, then a log). Vanilla-looking, and the window never jumps between
  entries. `panel(w, h, items)` = `T.box` around a plain widget of `size = v2(w - 4, h)` (a thin box
  border is 2 px a side; thick is 4) with a Flex at `position = v2(PAD, PAD)` inside; content width is
  `w - 4 - 2*PAD`. Spacing is empty widgets with a `size`; wrapped text is `T.textParagraph` with
  `size = v2(width, 0)`. ~700 px wide (list 230 + card 450) fits at 1600x900.
- Right-aligned button: put it in a widget of the full width and give the button
  `props = { relativePosition = v2(1, 0), anchor = v2(1, 0) }`.
- `button(label, fn, color)` = box + padding + label with `focusGain/focusLoss` recolouring and
  `element:update()`; `fn = nil` gives an inert, dimmed "disabled" button.
- **List rows need a click cover.** `T.textParagraph` is a read-only TextEdit that swallows
  `mouseClick`, so make each row a plain widget of fixed `size = v2(w, ENTRY_H)` holding the text
  column plus, laid over it, an empty widget `{ props = { relativeSize = v2(1, 1) }, events = {
  mouseClick = ..., focusGain = ..., focusLoss = ... } }`. Selected row header-coloured.
- **Row height = the longest row** (~16 px a line at the default UI scale: a 3-line title + one status
  line needs 68 px). Keep the list's second line short and put the full sentence on the card.
- **A pinned footer needs a size**: a button row at `relativePosition = v2(0, 1), anchor = v2(0, 1)`
  inside a plain widget is clipped to nothing unless the wrapper has `size = v2(innerWidth, 30)`.
- **Hover vs redraw:** bump a generation counter in `render()` and ignore hover callbacks from an
  older generation (destroying the element sends `focusLoss` to the hovered widget).
- Icons: `{ type = ui.TYPE.Image, props = { resource = ui.texture{ path = rec.icon }, size = v2(32, 32) } }`,
  16 px for effect icons next to their text line.
- State: the global script sends one plain table (`view`) per reply; the player script keeps `view`,
  the selected entry and any clock, and `render()` rebuilds the whole layout from them (destroy +
  recreate the element, keep the `Interface` mode). Clicking a list entry only sets the selection and
  re-renders: no event to global.
- **Long lists:** the MWUI templates have no scroll widget, so a list that can grow needs tabs or pages
  (e.g. 5 entries a page).

**Redraw part of a window: nest an element.** A layout's `content` can hold another element
(`ui.content({ ..., listEl })`). Updating the inner one (`listEl.layout = ...; listEl:update()`) leaves
the rest alone, e.g. a suggestion list redrawn on every keystroke without rebuilding the
`textEditLine`. Enter in a text field: the widget's `keyPress` event, `e.code == input.KEY.Enter` (or
`NP_Enter`).

**Real time while a window is open.** `Interface` mode pauses the game: player `onFrame(dt)` still
runs but gets `dt = 0`, and global `onUpdate` also gets 0. Time a live UI with `core.getRealTime()`
deltas in `onFrame`. Global events still go through while paused. **Keep the authority in global, the
clock in the UI:** the player script sends "tick" events when its timers fire; each carries the entry
index and a `seq` that bumps on every change, so a tick that crossed a fresh change in flight is
ignored. Keep a `busy` phase while an event is in flight so `onFrame` never sends twice, and drop
replies that arrive after the window closed.

**A read-only view of the same window from a spell:** the player script catches the cast (watch for
its active spell landing, `docs/lua.md` Actor API notes) and asks global for the view with a flag that
hides the actions; the window opens over normal play (`addMode('Interface')`), Close returns to it. A
free always-succeeding Spell, not a Power. Give it after character creation (`docs/pitfalls/lua.md`).

**One sentence builder for both scripts.** A shared `text.lua` (`core.l10n` works in GLOBAL scripts
too) words titles, statuses and book markup from plain data. Global needs it for what it bakes into
records and for messages; the player script uses it for the window. The view sends data + facts,
never sentences.

**Fade to black** (no fade API): `ui.create{ layer = 'FadeToBlack', type = ui.TYPE.Image, props = {
relativeSize = v2(1, 1), resource = ui.texture{ path = 'white' }, color = black, alpha = 0 } }`, alpha
stepped in `onFrame(dt)` (real time). `FadeToBlack` sits under `HUD`, like the engine's own fader. Turn
`types.Player.CONTROL_SWITCH.Controls` off while black, and back on in `onLoad` if saved mid-fade.

**The game never shows the weekday** (the rest menu shows only the date and day count). A mod gated
on a weekday should print it in its own UI; `calendar.formatGameTime('*t').wday` is 1 Sundas .. 7
Loredas. For a full date, see `docs/pitfalls/lua.md` (the year).

**`camera.setPitch(v)`**: positive `v` looks down.

## Settings

See `docs/lua.md`, "Settings pages". **Bounds in one table:** `LIMITS = { count = { 1, 10 }, ... }`
feeds both the settings `argument = { min, max }` and an `opt()` getter that clamps and rounds again
(values written to storage by the console, a test or an old save). Test it by writing 50 / -3 / 0
straight to storage. **Settings that change prices of things already rolled:** store the multiplier on
each item and, when it differs from the current setting, rescale only what the player hasn't acted on.

## Cross-save data

Storage sections are `Persistent` by default (`storage.globalSection(key)`, written from a global
script). They live in `global_storage.bin` / `player_storage.bin` in the **config dir** (a test
profile's `--config` dir), outside any save, and are written **only on a clean exit**: a test that
checks them in a second game must end the first with `core.quit()`, not a kill.

## Working with other mods

- **Guard mods that send guards after anyone fighting the player** (e.g. Protective Guards): a mod
  that starts a friendly or scripted fight needs an opt-out through that mod's interface, if it has one
  (`I.<Mod>.addHandler(fn, name)` returning false for your fight; check both aggressor/target orders).
  Register lazily (first use), not in the file body, so load order doesn't matter. Test with the mod
  unpacked into the test profile.
- **Frameworks whose window pauses the game** (e.g. a character-traits framework): GLOBAL tests stall
  until a player test script makes the pick from `onFrame`, and only once `I.UI.getMode() == 'Interface'`
  (sending it earlier *opens* the window).
- **Optional integration**: `local x = I.OtherMod; if x and x.fn then pcall(x.fn, ...) end`.

## Testing patterns

- **Test hooks.** A `force` table in the interface (`I.XxMod.force{ result = 1, skim = true }`) replaces
  dice rolls, so tests are deterministic. It's never set in normal play. Read GMSTs through it too
  (`force.gmst or core.getGMST(...)`): GMSTs can't be set from Lua, and the vanilla value often can't
  tell "applied" from "ignored".
- **Check the plugin really loaded** by looking for pinned ids in `core.dialogue.topic.records[topic].infos`.
- **`npc:activateBy(player)`** from a global script opens that NPC's dialogue (tests, screenshot directors).
- **Drive a window from a GLOBAL test:** the mod's player script exposes `I.XxUi.select(tab, i)` (what a
  click does); the test's PLAYER script calls it on a test event and replies, and the runner fails on any
  `Lua error ... scripts/xx_mod/` line, so every tab, entry and page gets drawn once. The window pauses
  the game (GLOBAL `onUpdate` stops), so a PLAYER test script steps through open/type/pick in `onFrame`,
  closes the window, then reports with a global event.
- **Keep a mod's window shut in tests:** a test PLAYER script loaded after the mod handles the same
  event first (newest script first) and returns `false`, which stops it reaching the mod's handler.
- **Settings in tests:** `storage.globalSection(key):set(k, nil)` puts a setting back to its default
  (only for registered keys); setting the explicit default reads clearer.
- **Kill an actor from a global test:** `obj:sendEvent('ModifyStat', { stat = 'health', amount = -1e7 })`
  (built-in `actorcontroller.lua`), or a real hit: `npc:sendEvent('Hit', { attacker = player, successful =
  true, sourceType = 'melee', strength = 1, damage = { health = 100000 } })` (`docs/testing.md`).
- **Rests driven from Lua** (`I.UI.setMode('Rest')`, `world.advanceTime(h)`, `setMode()`) skip the
  autosave: add a case that saves from a MENU test script mid-rest (`menu.saveGame`), and one that
  switches to `LevelUp` instead of closing.
- **Days on the real calendar:** move days with `world.advanceTime(hours)` (hours; `core.getGameTime()`
  shows it a frame or two later) rather than forcing state that resets other things.
- **Boundaries in random tests.** If a value is `min(limit, raise)` and a raise must beat the current
  value by 10, the result can land **exactly** on the limit: assert `>= limit`, not `> limit`. When a test
  fails once at random, look for the equality case.
