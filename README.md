# openmw-claude-kit

Steering files and tools that let [Claude Code](https://claude.com/claude-code) make
[OpenMW](https://openmw.org) (Morrowind) mods end to end: dialogue, quests, NPCs, new interiors,
mwscript and Lua, tested in the real engine and packaged for release.

Open Claude Code in this folder and ask for a mod ("a publican in Balmora who pays for rat meat",
"a Lua settings page that…"). The `CLAUDE.md`, the docs and the skills tell Claude how to build
plugins from short TOML specs, which engine behaviours silently break mods, how to place NPCs
without clipping them into walls, how to test in a hidden game window, and how to hand you a
throwaway playtest profile with only the new mod loaded.

## What's inside

| Path | What |
|---|---|
| `CLAUDE.md` | The steering file Claude reads every session |
| `tools/` | Python 3.11+ tools, stdlib only: `build.py` (TOML spec → `.omwaddon`), `lint.py`, `ids.py`, `topic.py`, `spots.py`, `placecheck.py`, `tilecell.py`, `meshbounds.py`, `play.py`, `playtest.py`, `compilecheck.py`, `xt.py`, `doctor.py` |
| `docs/` | Reference learned from real mods and the engine source: dialogue, records, mwscript, Lua API + patterns, testing, and a catalogue of silent pitfalls |
| `.claude/skills/` | `new-mod`, `tile-cell` (interiors from an ASCII map), `playtest` (Claude drives the game and takes screenshots) |
| `templates/` | An in-engine test harness to copy into a mod, and a release readme skeleton |
| `mods/` | Your mods go here (ignored by this repo; make each its own git repo) |

## Requirements

- **OpenMW 0.50 or newer** (the docs were written against 0.51) and Morrowind with Tribunal and
  Bloodmoon, set up so the game runs (`openmw.cfg` with your `Data Files`).
- **Python 3.11+**.
- **[tes3conv](https://github.com/Greatness7/tes3conv/releases)** on your PATH, or `TES3CONV=/path/to/tes3conv`.
- Optional, Linux only: `gamescope` (test runs in a hidden, muted window), and libXtst + ImageMagick
  (for the `playtest` skill, where Claude drives the game itself). Without gamescope, tests still run
  but show a small window.

## Setup

```
git clone <this repo> openmw-claude-kit
cd openmw-claude-kit
python3 tools/doctor.py      # checks engine, tes3conv, openmw.cfg, masters
python3 tools/ids.py build   # converts and indexes the base masters once (~/.cache/openmw-modding)
claude                       # then ask for a mod
```

If your `openmw.cfg` isn't at `~/.config/openmw/openmw.cfg` (Flatpak, Windows, macOS), set
`OPENMW_CFG=/path/to/openmw.cfg`.

## How a mod gets made

1. Claude writes `mods/<mod>/<mod>.toml` (`docs/build-spec.md`; a full example is
   `docs/build-example.toml`) and builds it: `python3 tools/build.py mods/<mod>/<mod>.toml` generates
   info ids and links, lints for silent failures and verifies the tes3conv round trip.
2. NPCs are placed on pathgrid spots and checked in the engine (`placecheck.py`).
3. Lua mods get an automated playthrough test from `templates/tests/`.
4. You play it: `python3 tools/play.py <mod>` opens a throwaway profile with only that mod, a test
   kit (`mods/<mod>/test_script`) and a fast, strong character. Your saves and settings aren't touched.
5. Release: `mods/<mod>/dist/<Name>/` + zip, readme from `templates/release/readme.txt`.

Claude asks before opening a visible game window or editing your `openmw.cfg`.

## Platform notes

Built and used on Linux. The build/lint/lookup tools are plain Python and should work anywhere;
`play.py` and the test runners need `openmw` on PATH; `playtest.py`/`xt.py` (Claude clicking in the
game) need X11/XWayland. Reports and fixes for other platforms are welcome.

## Contributing

The most valuable contributions are new rows in `docs/pitfalls/*.md`: a silent failure, what happens,
and the fix, ideally with the engine source location that explains it.

## License

MIT (see `LICENSE`). Morrowind and its data belong to Bethesda Softworks; nothing from the game is
included here.
