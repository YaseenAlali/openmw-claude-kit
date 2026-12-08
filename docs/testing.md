# Testing a mod

Every mod with Lua gets automated tests in `mods/<mod>/tests/`. Start from `templates/tests/`
(copy the folder in): `run_tests.py`, `modtest.omwscripts`, `scripts/modtest/{global,player,actor}.lua`.
- `run_tests.py` builds a throwaway profile (your openmw.cfg without the dev lines, its own user-data,
  the mod added if openmw.cfg doesn't load it yet) and runs the test GLOBAL script as one continuous
  playthrough. It prints `TEST_OK/FAILED`, `NOTE` and `ALL_DONE`. It runs muted and hidden
  (`tools/testenv.py`: headless gamescope + null audio; `TEST_VISIBLE=1` shows the window), never
  touches openmw.cfg, and fails on any Lua error from the mod's own scripts (`scripts/<mod>/`).
- Dialogue can't be clicked from Lua, so tests send the same events the mod's player script forwards,
  using the pinned info ids. Dice come from an `I.<Mod>.force{}` hook in the mod's interface (never set
  in normal play). Tests check state, gold, reputation and the mod's globals.
- `NOTE` lines are for "what happens if..." questions: observations, not pass/fail checks.
- Mutation-check new tests once: break the code on purpose and confirm a test fails. Make sure the
  test's data actually exercises the code: a dedupe test passed with the dedupe removed because the
  duplicates never ranked in the top 3; the fixed test disabled the other candidates.
- UI code can't be asserted from a GLOBAL test, so the runner fails on any Lua error from the mod's
  own scripts and you let the real window draw once (`docs/lua-patterns.md`, Testing patterns). When
  looping UI checks, close the window between iterations, or the next check still sees mode
  `Interface` from the previous one.
- Save + reload inside one run: a MENU test script calls `menu.saveGame(desc, slot)`, then ~1.5 s later
  `menu.loadGame(dir, file)` with the **file name** from `menu.getSaves(dir)` (not the slot name). The
  load recreates the test GLOBAL script, so carry the phase through `onSave`/`onLoad`.
- Cross-save behaviour: two processes on the same profile; game 1 ends with `core.quit()` so Lua
  storage is written, game 2 starts fresh.
- Translated games rename cells (= cell ids). To test a mod against that, write a small script that
  copies the masters' JSON with every cell renamed, convert them back, and load them over the real ones
  in a runner variant. Mods that move NPCs (town overhauls): load their plugins in the profile too
  (plugins alone load fine headless, no meshes needed).
- "Nothing extra" inventory checks compare counts per item: test characters wear starting clothes,
  so an "id is in the kit" check misses duplicates.
- The skip-menu test character is an Acrobat with **Hand-to-hand 100** (most other skills 5): tests that
  depend on a skill's level set it first.
- Character creation can be simulated by setting the global `chargenstate` to 1, then back to -1.
- **Real melee hits from a GLOBAL test:** `actor:sendEvent('Hit', { successful = true, sourceType = 'melee',
  type = 1, strength = 1, attacker = player, weapon = <weapon object in the player's inventory>, damage =
  { health = n } })`. It runs the actor's `I.Combat` hit handlers and the engine's damage handler, so
  health really drops and a kill really kills (`OnDeath` mwscripts fire). Handlers run newest first,
  so a mod's handler sees health **before** the hit. A test player that must survive hostiles: a player
  test script sets `health.base`/`current` to 100000 (`MT_GodMode` in the template).
- Empty interiors (no actors) for tests that spawn hostiles or turn the PC into a monster: Balmora, Vori's
  House / Dralcea Arethi's House / Rarayn Radarys' House; Caldera, Nedhelas' House; Pelagiad, Dralas Gilu's
  House. Owned items: don't pick anything up. More: Cell records in the cached Morrowind JSON whose
  references hold no Npc/Creature/LeveledCreature ids.
- "Check the logs" after a play.py run: `mods/<mod>/tests/.out/play/game.log` (incl. the mod's `print`) and
  `config/console_history.txt` (the commands typed; console replies aren't logged anywhere).
- A run opens the game for ~15 s or more: **run it without asking only if no game is running
  (`pgrep -a -x openmw`) and no other Claude session is working in this folder**; otherwise ask. Never
  kill a game you didn't start.

## Levels of checking, cheapest first
1. `tools/build.py` (lint + round trip) on every change.
2. `tools/placecheck.py` after placing any actor.
3. `run_tests.py` for Lua mods.
4. `tools/compilecheck.py` for mwscript-heavy mods (opens the game: ask).
5. A hand playtest by the user with `tools/play.py` (the only check that clicks UI and reads text).
6. `tools/playtest.py` + the `playtest` skill when Claude must see something itself (screenshots).
