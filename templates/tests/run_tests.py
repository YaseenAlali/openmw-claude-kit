#!/usr/bin/env python3
"""Automated tests for one mod, run in the real engine. Copy this whole folder to mods/<mod>/tests/.

usage: run_tests.py [--only "test name"] [--timeout 300] [--verbose] [--data DIR] [--start CELL]

Builds a throwaway profile under tests/.out/ (your openmw.cfg minus its skip-menu/start/script-run
dev lines, plus the test scripts; separate user-data, so your saves and settings are untouched). The
mod (every .omwaddon/.esp/.omwscripts in mods/<mod>/) is added to that profile if your openmw.cfg
doesn't load it. Starts a new game in START and lets tests/scripts/modtest/global.lua play through the
mod. The game runs muted in a hidden window (tools/testenv.py; TEST_VISIBLE=1 shows it).
Exit code 0 when every test passes.

--data DIR: test another copy of the mod instead of mods/<mod>/, e.g. its release folder dist/<Name>.
"""
import argparse, re, shutil, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))  # <kit>/mods/<mod>/tests/
import testenv  # muted audio, hidden window
from tes3lib import OPENMW_CFG

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
NAME = MOD.name
OUT = HERE / ".out"
START = "Balmora, Eight Plates"  # a quiet interior; change per mod (or --start)
SYSTEM_CFG = Path("/etc/openmw/openmw.cfg")
DEV_KEYS = ("skip-menu", "start", "script-run", "load-savegame", "user-data", "data-local", "config", "replace")
PLUGIN_EXT = (".omwaddon", ".esp", ".esm", ".omwscripts")


def build_profile(only, data=None):
    prof = OUT / "tests"
    shutil.rmtree(prof, ignore_errors=True)
    (prof / "config").mkdir(parents=True, exist_ok=True)
    gen = prof / "gen" / "scripts" / "modtest"
    gen.mkdir(parents=True, exist_ok=True)
    mod_dir = Path(data).resolve() if data else MOD
    own = sorted(f.name for f in mod_dir.iterdir() if f.suffix.lower() in PLUGIN_EXT)
    if not own:
        sys.exit(f"no plugin or .omwscripts in {mod_dir}")
    plugins = ", ".join(f"[[{f}]]" for f in own if not f.lower().endswith(".omwscripts"))
    (gen / "config.lua").write_text(f"return {{ only = {f'[[{only}]]' if only else 'nil'}, plugins = {{ {plugins} }} }}\n")
    lines = []
    for src in (SYSTEM_CFG, OPENMW_CFG):  # system cfg supplies resources= and vfs-mw
        if src.exists():
            for l in src.read_text().splitlines():
                key = l.split("=", 1)[0].strip()
                if not l.strip() or l.lstrip().startswith("#") or key in DEV_KEYS:
                    continue
                if key == "data" and Path(l.split("=", 1)[1].strip().strip('"')).resolve() == MOD:
                    l = f'data="{mod_dir}"'  # the dev folder, or the --data copy in its place
                lines.append(l)
    loaded = {l.split("=", 1)[1].strip().lower() for l in lines if l.split("=", 1)[0].strip() == "content"}
    missing = [f for f in own if f.lower() not in loaded]
    if missing:
        lines += [f'data="{mod_dir}"'] + [f"content={f}" for f in sorted(missing, key=lambda f: f.endswith(".omwscripts"))]
    lines += [f'data="{HERE}"', f'data="{prof / "gen"}"', f'user-data="{prof / "userdata"}"',
              "content=modtest.omwscripts"]
    (prof / "config" / "openmw.cfg").write_text("\n".join(lines) + "\n")
    (prof / "config" / "settings.cfg").write_text(
        "[Video]\nwindow mode = 2\nresolution x = 800\nresolution y = 600\nframerate limit = 60\n" + testenv.SETTINGS)
    return prof


def run(only, timeout, verbose, data=None, start=START):
    prof = build_profile(only, data)
    cmd = ["openmw", "--replace=config", "--config", str(prof / "config"), "--skip-menu",
           "--start", start, "--no-grab"]
    passed, failed, done = 0, [], False
    t0 = time.time()
    proc = subprocess.Popen(testenv.wrap(cmd), env=testenv.env(), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    log = []
    try:
        for line in proc.stdout:
            log.append(line)
            if verbose:
                sys.stdout.write(line)
            m = re.search(r"TEST_(START|OK|FAILED)\t(\d+)\t([^\t\n]*)(?:\t(.*))?", line)
            if m:
                kind, _, name, err = m.groups()
                if kind == "START":
                    print(f"[ RUN      ] {name}", flush=True)
                elif kind == "OK":
                    passed += 1
                    print(f"[       OK ] {name}", flush=True)
                else:
                    failed.append(name)
                    print(f"[  FAILED  ] {name}\n             {err}", flush=True)
            n = re.search(r"NOTE\t(.*)", line)
            if n:
                print(f"             note: {n.group(1)}", flush=True)
            if "ALL_DONE" in line:
                done = True
            # Any Lua error from the mod's own scripts fails the run (UI code GLOBAL tests can't assert)
            if re.search(rf"(Lua error|\[E\]).*scripts/{re.escape(NAME)}/", line, re.I):
                failed.append("Lua error in the mod")
                print(f"[  FAILED  ] Lua error: {line.rstrip()}", flush=True)
            elif re.search(r"Lua error|\[E\]", line) and not verbose:
                print("  log: " + line.rstrip())
            if time.time() - t0 > timeout:
                print(f"[  FAILED  ] timeout after {timeout}s")
                proc.kill()
                break
    finally:
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
    (prof / "run.log").write_text("".join(log))
    if not done:
        print(f"[  FAILED  ] the run never finished; see {prof / 'run.log'}")
    print(f"[==========] {passed} passed, {len(failed)} failed ({time.time() - t0:.0f}s)  log: {prof / 'run.log'}")
    return done and not failed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="stop after the test with this name")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--data", help="mod folder to test instead of mods/<mod>/, e.g. dist/<Name>")
    ap.add_argument("--start", default=START, help=f"start cell (default {START!r})")
    a = ap.parse_args()
    sys.exit(0 if run(a.only, a.timeout, a.verbose, a.data, a.start) else 1)


if __name__ == "__main__":
    main()
