# Enabling a mod (openmw.cfg / launcher)

Mods are enabled in the user's `openmw.cfg`: `~/.config/openmw/openmw.cfg` on a native Linux install,
`~/.var/app/org.openmw.OpenMW/config/openmw/openmw.cfg` for the Flatpak, `Documents\My Games\OpenMW\openmw.cfg`
on Windows, `~/Library/Preferences/openmw/openmw.cfg` on macOS. The tools read `$OPENMW_CFG` if set, else
the Linux path. The relevant lines sit at the end of the file (example):

```
data="/path/to/Morrowind/Data Files"
data="/path/to/openmw-claude-kit/mods/xx_mod"   # one data= line per mod folder (quote paths)
content=Morrowind.esm                          # load order = line order; masters first
content=Tribunal.esm
content=Bloodmoon.esm
content=my_lua_mod.omwscripts                  # Lua mods: the .omwscripts file is a content= entry too
content=xx_mod.omwaddon                        # bare filename, found by searching the data= dirs
```

To add a mod:
1. Add a `data=` line for its folder.
2. Add a `content=` line for each `.omwaddon`, `.esp` or `.omwscripts` file, after its masters.

A `data=` folder without a matching `content=` line only provides assets (meshes, textures,
scripts); its plugin won't load.

Launcher caveats:
- The launcher (`openmw-launcher`) keeps its own copy of the mod list as profiles in
  `~/.config/openmw/launcher.cfg`. When it opens it reads `openmw.cfg`, and when you press Play
  or close it, it writes `openmw.cfg` back. **Don't edit `openmw.cfg` while the launcher is open.**
  Its save will overwrite your change.
- Hand-edited lines show up in the launcher's Data Files tab the next time it opens.
- Keep `fallback=` and `fallback-archive=` lines. They come from the installation wizard (game
  text and GMST fallbacks, BSA archives).

Dev and test flags you can put at the top of `openmw.cfg` (comment them out for normal play;
the throwaway profiles of `play.py`/`playtest.py` drop them):
- `skip-menu=1` + `start=<cell>`: boot straight into a cell, e.g. `start=Balmora, Council Club`
- `script-run=<file>`: runs console commands from a file at startup, e.g.
  a mod's `test_script` that sets speed, adds the topic, raises rank, then `coc`s.
  This is the quickest way to set up a test.
- The same options work as command-line switches: `openmw --skip-menu --start "Balmora" --script-run file`.
