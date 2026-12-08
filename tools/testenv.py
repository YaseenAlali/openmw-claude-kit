"""Quiet, hidden game windows for the automated test runners (stdlib only).

    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))  # <kit>/mods/<mod>/tests/run_tests.py
    import testenv
    settings_cfg.write_text(base_settings + testenv.SETTINGS)
    proc = subprocess.Popen(testenv.wrap(cmd), env=testenv.env(), ...)

- Audio is off: master volume 0 in settings.cfg, and OpenAL's null output device.
- The window never shows on the desktop: the game runs inside a headless gamescope (its own
  Xwayland that nothing displays), so it can't steal focus or flash in the dock. Falls back to a
  normal window when gamescope is missing, or when TEST_VISIBLE=1 is set.
"""
import os, shutil

SETTINGS = "[Sound]\nmaster volume = 0.0\nvoice volume = 0.0\nmusic volume = 0.0\n"


def hidden():
    return shutil.which("gamescope") and os.environ.get("TEST_VISIBLE") != "1"


def wrap(cmd, w=800, h=600):
    if not hidden():
        return cmd
    return ["gamescope", "--backend", "headless", "-w", str(w), "-h", str(h), "-W", str(w), "-H", str(h),
            "--"] + cmd


def env():
    e = dict(os.environ, ALSOFT_DRIVERS="null")
    if hidden():
        e["SDL_VIDEODRIVER"] = "x11"  # gamescope gives the child its own Xwayland DISPLAY
    return e
