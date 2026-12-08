#!/usr/bin/env python3
"""Compile every mwscript and dialogue result script with the real engine, then quit.

usage: compilecheck.py [mod.json|mod.omwaddon ...] [--timeout 180] [--config DIR]

Launches `openmw --script-all --script-all-dialogue` with the current openmw.cfg (so the mod
must be enabled there; or --config DIR: another profile's config folder that loads it, e.g. the mod's
test profile `mods/<mod>/tests/.out/tests/config`, run muted and hidden), waits for the "compiled N of M dialogue scripts" log line, kills the
game, and reports compile errors (plus Lua/.omwscripts load errors). With plugin arguments, only errors that mention that plugin's
script ids / info ids / dialogue ids are shown (vanilla has a few failing scripts of its own).

NOTE: this opens a game window for a few seconds - ask the user before running it.
"""
import argparse, re, subprocess, sys, time
from pathlib import Path
from tes3lib import OPENMW_CFG, cached_json, content_files, load_json
import testenv

DONE = re.compile(r"compiled \d+ of \d+ dialogue scripts")


def plugin_ids(paths):
    ids = set()
    for p in paths:
        p = Path(p)
        recs = load_json(p if p.suffix.lower() == ".json" else cached_json(p))
        for r in recs:
            if r["type"] in ("Script", "DialogueInfo", "Dialogue") and r.get("id"):
                ids.add(r["id"].lower())
        ids.add(p.stem.lower())  # catches Lua/content errors that name the mod's files
    return ids


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plugins", nargs="*")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--config", help="config folder of a profile that loads the mod (run hidden and muted)")
    a = ap.parse_args()
    LOG = (Path(a.config) if a.config else OPENMW_CFG.parent) / "openmw.log"

    enabled = [] if a.config else [c.lower() for c in content_files()]
    for p in ([] if a.config else a.plugins):
        stem = Path(p).stem.lower()
        if not any(Path(c).stem == stem for c in enabled):
            print(f"warning: {Path(p).name} is not enabled in {OPENMW_CFG}; its scripts won't be compiled",
                  file=sys.stderr)

    start = time.time()
    cmd = ["openmw", "--script-all", "--script-all-dialogue", "--skip-menu=0"]
    if a.config:
        cmd = testenv.wrap(cmd[:1] + ["--replace=config", "--config", str(Path(a.config).resolve()), "--no-grab"] + cmd[1:])
    proc = subprocess.Popen(cmd, env=testenv.env() if a.config else None,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finished = False
    try:
        while time.time() - start < a.timeout:
            time.sleep(1)
            if proc.poll() is not None:
                break
            if LOG.exists() and LOG.stat().st_mtime >= start and DONE.search(LOG.read_text(errors="replace")):
                finished = True
                break
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()

    log = LOG.read_text(errors="replace").splitlines() if LOG.exists() else []
    if not finished:
        print(f"did not reach the end of script compilation (exit={proc.returncode}); last log lines:")
        print("\n".join(log[-15:]))
        sys.exit(2)

    for l in log:
        if re.search(r"compiled \d+ of \d+ (dialogue )?scripts", l):
            print(l.split("] ", 1)[-1])

    # group error lines with their following detail lines
    blocks, cur = [], None
    for l in log:
        body = l.split("] ", 1)[-1] if l.startswith("[") else l
        if l.startswith("[") and re.search(r"\b(E|W)\]|error|failed|warning", l, re.I):
            cur = [body]
            blocks.append(cur)
        elif not l.startswith("[") and cur is not None:
            cur.append(body)
        else:
            cur = None
    ids = plugin_ids(a.plugins) if a.plugins else None
    shown = 0
    for b in blocks:
        text = "\n".join(b)
        if not re.search(r"script|dialogue|test failed|compil|lua", text, re.I):
            continue
        if ids is not None and not any(i in text.lower() for i in ids):
            continue
        print("-" * 60 + "\n" + text)
        shown += 1
    scope = "for the given plugins" if ids is not None else "total"
    print(f"-- {shown} script problems {scope}")
    sys.exit(1 if shown else 0)


if __name__ == "__main__":
    main()
