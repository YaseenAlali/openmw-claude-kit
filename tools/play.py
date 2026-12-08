#!/usr/bin/env python3
"""Open the game for the USER to playtest one mod, in a throwaway profile.

usage: play.py MOD [--also MOD2 ...] [--start CELL] [--with CONTENT ...] [--data DIR ...] [--kit FILE] [--fresh] [--menu]

- Content: only Morrowind/Tribunal/Bloodmoon.esm, the masters the mod's plugins declare (read from
  MOD/<plugin>.json headers, or from the plugin itself when it has no .json) and MOD's own .omwaddon/.esp/.omwscripts. Every other mod is left out,
  TR included; `--with Tamriel_Data.esm --with TR_Mainland.esm` adds content files back.
- Your settings.cfg and key bindings are copied in; saves go to the profile's own user-data, so
  your real saves and openmw.cfg are untouched.
- --also MOD2: load another workspace mod too (same rules; its test_script is not run). An absolute
  path works too, e.g. a third-party mod unpacked somewhere else.
- --data DIR: an extra data folder without plugins (loose scripts/assets, e.g. an add-on's handler files).
- --kit FILE: use FILE as the startup console script instead of MOD/test_script.
- Speed/Strength/stats: a profile-only player script keeps your base Speed at 300, Strength at 200
  or more (carry the kit) and every other attribute and skill at 100 or more (--no-max-stats: leave
  them), also through character creation, which resets attributes. The startup console script runs MOD/test_script (gold,
  gear, spells, `coc`...); the start cell is its first `coc`, else --start.
- The profile lives in MOD/tests/.out/play/. Its saves and Lua storage (global_storage.bin) are
  kept between runs, so cross-save mods can be tested over several runs; --fresh wipes them.
- --race NAME: --random-pc with that race (Breton, "Dark Elf"...; sex and look still random).
- --random-pc: a skip-menu start with a random playable race, sex, head and hair (a profile-only
  plugin overrides the vanilla `player` record), so characters from different runs look different.
- --menu: open the main menu instead of starting a new game: to load one of the profile's saves or
  to make a new character. The test_script kit isn't given then (console scripts only run on a
  skip-menu start).
"""
import argparse, json, random, re, shutil, subprocess, sys
from pathlib import Path
from tes3lib import OPENMW_CFG

ROOT = Path(__file__).resolve().parent.parent
MODS = ROOT / "mods"  # workspace mods live in mods/<mod>


def mod_path(m):
    """A workspace mod name (or mods/<mod>, or a path relative to the workspace), or an absolute path."""
    for p in (MODS / m, ROOT / m):
        if p.exists():
            return p.resolve()
    return (ROOT / m).resolve()
USER_CFG = OPENMW_CFG.parent  # $OPENMW_CFG, default ~/.config/openmw/openmw.cfg
DEV = ("skip-menu", "start", "script-run", "load-savegame", "user-data", "data-local", "config", "replace")
BASE = ("morrowind.esm", "tribunal.esm", "bloodmoon.esm")
PLUGIN_EXT = (".omwaddon", ".esp", ".esm", ".omwscripts")
SPEED = 300
STRENGTH = 200  # floor, so the kit is carryable
# profile-only player script: base Speed stays at SPEED, Strength at least STRENGTH (chargen's buildPlayer resets attributes)
STATS = 100  # floor for every other attribute and every skill (--no-max-stats turns it off)
# profile-only player script: base Speed stays at SPEED, Strength at least STRENGTH, the rest at least
# STATS (chargen's buildPlayer resets attributes, so it's re-checked every second)
def speed_lua(stats):
    return f"""local core = require('openmw.core')
local self = require('openmw.self')
local types = require('openmw.types')
local A, S = types.NPC.stats.attributes, types.NPC.stats.skills
local t = 0
local function floor(stat, v) if stat.base < v then stat.base = v end end
return {{ engineHandlers = {{ onUpdate = function(dt)
    t = t + dt
    if t < 1 then return end
    t = 0
    local s = A.speed(self)
    if s.base ~= {SPEED} then s.base = {SPEED} end
    floor(A.strength(self), {STRENGTH})
    if {stats} > 0 then
        for _, r in ipairs(core.stats.Attribute.records) do floor(A[r.id](self), {stats}) end
        for _, r in ipairs(core.stats.Skill.records) do floor(S[r.id](self), {stats}) end
    end
end }} }}
"""


