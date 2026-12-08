---
name: playtest
description: Drive the real OpenMW game yourself to see a mod working - stage scenes, press keys, click dialogue topics and choices, look at frames, take screenshots (e.g. for a Nexus release). Use when the user asks for screenshots, wants you to check something visually or in the dialogue UI, or to playtest a flow the automated event tests can't reach.
---

# Playtesting a mod from Claude Code

You run the game in a throwaway profile under XWayland, set up each scene with a Lua **director**,
send keys and clicks with `tools/xt.py`, and look at captures with the Read tool. Work from
the kit root. **Linux only** (X11/XWayland, libXtst, ImageMagick `import`/`magick`).

**Before you start:** ask the user (it opens a game window for a few minutes), and tell them
**not to touch the keyboard or mouse** while it's open: xt.py's input goes to whichever window has
focus. Never close the user's own game; only kill the pid playtest.py printed.

## 1. Write a director for the mod
Copy `.claude/skills/playtest/director/` to `mods/<mod>/tests/director/` and fill in `SCENES` in
`scripts/playtest_director/global.lua` (`SCENES[1]` is a working example):
- Set up state through the mod's own interface and test hooks (`I.<Mod>.state()`, `.force{}`, ...),
  plus faction rank/reputation, gold and so on.
- `talkTo(npc, {dist, yawOff, pitch})` stands you in front of the NPC, opens their dialogue after the
  teleport settles and turns them to face you on that frame. Defaults (130 units, yawOff -0.4,
  pitch 0.15) put the NPC above and right of the dialogue box.
- If the NPC's front faces a wall, set `turn = math.pi / 2` (or press numpad 0 in game to try the
  next side).
- For world shots: `standBy(npc, dist, yawOff)`, `PT_Camera 'third'`, then `after(fn)` or `ready()`.
- Every scene ends by printing `PT_READY <n>` to the log.
- Several small mods can share one director: one scene number per mod, the folder copied into each
  mod's `tests/director/`.

## 2. Launch
```
python3 tools/playtest.py <mod> --director mods/<mod>/tests/director [--start "Cell"]
```
It prints the pid, the log file and the screenshot folder. A mod that isn't in openmw.cfg yet is added to the profile only. Your other mods in `mods/` are left out,
so only this mod's topics show (`--keep-other-mods` loads them all, e.g. to hand-test several new
mods together). Wait ~20 s, then `python3 tools/xt.py win` should print the window.
playtest.py has no `--script-run`. For a hand-test setup (gold, speed, health), relaunch `openmw
--replace=config --config mods/<mod>/tests/.out/playtest/config --skip-menu --start "Cell" --script-run FILE`.

## 3. The loop
```
X="python3 tools/xt.py"; LOG=mods/<mod>/tests/.out/playtest/game.log
$X click 800 450                    # focus: click the GAME AREA once (the title bar doesn't focus it)
$X key KP_1; sleep 4                # stage scene 1
grep PT_READY $LOG | tail -1        # ready?
import -window $($X win | cut -d' ' -f1) -resize 50% cap.png   # look (Read cap.png)
$X click 1230 664                   # click a topic/choice: coordinates are the full-size capture's
$X move 263 722                     # hover without clicking (item tooltips)
$X key F12                          # engine screenshot -> profile/userdata/screenshots/
```
- Capture at full size (no `-resize`) when you need exact click coordinates; capture pixels equal
  click coordinates. The capture includes the window frame: the game area starts at (25, 62).
- Before F12, park the pointer on empty dialogue text (`click 700 820` in a dialogue) so no topic is
  highlighted.
- If the action moves on before F12 lands (combat), keep the `import` capture instead:
  `magick cap.png -crop 1600x900+25+62 +repage shot.png`.
- Lua changes without restarting: open the console and type `reloadlua`
  (`$X key grave; for c in r e l o a d l u a; do $X key $c; done; $X key Return; $X key grave`).
  Plugin (.omwaddon) changes need a restart.
