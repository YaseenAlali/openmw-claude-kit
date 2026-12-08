---
name: new-mod
description: Create or extend an OpenMW/Morrowind plugin mod (dialogue, topics, quests, greetings, globals, mwscript, NPCs, optionally Lua) in this kit's mods/ folder using tools/build.py. Use when the user asks to make, generate, add to, or change a mod's dialogue/quest/script content.
---

# Making a mod

Work from the kit root; mods live in `mods/<mod>/` (create new ones there). Everything below uses
`python3 tools/<x>.py`. **Never hand-write tes3conv JSON for dialogue**: build.py generates ids, links
and the header correctly. If this is the first mod in a session, run `python3 tools/doctor.py` once.

## 1. Pin down the design (ask only what you can't infer)
- Who says it: which NPCs, factions, classes or cells. When: conditions, quest stages. What it
  does: result scripts.
- New topic, or lines added to a vanilla topic or greeting? Does it need a quest (journal)?
- Pick a short **prefix** (`xx_`) for every new id except player-visible topic names.
- Prefer adding to the world over changing it: never edit a master's (vanilla or another mod's) records
  when your own copy, used only where you need it, does the job.
- Read `docs/pitfalls.md` and the topic files it points to. Also read `docs/dialogue.md` if touching
  vanilla dialogue, and `docs/lua.md` + `docs/lua-patterns.md` if Lua is involved.

## 2. Resolve every vanilla id before writing the spec
- `tools/ids.py find 'regex' -t Npc|Faction|Class|Race|Cell|MiscItem|Book|Dialogue:Topic|...`
  (run `tools/ids.py build` first if the cache is cold)
- Inserting into vanilla dialogue: `tools/topic.py Morrowind.esm "Greeting 5" 50 <npc or text>`
  gives the info id to use as `after`. Check Tribunal.esm and Bloodmoon.esm too if relevant.
- Faction ids are case-sensitive in output (`Temple`, `Imperial Cult`, `Thieves Guild`); ids.py
  shows the display names.

## 3. Write `mods/<mod>/<mod>.toml` (format: `docs/build-spec.md`; example: `docs/build-example.toml`)
- Order infos most specific first: the first info whose conditions all pass wins.
- Give every line in a vanilla dialogue a speaker restriction or condition.
- New topics need a way to become known: a hyperlink in some spoken text, `AddTopic` in a
  result script, or a `start = true` script that AddTopics them.
- Put `Choice` menus in the prompt info's `script`, then write one info per answer with
  `if = ["Choice == n", ...]`, placed **above** the prompt.
- **A topic only lists for NPCs where an info matches.** Don't add a catch-all line to a new
  topic unless every NPC should offer it; give each opener a speaker condition, or a global that
  Lua sets in an `I.Activation` handler (`docs/dialogue.md`, "Making a topic known").
- Lua that routes on dialogue: pin every info id the Lua checks (`id = "..."`) from the start.
- Numbers in text: `%GlobalName` prints a global's value.
- Anything build.py doesn't model (NPCs, items, cells): add raw records via `include`/`[[record]]`.
  Get their shapes from `docs/records.md` or by converting a similar vanilla record.
- **Placing an NPC/creature in a cell:** take the spot from `tools/spots.py "Cell" --near X Y`
  (pathgrid = open, walkable floor). Never derive it from other refs' positions: that puts NPCs
  inside walls and furniture (`docs/pitfalls/actors-placement.md`).

## 4. Build and fix
```
python3 tools/build.py mods/<mod>/<mod>.toml
```
It stops on lint ERRORs. Fix every ERROR. Read each WARN and either fix it or explain why it's
intended. Round-trip failures mean tes3conv changed something, so investigate before shipping.

## 5. Enable and set up testing
- Enable the mod in the user's openmw.cfg by adding `data="<abs mod dir>"` + `content=<mod>.omwaddon`
  (and `content=<mod>.omwscripts` for Lua) after its masters (`docs/openmw-cfg.md`). **Confirm with the
  user first**, and remind them to close the launcher (it overwrites the cfg). `play.py` and the test
  runners don't need this: they add the mod to a throwaway profile.
- Write a console test kit `mods/<mod>/test_script`, e.g. `coc "Balmora, Temple"`,
  `player->additem gold_001 20000`, `Journal xx_quest 10`. `tools/play.py <mod>` runs it at startup.
- **If the mod places any NPC/creature:** run `python3 tools/placecheck.py mods/<mod>/<mod>.json`
  (opens the game hidden and muted for a few seconds per NPC) and fix every FAIL; read every WARN.
- Optional: `tools/compilecheck.py mods/<mod>/<mod>.json` compiles all scripts in the real engine.
  **It opens the game for a few seconds, so ask the user before running it.**

## 6. Automated tests (Lua mods)
Copy `templates/tests/` to `mods/<mod>/tests/` (`docs/testing.md`). Give the mod an `I.<Mod>.force{}`
hook so tests can fix every dice roll, and write tests as one playthrough that sends the player
script's events with the pinned info ids. Run it (no asking if no game is running and no other session
is working here, else ask; ~15 s or more) and mutation-check once: break one rule on purpose and confirm
a test catches it. Use `NOTE` lines for "what happens if..." questions.

## 7. Hand-off to the user
Start a playtest with `python3 tools/play.py <mod>` (throwaway profile, only this mod, the kit, a
boosted character) when the user wants to try it. Tell them what to test in game (which NPC, what to
say, what should happen), and any WARNs you left in on purpose. Once they've played it, suggest pinning
the generated info ids (`id = ...` from `<mod>.json`) so later edits don't break saves.
To see a flow or a framing yourself, use the `playtest` skill (ask first).

## 8. String review and release (when the user asks to ship)
- **String review:** write every player-facing string (dialogue lines with when each shows,
  choice labels, Lua messages, NPC names, book text) to one file the user can comment on line by
  line. Apply the comments, rebuild, rerun the tests.
- **Release:** build `mods/<mod>/dist/` as in CLAUDE.md, "Releasing", and compare the zipped files
  against the current build. Screenshots: `playtest` skill.

## Lua part (if needed)
See `docs/lua.md`: `.omwscripts` needs its own `content=` line. Share state with dialogue
through GlobalVariables declared in the spec. For a settings page (Options > Scripts) see `docs/lua.md`,
"Settings pages"; read its "what it costs" part before making plugin values (prices, spell durations)
configurable. Check the engine version table before using newer APIs.
