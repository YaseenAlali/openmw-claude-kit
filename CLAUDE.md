# OpenMW modding kit

A workspace for making OpenMW (Morrowind) mods with Claude: plugins (dialogue, quests, NPCs, cells,
mwscript) built from TOML specs, Lua scripting, automated in-engine tests, playtests and releases.
**First thing in a new session that will touch a mod: `python3 tools/doctor.py`** (engine version,
tes3conv, openmw.cfg, masters). Fix any FAIL before going on.

Layout:
- `mods/<mod>/`: one folder per mod (the user's own work; gitignored by the kit, ideally each its own
  git repo). **New mods go here.** Paths in the docs (`mods/<mod>/tests/`) are relative to the kit
  root; run every command from the kit root.
- `tools/`: Python modding tools (below; full notes `docs/tools.md`).
- `docs/`: reference learned from real mods and the engine source. **Read the relevant file before
  starting that kind of work.**
- `templates/tests/`: the automated test harness to copy into `mods/<mod>/tests/`.
  `templates/release/`: the readme skeleton for a release.
- `.claude/skills/`: `new-mod` (make or change a mod), `tile-cell` (a new interior from an ASCII map),
  `playtest` (Claude drives the game and takes screenshots).

## Tools (use these instead of hand-editing JSON; full notes: `docs/tools.md`)

Masters are auto-converted and cached in `~/.cache/openmw-modding/`. The tools read `$OPENMW_CFG`
(default `~/.config/openmw/openmw.cfg`) and `$TES3CONV` (default `tes3conv` on PATH).

| Command | Use |
|---|---|
| `tools/doctor.py` | Check the setup |
| `tools/build.py mod.toml [--data DIR]` | **Make or update a plugin** from a TOML spec (ids, links, header, lint, convert, round trip). Format: `docs/build-spec.md`, example `docs/build-example.toml` |
| `tools/lint.py mod.json\|.omwaddon [--prefix x_]` | Catch silent failures (missing ids, dirty vanilla edits, Choice mismatches, broken journals) |
| `tools/ids.py find REGEX [-t Type]` | Look up vanilla ids (`ids.py build` warms the cache) |
| `tools/topic.py Morrowind.esm "Greeting 5" 50 larrius` | A dialogue's info chain (vanilla info ids for `after = "..."`) |
| `tools/tilecell.py layout.toml -o records.json [--kit F]` | **A new interior from scratch** from an ASCII map (Imperial fort or Hlaalu house tiles, lights, pathgrid): `tile-cell` skill, `docs/tilecell.md` |
| `tools/meshbounds.py ID...` | A vanilla object's mesh size (clearances, spacing furniture) |
| `tools/spots.py "Cell" --near X Y` | Safe NPC spots from the pathgrid. **Never place NPCs from other refs' coordinates** |
| `tools/placecheck.py mod.json` | **Run after placing any NPC/creature** (hidden, muted game) |
| `tools/compilecheck.py mod.json` | Compile scripts in the real engine. **Opens the game: ask first** |
| `tools/play.py MOD [--also X] [--kit F] [--fresh] [--random-pc] [--menu]` | **Open the game for the user's playtest** (throwaway profile, only that mod, `test_script` kit, boosted character). Read `docs/tools.md` before using its options |
| `tools/playtest.py MOD [--director DIR]` | A game Claude drives (screenshots): `playtest` skill. **Ask first** |
| `tools/xt.py key F12 \| click X Y \| move X Y \| win` | Send input to that game window (Linux/X11) |

## Working rules
- **Pick a prefix** (`xx_`) for every new id of a mod. Never edit a master's records (vanilla or
  another mod's) when your own copy, used only where you need it, does the job: edits to shared records
  are what makes mods conflict.
- **Pitfalls first:** `docs/pitfalls.md` indexes every known silent failure by topic. Skim the topic
  files your task touches before any mod work. When you hit a new one, add it there right away; when a
  pitfall turns up in one mod, grep every other mod in `mods/` for the same pattern and fix them too.
- **Place actors from the pathgrid** (`spots.py`) and run `placecheck.py` after placing any.
- **Pin info ids** (`id = "..."` in the TOML) for every line Lua routes on, and for every line once
  a mod is released: generated ids change when an info's text or conditions change, which breaks saves.
- **Don't open game windows by surprise.** Test runners and placecheck run hidden and muted
  (`tools/testenv.py`); run them without asking only when `pgrep -a -x openmw` shows no game and no
  other Claude session is working in this folder, otherwise ask. compilecheck and playtest open a
  visible game: always ask first. Never kill a game you didn't start.
- **Never edit `openmw.cfg` while `openmw-launcher` is open** (it writes the file back on Play/close),
  and confirm with the user before editing it at all. `play.py` and the test runners don't need it:
  they build throwaway profiles.