def random_pc(out, want=None):
    # override the vanilla `player` NPC record (the skip-menu character) with a random look
    sys.path.insert(0, str(ROOT / "tools"))
    from tes3lib import cached_json, find_plugin, load_json, run_tes3conv
    path = find_plugin("Morrowind.esm")
    recs = load_json(cached_json(path))
    races = [r["id"] for r in recs if r.get("type") == "Race" and "PLAYABLE" in r["data"].get("flags", "")]
    if want:  # --race: that race (id or name, any case), random sex and look
        match = [r for r in races if r.lower() == want.lower().replace("_", " ")]
        if not match:
            sys.exit(f"--race {want}: not a playable race; one of: {', '.join(sorted(races))}")
        races = match
    race, female = random.choice(races), random.random() < 0.5
    def part(kind):
        return random.choice([r["id"] for r in recs if r.get("type") == "Bodypart" and r["race"] == race
                              and r["data"]["part"] == kind and r["data"]["bodypart_type"] == "Skin"
                              and not r["data"]["vampire"] and "NOT_PLAYABLE" not in r["data"]["flags"]
                              and ("FEMALE" in r["data"]["flags"]) == female])
    pc = dict(next(r for r in recs if r.get("type") == "Npc" and r["id"] == "player"))
    pc.update(race=race, head=part("Head"), hair=part("Hair"),
              npc_flags=("FEMALE | IS_BASE" if female else "IS_BASE"))
    hdr = {"type": "Header", "flags": "", "version": 1.3, "file_type": "Esp", "author": "", "description": "",
           "num_objects": 1, "masters": [["Morrowind.esm", path.stat().st_size]]}
    js = out.with_suffix(".json")
    js.write_text(json.dumps([hdr, pc]))
    run_tes3conv(js, out)
    return f"{'female' if female else 'male'} {race}"


def mod_files(mod):
    # plugins before scripts; add-ons (artisans_daedric) after the base plugin they master
    files = [f for f in mod.iterdir() if f.suffix.lower() in PLUGIN_EXT and not re.search(r"\.\d{3}\.", f.name)]
    return sorted(files, key=lambda f: (f.suffix.lower() == ".omwscripts", f.stem.lower() != mod.name.lower(), f.name))


def plugin_masters(f):
    """The masters one plugin declares: from its .json next to it, else its header."""
    j = f.with_suffix(".json")
    if j.exists():
        try:
            data = json.loads(j.read_text())
            if isinstance(data, list) and data and data[0].get("type") == "Header":
                return [m[0] for m in data[0].get("masters", [])]
        except (ValueError, UnicodeDecodeError, AttributeError):
            pass
    sys.path.insert(0, str(ROOT / "tools"))
    from tes3lib import cached_json, load_json
    return [m[0] for m in load_json(cached_json(f))[0].get("masters", [])]


def masters_of(mod):
    out = []
    for f in mod.glob("*.json"):
        try:
            data = json.loads(f.read_text())
        except (ValueError, UnicodeDecodeError):
            continue
        if isinstance(data, list) and data and isinstance(data[0], dict) and data[0].get("type") == "Header":
            out += [m[0] for m in data[0].get("masters", [])]
    # a plugin without its .json next to it (a release folder, a scratchpad copy): read its header
    plugins = [f for f in mod.iterdir() if f.suffix.lower() in (".omwaddon", ".esp", ".esm")
               and not f.with_suffix(".json").exists()]
    if plugins:
        sys.path.insert(0, str(ROOT / "tools"))
        from tes3lib import cached_json, load_json
        for f in plugins:
            out += [m[0] for m in load_json(cached_json(f))[0].get("masters", [])]
    return out


