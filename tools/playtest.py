#!/usr/bin/env python3
"""Open the game in a throwaway profile that Claude can drive (see .claude/skills/playtest/).

usage: playtest.py MOD [--director DIR] [--start CELL] [--keep-other-mods] [--size 1600x900]

- Profile: your openmw.cfg without the dev lines (skip-menu/start/script-run...), its own
  user-data (saves, screenshots), a WxH window and PNG screenshots. Your settings and saves are
  not touched. It lives in MOD/tests/.out/playtest/ (recreated each run).
- MOD is added to the profile when openmw.cfg does not load it.
- Other mods from this workspace are left out (their content files), so only MOD's topics show;
  --keep-other-mods keeps them. Masters and third-party mods (TR...) stay.
- --director DIR: a folder holding a scene director (`*.omwscripts` + `scripts/`), added as a data
  dir with its .omwscripts enabled. Template: .claude/skills/playtest/director/.
- Runs under XWayland (SDL_VIDEODRIVER=x11) so tools/xt.py can send keys and clicks.
Starts the game in the background and prints its pid, log file and screenshot folder.
"""
import argparse, os, subprocess, sys
from pathlib import Path
from tes3lib import OPENMW_CFG

ROOT = Path(__file__).resolve().parent.parent
MODS = ROOT / "mods"  # workspace mods live in mods/<mod>
DEV = ("skip-menu", "start", "script-run", "load-savegame", "user-data", "data-local", "config", "replace")
PLUGIN_EXT = (".omwaddon", ".esp", ".omwscripts")  # never .esm: masters always stay


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mod")
    ap.add_argument("--director")
    ap.add_argument("--start", default="Balmora, South Wall Cornerclub")
    ap.add_argument("--keep-other-mods", action="store_true")
    ap.add_argument("--size", default="1600x900")
    a = ap.parse_args()
    mod = next((p for p in (MODS / a.mod, ROOT / a.mod) if p.exists()), ROOT / a.mod).resolve()
    if not mod.is_dir():
        sys.exit(f"no mod folder {mod}")
    w, h = a.size.split("x")

    # content files that belong to the workspace's other mods
    others = set()
    if not a.keep_other_mods:
        for d in MODS.iterdir():
            if d.is_dir() and d != mod and not d.name.startswith("."):
                others |= {f.name.lower() for f in d.iterdir() if f.suffix.lower() in PLUGIN_EXT}

    lines = []
    for src in (Path("/etc/openmw/openmw.cfg"), OPENMW_CFG):
        if not src.exists():
            continue
        for l in src.read_text().splitlines():
            key = l.split("=", 1)[0].strip()
            if not l.strip() or l.lstrip().startswith("#") or key in DEV:
                continue
            if key == "content" and l.split("=", 1)[1].strip().lower() in others:
                continue
            lines.append(l)
    if not any(l.startswith("content=") and l[8:].lower().startswith(mod.name.lower()) for l in lines):
        # not in openmw.cfg yet: add it to this profile only (plugins before scripts)
        files = sorted((f for f in mod.iterdir() if f.suffix.lower() in PLUGIN_EXT and f.stem.lower() == mod.name.lower()),
                       key=lambda f: f.suffix.lower() == ".omwscripts")
        if not files:
            sys.exit(f"{mod.name} is not enabled in openmw.cfg and has no {mod.name}.omwaddon/.omwscripts")
        lines.append(f'data="{mod}"')
        lines += [f"content={f.name}" for f in files]
        print(f"note: {mod.name} is not in openmw.cfg; added to the playtest profile only")

    prof = mod / "tests" / ".out" / "playtest"
    subprocess.run(["rm", "-rf", str(prof)], check=True)
    (prof / "config").mkdir(parents=True)
    if a.director:
        ddir = Path(a.director).resolve()
        lines.append(f'data="{ddir}"')
        lines += [f"content={f.name}" for f in sorted(ddir.glob("*.omwscripts"))]
    lines.append(f'user-data="{prof / "userdata"}"')
    (prof / "config" / "openmw.cfg").write_text("\n".join(lines) + "\n")
    (prof / "config" / "settings.cfg").write_text(
        f"[Video]\nwindow mode = 2\nresolution x = {w}\nresolution y = {h}\nframerate limit = 60\n"
        "[General]\nscreenshot format = png\n"
        "[Sound]\nmaster volume = 0.0\nvoice volume = 0.0\nmusic volume = 0.0\n")  # always muted (user's rule)

    log = prof / "game.log"
    p = subprocess.Popen(["openmw", "--replace=config", "--config", str(prof / "config"), "--skip-menu",
                          "--start", a.start, "--no-grab"],
                         stdout=open(log, "w"), stderr=subprocess.STDOUT,
                         env=dict(os.environ, SDL_VIDEODRIVER="x11", ALSOFT_DRIVERS="null"), start_new_session=True)
    print(f"pid {p.pid}\nlog {log}\nscreenshots {prof / 'userdata' / 'screenshots'}")


if __name__ == "__main__":
    main()