## Testing a mod (full guide: `docs/testing.md`)

Every mod with Lua gets automated tests in `mods/<mod>/tests/` (copy `templates/tests/`): one
continuous playthrough printing `TEST_OK/FAILED`, `NOTE`, `ALL_DONE`. Mutation-check new tests once.
Hand playtests go through `tools/play.py` (the user plays; only that mod loaded, a test kit from
`mods/<mod>/test_script`).

## Releasing

`mods/<mod>/dist/` holds the release:
- `<Name>/` with the plugin, the `.omwscripts`, `scripts/`, `l10n/` (if any) and `readme.txt`
  (skeleton: `templates/release/readme.txt`). No tests, test scripts or build sources.
- `<Name>-<version>.zip` of that folder, and a short page description for wherever it's published.
- Readme sections: What it does, Requirements, Installation, Saves, Compatibility, Changelog,
  Permissions. Ask the user for the author name and permissions; never guess them.
- Before the release, review every player-facing string with the user (one file they can comment on
  line by line).
- Before releasing any Lua UI change, have the user click **every** list row, tab and button in a
  `play.py` run of the release folder (a scratchpad copy). GLOBAL tests can't click, so a dead click
  ships unseen (`docs/pitfalls/ui.md`).
- Run the tests against the release folder too: `run_tests.py --data mods/<mod>/dist/<Name>`.
- Optional add-ons (e.g. Tamriel_Data class coverage) are their own optional file: `<mod>_td.toml` →
  `dist/<Name>_TD/` + `<Name>_TD-1.0.0.zip`, with their own readme and version. **Don't bump the main
  mod's release for an add-on.** If it needs Lua, it ships its own `.omwscripts` (`scripts/<mod>_td/`).

## Reference docs (read on demand)
- `docs/build-spec.md`: the TOML spec format for build.py (`docs/build-example.toml`: a working spec)
- `docs/pitfalls.md`: index of every known silent failure, split by topic into `docs/pitfalls/*.md`
- `docs/tools.md`, `docs/testing.md`, `docs/openmw-cfg.md`: the full tools table, the testing guide, enabling mods and the launcher
- `docs/mwscript.md`: where to find exact command signatures (315 commands), syntax, text macros, test setups
- `docs/dialogue.md`: adding to, editing or deleting vanilla dialogue and greetings; how OpenMW orders infos; making topics known; journals; the filter catalogue
- `docs/records.md`: tes3conv and the plugin JSON shapes; Cell and reference placement, NPC, Script (locals, start scripts), globals, flags, patch plugins
- `docs/lua.md`: the Lua API overview (contexts, handlers, events, interfaces, packages, timers, a version table), dialogue↔Lua bridging, settings pages, dev loop (`reloadlua`, `luag`), performance
- `docs/lua-patterns.md`: worked techniques from real mods (dialogue driven by Lua, spawning, combat, ownership, UI windows, testing)
- `docs/tilecell.md`: building interiors from tiles

**Engine version:** the docs were written against OpenMW **0.51.0** (Lua API revision 129). `doctor.py`
prints the installed one. On a newer engine, check `docs/lua.md` "Versions" and update it as you learn.
A checkout of the OpenMW source at the matching tag (`git clone https://gitlab.com/OpenMW/openmw`) is
the best reference for engine behaviour (`apps/openmw/mwdialogue/filter.cpp`, `apps/openmw/mwscript/`,
`apps/openmw/mwlua/`, `files/lua_api/`); the docs cite paths in it.

Other paths:
- Runtime log: `openmw.log` next to `openmw.cfg` (a throwaway profile writes its own). Script compile
  errors show up there.

## Engine behaviour worth knowing

- **A known topic only lists for NPCs where one of its infos matches** (Choice-only infos don't
  count). Hide topics by leaving out catch-all infos; set Lua-driven globals on activation. See
  `docs/dialogue.md`.
- **`%GlobalName` in dialogue text prints a global's value** (e.g. `You owe me %xx_owed gold.`).
- **Topics are hidden until known.** A topic shows up in the list only after it appears as a
  hyperlink in text an NPC has said **who also answers that topic** (another NPC's mention teaches nothing),
  or after `AddTopic "id"` runs. To make a topic available automatically, use a **StartScript** that
  runs `AddTopic` and then `StopScript` (`docs/build-example.toml`).
- **Start scripts** run on new game **and on every save load** (`mwstate/statemanagerimp.cpp`), so they
  also reach existing saves. Keep them idempotent (a done-flag: `docs/pitfalls/dialogue-records.md`).
- `Player->ModReputation n` changes the player's global Reputation (without `Player->`, a dialogue result changes the speaker's). `ModPCFacRep n "Faction"` changes
  standing inside a faction.
- Faction IDs are case-sensitive in the JSON: `Temple`, `Imperial Cult`, `Thieves Guild`, and so on.
