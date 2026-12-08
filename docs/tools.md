# Tools (full reference)

CLAUDE.md has the short table; this is the full one. Run from the kit root. Masters are auto-converted
and cached in `~/.cache/openmw-modding/` (`$OPENMW_MOD_CACHE`). The tools read `$OPENMW_CFG` (default
`~/.config/openmw/openmw.cfg`) and `$TES3CONV` (default: `tes3conv` on PATH). Pure Python 3.11+ stdlib.

| Command | Use |
|---|---|
| `python3 tools/doctor.py` | **Check the setup**: engine version, tes3conv, openmw.cfg, masters, optional playtest deps. Run it first |
| `python3 tools/build.py mod.toml` | **Make or update a plugin** from a short TOML spec. It generates ids and prev_id links, fills the header, lints, converts, and verifies the round trip. `--data DIR` finds a master outside openmw.cfg. Format: `docs/build-spec.md`; example: `docs/build-example.toml` |
| `python3 tools/lint.py mod.json\|.omwaddon [--prefix x_] [--data DIR]` | Catch silent failures: missing ids (actors, factions, items, quests, topics, globals, scripts), bad placement, dirty vanilla edits, Choice mismatches, broken journals. Exit 1 on errors |
| `python3 tools/ids.py find REGEX [-t Npc\|Faction\|Class\|Race\|MiscItem\|Cell\|Dialogue:Topic\|...]` | Look up vanilla ids. `ids.py build` warms the cache (~3 s) |
| `python3 tools/topic.py Morrowind.esm "Greeting 5" 50 larrius` | Print a dialogue's info chain (vanilla info ids for `after = "..."`) |
| `python3 tools/tilecell.py layout.toml [-o records.json] [--kit FILE]` | **Build an interior cell from scratch** from an ASCII map with the Imperial small or Hlaalu tileset: picks every corridor/room piece and its rotation, adds meshless lights and a pathgrid (so spots.py/placecheck work), `@` load doors; `--kit` writes a `coc` + `positioncell` kit for `play.py`. Importable (`tilecell.build`) for a mod's gen.py. Full guide: `docs/tilecell.md`; example: `docs/tilecell-example.toml` |
| `python3 tools/meshbounds.py ID [ID...]` | **Mesh size of a vanilla object** (vertex bounds from Morrowind.bsa, found via openmw.cfg or `$MORROWIND_BSA`, in its own frame): space furniture, check that a placed thing clears its neighbours. Shape transforms inside the NIF are ignored, so **heights are unreliable** (a barrel reads z 0..67 but stands 38 below its origin): check clearances in plan (x, y) against every object whose origin is near the floor |
| `python3 tools/spots.py "Cell" --near X Y` | Safe spots to place an NPC: the cell's pathgrid points (open floor), nearest first. **Never place NPCs from other refs' coordinates**. Tamriel Rebuilt cells need `-p Morrowind.esm Tribunal.esm Bloodmoon.esm Tamriel_Data.esm TR_Mainland.esm` (default is vanilla only; TR interiors do have pathgrids) |
| `python3 tools/placecheck.py mod.json` | **Run after placing any NPC/creature.** Opens the game muted and hidden (testenv) in a throwaway profile (~5 s per NPC) and raycasts around each placed actor: clipping, boxed in a wall slot, floor, ceiling, drift, pathgrid line of sight. Exit 1 on FAIL. The mod must be enabled (or `--add`: load the plugin in the throwaway profile only, e.g. an add-on). Actors gated by their own script (disabled until a global or quest stage): `--set GLOBAL=N` / `--quest ID=STAGE` first |
| `python3 tools/compilecheck.py mod.json [--config DIR]` | Compile all scripts with the real engine. **It opens the game briefly: ask the user first.** The mod must be enabled in openmw.cfg, or pass `--config` with a profile's config folder that loads it (e.g. after a test run: `mods/<mod>/tests/.out/tests/config`; then it runs muted and hidden) |
| `python3 tools/play.py mod [--also MOD2] [--fresh] [--random-pc] [--race NAME] [--with X.esm] [--data DIR] [--kit FILE] [--menu] [--no-max-stats]` | **Open the game for the user to playtest a mod** (see below) |
| `python3 tools/playtest.py mod [--director DIR]` | Open the game in a throwaway profile (XWayland, 1600x900) that Claude can drive: stage scenes, click dialogue, screenshot. Use the `playtest` skill. **Ask first** |
| `python3 tools/xt.py key F12 \| click X Y \| move X Y \| win` | Send a key, click or pointer move (hover tooltips) to the OpenMW window (XTest via libXtst; the game must run under `SDL_VIDEODRIVER=x11`, which playtest.py does) |

## play.py in detail
A throwaway profile with only that mod (+ base masters and the masters it declares). MOD is a name in
`mods/` or an absolute path (e.g. a scratchpad copy of a release folder). It copies your settings and
key bindings, then `tools/play_settings.cfg` on top (your playtest graphics/sound, same format as
settings.cfg; edit it, don't hand-patch profiles).
- **Player boost** (from a profile-only player script that lasts through character creation): Speed
  300, Strength ≥ 200 and every other attribute and skill ≥ 100. `--no-max-stats` turns it off, for tests
  that depend on a stat.
- **Kit:** `mods/<mod>/test_script` runs as the startup console script (gold, gear, spells, `coc`...);
  `--kit FILE` replaces it. Console startup scripts only run on a skip-menu start, so `--menu` (load a save
  or make a character) gives no kit.
- `--also` adds another mod from `mods/` or an absolute path to a third-party mod with a
  `.omwscripts`/plugin, including a master (its `.esm` loads before every mod's plugins). `--data DIR`
  adds a plugin-less folder (loose scripts/assets). `--with X` adds a content file from your openmw.cfg
  (e.g. `--with Tamriel_Data.esm --with TR_Mainland.esm`).
- `--random-pc` gives the skip-menu character a random race, sex, head and hair (profile-only plugin
  overriding the `player` record); `--race NAME` picks the race.
- Saves and Lua storage persist between runs (`--fresh` wipes). The profile lives in
  `<MOD>/tests/.out/play`, so to playtest a release give it a scratchpad **copy** of `dist/<Name>/`,
  never the dist folder itself.
- It loads **every** plugin in the mod folder (add-ons included, plus their masters), except one whose
  master isn't in your openmw.cfg: that one is left out with its same-named `.omwscripts` and a warning.
- It returns at once: its exit is not the game closing.
- To start a playtest in a given state, pass a scratchpad helper folder with its own `.omwscripts` via
  `--also <abs path>` whose GLOBAL `onPlayerAdded` calls the mod's debug interface, and a `--kit` that
  `positioncell`s next to the NPC. **Tell the user what the helper fakes** before they play, or a faked
  state looks like a bug.

To create a new mod, use the `new-mod` skill. To drive the game yourself (visual checks, screenshots),
use the `playtest` skill. For a new interior, the `tile-cell` skill.