- Escape closes dialogue. Goodbye is at about (1285, 889) at 1600x900.
- Close: `kill <pid>` (or `for p in $(pgrep -x openmw); do kill $p; done` only if the user's own
  game isn't running). Never `pkill -f` with a pattern: it matches its own shell and kills it.

## 4. Deliver
Copy the keepers to `mods/<mod>/dist/screenshots/NN_name.png` (not in the zip) and show them to the user
with the Read tool, one line each on what it shows.

## Gotchas
- **`reloadlua` resets the director's Lua state,** so a one-time setup (giving items) runs again. Guard it on the state it creates (e.g. check for the item before giving it).
- **The first focus click can come too early.** If `PT_STAGE` never shows in the log (or F12 saves
  nothing), click the game area again and resend the key.
- **Goodbye does nothing while a Choice is open.** Answer a choice first (or pick a "Later"-style
  one), then Goodbye. Otherwise the next scene runs under the still-open dialogue.
- **Timed HUD messages fade before F12 lands.** Wait for `PT_READY` in a loop, then `import`
  immediately and crop; don't F12 them.
- **State carries between scenes** (gold, rackets...): give the character what every scene needs
  once in the director's setup (e.g. 2000 gold for every scene that pays).
- A new game starts in **third person**; `talkTo` switches to first person.
- `camera.setPitch`: positive looks down. Pitch too low and the NPC's head hides behind the box.
- **Check the window size before shooting.** GNOME can tile the window (seen: 960x980 at x=940)
  in spite of the profile's 1600x900, and `XMoveResizeWindow` is ignored. If the first capture isn't
  1600x900 + frame, stop there. The engine also writes the tiled size back to the profile's
  `settings.cfg` when it quits. Borderless 1920x1080 (`window mode = 1`) fits the screen, but the UI
  comes out smaller. If you can't get a clean window size, ask the user to take the shots instead.
- In dialogue, Lua messages (`ui.showMessage`) show up **in the dialogue log**, which reads well
  in screenshots.
- Clicking the game area during gameplay swings your weapon: click to focus once, then use keys.
- Hostile spawns attack at once: the template gives the player god mode; take combat shots from the
  `import` capture (F12 tends to land on a stagger or a skill-up message).
- Dialogue pauses the game: NPCs won't turn, walk or finish animations until it closes.
- **Open a mod's window by clicking the real topic,** not by sending its event on the same frame as
  `activateBy`: the window then isn't stacked on the dialogue, and its Close drops you to gameplay.
- **Escape twice** (window, then dialogue) can open the main menu. Capture before typing into the
  console; `reloadlua` keystrokes once landed in the wrong place.
- **NPCs wander,** so the same scene frames differently each run. Cycle sides with numpad 0 and keep
  the first good capture; large `yawOff`/`pitch` changes pushed the NPC off-screen.
- **Combat shots:** hostiles charge at once and bystanders get in the way. Disable bystanders
  (`o.enabled = false`), delay your arrival until "taken" messages fade (`pending.n = 330`), and
  capture on the first `PT_READY`. Ledges over water put the camera underwater; prefer flat caves.
- **Park the pointer on empty wall** before a capture, or the name tooltip of whatever is under it shows.
- **Small debug calls in the mod's interface** (`I.XxMod.post()`...) stage state on the same
  frame; events arrive a frame later and race each other.
- **The user may be using the window.** If input you didn't send shows up (console commands you
  never typed), stop and ask before sending more keys.
- **A fresh character is named "player",** so `%PCName` prints "player" in screenshots.
- **NPC too low behind the box:** raise the pitch and move closer (`{ pitch = 0.3, dist = 110 }`). A
  negative pitch drops a short NPC out of the frame.
- **A `Cast` in a result script lands after the dialogue closes** (dialogue pauses the game). To show
  the effect, click Goodbye, wait ~5 s, then talk again.
- **Active-effect tooltips work during dialogue.** Hover the effect icons left of the minimap (about
  `1535 940` in the full-size capture) for `Effect / Spell: magnitude`: a good "it worked" shot.
- **Topic positions move on a second conversation:** the new greeting can hyperlink more topics,
  which pushes the mod's topic down. Take a full-size capture before every topic click.
- **Imperial Legion NPCs only say "You're out of uniform"** (and force Goodbye) unless the global
  `WearingLegionUni` is 1: set it in the scene (`world.mwscript.getGlobalVariables(player()).WearingLegionUni = 1`).
- **`PT_Equip({})` strips the character naked,** so a later conversation opens with "Cover yourself!". A scene
  that talks after one should re-dress first (equip `common_shirt_01`/`common_pants_01`/`common_shoes_01`).
- **List + card windows: capture every tab and a long entry before shooting.** Overlapping rows, clipped
  footers and unclickable rows pass every event test and only show in a capture; fix with
  `reloadlua` and restage.
- **Pick a plain fight partner for combat shots.** Some NPCs throw fire spells or carry poisoned blades; NPCs with shield spells wrap themselves in a bubble. Check the NPC's spells and inventory first.