def overlay_settings(path, overlay):
    """Apply play_settings.cfg (the user's saved playtest settings) on top of a copied settings.cfg:
    replace each key in its section, or add it (and the section) if missing."""
    if not overlay.exists():
        return
    want, sec = {}, None
    for l in overlay.read_text().splitlines():
        if m := re.match(r"\s*\[(.+)\]\s*$", l):
            sec = m.group(1)
        elif (m := re.match(r"\s*([^#=][^=]*?)\s*=\s*(.*)$", l)) and sec:
            want.setdefault(sec, {})[m.group(1)] = m.group(2)
    lines = path.read_text().splitlines() if path.exists() else []
    out, sec, done = [], None, set()

    def flush(s):  # keys of section s not seen in the file go at its end
        for k, v in want.get(s, {}).items():
            if (s, k) not in done:
                out.append(f"{k} = {v}")
                done.add((s, k))
    for l in lines:
        if m := re.match(r"\s*\[(.+)\]\s*$", l):
            flush(sec)
            sec = m.group(1)
        elif (m := re.match(r"\s*([^#=][^=]*?)\s*=", l)) and sec in want and m.group(1) in want[sec]:
            l = f"{m.group(1)} = {want[sec][m.group(1)]}"
            done.add((sec, m.group(1)))
        out.append(l)
    flush(sec)
    for s in want:
        if any((s, k) not in done for k in want[s]):
            out += ["", f"[{s}]"]
            flush(s)
    path.write_text("\n".join(out) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mod")
    ap.add_argument("--also", action="append", default=[], help="another workspace mod to load")
    ap.add_argument("--start", default="Balmora, Eight Plates")
    ap.add_argument("--with", dest="extra", action="append", default=[], help="extra content file to keep")
    ap.add_argument("--fresh", action="store_true", help="wipe the profile's saves and Lua storage")
    ap.add_argument("--random-pc", action="store_true", help="random race/sex/head/hair for the new character")
    ap.add_argument("--race", help="with --random-pc (implied): this race, e.g. Breton or \"Dark Elf\"")
    ap.add_argument("--menu", action="store_true", help="main menu instead of a new game")
    ap.add_argument("--data", dest="extra_data", action="append", default=[],
                    help="extra data folder (assets/scripts only, e.g. a mod's add-on handlers)")
    ap.add_argument("--no-max-stats", action="store_true",
                    help="don't raise attributes and skills to 100 (for tests that depend on them)")
    ap.add_argument("--kit", help="startup console script instead of MOD/test_script")
    a = ap.parse_args()
    mod = mod_path(a.mod)
    mods = [mod] + [mod_path(m) for m in a.also]
    keep, own_of = set(BASE) | {x.lower() for x in a.extra}, {}
    for m in mods:
        if not m.is_dir():
            sys.exit(f"no mod folder {m}")
        own_of[m] = mod_files(m)
        if not own_of[m]:
            sys.exit(f"{m.name} has no plugin or .omwscripts")
        keep |= {x.lower() for x in masters_of(m)}
    owned = {f.name.lower() for fs in own_of.values() for f in fs}

    lines, content = [], []
    for src in (Path("/etc/openmw/openmw.cfg"), USER_CFG / "openmw.cfg"):
        if not src.exists():
            continue
        for l in src.read_text().splitlines():
            key = l.split("=", 1)[0].strip()
            if not l.strip() or l.lstrip().startswith("#") or key in DEV:
                continue
            if key == "content":
                name = l.split("=", 1)[1].strip()
                if name.lower() in keep and name.lower() not in owned:
                    content.append(l)
                continue
            # also a workspace folder named like a release copy (xx_mod/ vs a scratchpad XX_Mod/)
            # (never the game's own Data Files: an --also folder can be called "Data Files" too)
            d = Path(l.split("=", 1)[1].strip().strip('"'))
            if key == "data" and not (d / "Morrowind.esm").exists() and any(
                    str(d).rstrip("/").lower().endswith("/" + m.name.lower()) for m in mods):
                continue  # added below, once
            lines.append(l)
    missing = keep - {c.split("=", 1)[1].strip().lower() for c in content} - set(BASE) - owned
    if missing:
        print(f"warning: not found in openmw.cfg, so not loaded: {', '.join(sorted(missing))}")
        # a mod plugin whose master is missing (an add-on for a landmass you don't have) stops the game at load:
        # leave it out, with its same-named .omwscripts (repeat: it may be another plugin's master)
        available = {c.split("=", 1)[1].strip().lower() for c in content} | set(BASE) | owned
        while True:
            bad = {f for fs in own_of.values() for f in fs if f.suffix.lower() != ".omwscripts"
                   and any(x.lower() not in available for x in plugin_masters(f))}
            if not bad:
                break
            stems = {f.stem.lower() for f in bad}
            for m in own_of:
                own_of[m] = [f for f in own_of[m] if f not in bad
                             and not (f.suffix.lower() == ".omwscripts" and f.stem.lower() in stems)]
            available -= {f.name.lower() for f in bad}
            print(f"warning: its master is missing, so not loaded: {', '.join(sorted(f.name for f in bad))}")
    prof = mod / "tests" / ".out" / "play"
    cfg = prof / "config"
    if a.fresh:
        shutil.rmtree(prof, ignore_errors=True)
    cfg.mkdir(parents=True, exist_ok=True)
    helper = prof / "helper"
    (helper / "scripts" / "play_helper").mkdir(parents=True, exist_ok=True)
    (helper / "play_helper.omwscripts").write_text("PLAYER: scripts/play_helper/player.lua\n")
    (helper / "scripts" / "play_helper" / "player.lua").write_text(speed_lua(0 if a.no_max_stats else STATS))

    lines += [f'data="{m}"' for m in mods] + [f'data="{Path(d).resolve()}"' for d in a.extra_data] + [f'data="{helper}"']
    own, seen = [], set()  # one line per file name: OpenMW aborts on a content file listed twice
    for f in (f for m in mods for f in own_of[m]):  # (several mods may ship a same-named shared .omwscripts)
        if f.name.lower() not in seen:
            seen.add(f.name.lower())
            own.append(f)
    # an --also master (e.g. Cyr_Main.ESM) loads before the mods' plugins
    own.sort(key=lambda f: f.suffix.lower() != ".esm")
    lines += content + [f"content={f.name}" for f in own] + ["content=play_helper.omwscripts"]
    (helper / "play_pc.omwaddon").unlink(missing_ok=True)
    if a.random_pc or a.race:
        lines.append("content=play_pc.omwaddon")
        print("character: " + random_pc(helper / "play_pc.omwaddon", a.race))
    lines.append(f'user-data="{prof / "userdata"}"')
    (cfg / "openmw.cfg").write_text("\n".join(lines) + "\n")
    for name in ("settings.cfg", "input_v3.xml", "gamecontrollerdb.txt"):  # your graphics, controls, binds
        if (USER_CFG / name).exists():
            shutil.copy2(USER_CFG / name, cfg / name)
    overlay_settings(cfg / "settings.cfg", Path(__file__).with_name("play_settings.cfg"))

    script = []
    start = a.start
    ts = Path(a.kit).resolve() if a.kit else mod / "test_script"
    if ts.exists():
        body = ts.read_text().splitlines()
        script += body
        for l in body:
            m = re.match(r'\s*coc\s+"?([^"]+)"?\s*$', l, re.I)
            if m:
                start = m.group(1)
                break
    (prof / "startup").write_text("\n".join(script) + "\n")

    cmd = ["openmw", "--replace=config", "--config", str(cfg), "--script-run", str(prof / "startup")]
    cmd += ["--skip-menu=0"] if a.menu else ["--skip-menu", "--start", start]
    log = prof / "game.log"
    p = subprocess.Popen(cmd, stdout=open(log, "w"), stderr=subprocess.STDOUT, start_new_session=True)
    print(f"pid {p.pid}  start {'main menu' if a.menu else start}  log {log}")
    print("content: " + ", ".join([c.split("=", 1)[1] for c in content] + [f.name for f in own]))


if __name__ == "__main__":
    main()
