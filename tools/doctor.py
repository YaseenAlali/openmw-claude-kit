#!/usr/bin/env python3
"""Check that this machine is ready for the kit's tools. Run it first, and again when something odd happens.

usage: doctor.py

Checks (stdlib only): Python version, the OpenMW engine and its version, tes3conv, openmw.cfg and
its data= folders, the base masters, and the optional extras for hidden test runs and Claude-driven
playtests (Linux only). Exit code 0 when every required check passes.
"""
import ctypes.util, os, re, shutil, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tes3lib import DEFAULT_MASTERS, OPENMW_CFG, TES3CONV, CACHE, content_files, data_dirs, find_plugin

OLDEST = (0, 50)  # the oldest engine the docs cover
failed = False


def check(ok, what, fix="", required=True):
    global failed
    print(f"  {'ok  ' if ok else ('FAIL' if required else 'warn')}  {what}" + ("" if ok or not fix else f"\n        -> {fix}"))
    failed |= required and not ok


def main():
    print("Required")
    check(sys.version_info >= (3, 11), f"Python {sys.version.split()[0]} (3.11+ for tomllib)", "install Python 3.11 or newer")

    exe = shutil.which("openmw")
    version = None
    if exe:
        try:
            out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30).stdout
            m = re.search(r"OpenMW version (\d+)\.(\d+)(?:\.(\d+))?", out)
            version = m and tuple(int(x or 0) for x in m.groups())
        except (OSError, subprocess.TimeoutExpired):
            pass
    check(exe is not None, f"openmw on PATH ({exe or 'not found'})",
          "install OpenMW (https://openmw.org) and make `openmw` runnable; the Flatpak needs a wrapper script on PATH")
    if exe:
        v = ".".join(map(str, version)) if version else "unknown"
        check(bool(version) and version[:2] >= OLDEST, f"OpenMW version {v}",
              f"the docs cover {OLDEST[0]}.{OLDEST[1]}+; older engines lack much of the Lua API")
        if version and version[:2] > (0, 51):
            print("        note: the docs were written against 0.51; check docs/lua.md 'Versions' for anything newer")

    tc = shutil.which(TES3CONV) or (TES3CONV if Path(TES3CONV).is_file() else None)
    check(tc is not None, f"tes3conv ({tc or 'not found'})",
          "download it from https://github.com/Greatness7/tes3conv/releases, then put it on PATH or set TES3CONV=/path/to/tes3conv")

    check(OPENMW_CFG.exists(), f"openmw.cfg at {OPENMW_CFG}",
          "run the OpenMW launcher once, or set OPENMW_CFG=/path/to/openmw.cfg (Flatpak: ~/.var/app/org.openmw.OpenMW/config/openmw/openmw.cfg)")
    dirs = data_dirs()
    check(any(d.is_dir() for d in dirs), f"{len(dirs)} data= folder(s) in openmw.cfg",
          "point a data= line at Morrowind's 'Data Files' (the OpenMW install wizard does this)")
    loaded = {c.lower() for c in content_files()}
    for m in DEFAULT_MASTERS:
        found = find_plugin(m)
        check(found is not None, f"{m} found" + ("" if m.lower() in loaded else " (not in a content= line)"),
              "install Morrowind with Tribunal and Bloodmoon (GOTY/Steam/GOG) and point openmw.cfg at it",
              required=(m == "Morrowind.esm"))
    print(f"  info  cache: {CACHE} (masters are converted here on first use; `python3 tools/ids.py build` warms it)")

    print("Optional (Linux): hidden test runs and Claude-driven playtests")
    linux = sys.platform.startswith("linux")
    check(linux, f"platform {sys.platform}", "test runners still work elsewhere, but visibly; playtest.py/xt.py need X11", required=False)
    if linux:
        check(bool(shutil.which("gamescope")), "gamescope (hidden, muted test windows)",
              "install gamescope, or tests show a small game window", required=False)
        check(bool(ctypes.util.find_library("Xtst")), "libXtst (tools/xt.py input)", "install libXtst", required=False)
        check(bool(shutil.which("import") or shutil.which("magick")), "ImageMagick (window captures)",
              "install ImageMagick", required=False)
        check(bool(os.environ.get("DISPLAY")), "DISPLAY set (X11 or XWayland)", "playtests need an X display", required=False)

    print("\nAll required checks passed." if not failed else "\nFix the FAIL lines above, then run this again.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
