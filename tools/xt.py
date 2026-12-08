#!/usr/bin/env python3
"""Send keys and clicks to the OpenMW window (XTest over ctypes; stdlib only).

The game must run under XWayland (SDL_VIDEODRIVER=x11), which tools/playtest.py does.
usage:
  xt.py key KEYSYM     press and release a key: F12, KP_1, Escape, Return, grave, a...
  xt.py click X Y      left click at X,Y relative to the OpenMW window. Coordinates are the same
                       as in `import -window $(xt.py win | cut -d' ' -f1) cap.png` captures
  xt.py move X Y       move the pointer there without clicking (hover for tooltips)
  xt.py win            print the OpenMW window id and its origin
Input goes to whichever window has focus: click the game area once first."""
import ctypes, ctypes.util, sys, time
X = ctypes.CDLL(ctypes.util.find_library('X11')); T = ctypes.CDLL(ctypes.util.find_library('Xtst'))
X.XOpenDisplay.restype = ctypes.c_void_p
X.XDefaultRootWindow.restype = ctypes.c_ulong
X.XStringToKeysym.restype = ctypes.c_ulong
X.XKeysymToKeycode.restype = ctypes.c_ubyte
d = X.XOpenDisplay(None)
if not d: sys.exit('no X display')
X.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
X.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
T.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
T.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
T.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
X.XFlush.argtypes = [ctypes.c_void_p]

def find(win, depth=0):
    """depth-first search for a window whose name contains OpenMW"""
    name = ctypes.c_char_p()
    X.XFetchName.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_char_p)]
    if X.XFetchName(d, win, ctypes.byref(name)) and name.value and b'OpenMW' in name.value:
        return win
    root_r, parent_r = ctypes.c_ulong(), ctypes.c_ulong()
    kids = ctypes.POINTER(ctypes.c_ulong)(); n = ctypes.c_uint()
    X.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
                             ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)), ctypes.POINTER(ctypes.c_uint)]
    if X.XQueryTree(d, win, ctypes.byref(root_r), ctypes.byref(parent_r), ctypes.byref(kids), ctypes.byref(n)):
        for i in range(n.value):
            w = find(kids[i], depth + 1)
            if w: return w
    return None

def origin(win):
    """window's top-left in root coordinates"""
    root = X.XDefaultRootWindow(d)
    x, y, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
    X.XTranslateCoordinates.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong)]
    X.XTranslateCoordinates(d, win, root, 0, 0, ctypes.byref(x), ctypes.byref(y), ctypes.byref(child))
    return x.value, y.value

cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if cmd == 'key':
    kc = X.XKeysymToKeycode(d, X.XStringToKeysym(sys.argv[2].encode()))
    T.XTestFakeKeyEvent(d, kc, 1, 0); X.XFlush(d); time.sleep(0.08)
    T.XTestFakeKeyEvent(d, kc, 0, 0); X.XFlush(d)
elif cmd in ('click', 'move'):
    w = find(X.XDefaultRootWindow(d))
    if not w: sys.exit('no OpenMW window')
    ox, oy = origin(w)
    T.XTestFakeMotionEvent(d, -1, ox + int(sys.argv[2]), oy + int(sys.argv[3]), 0); X.XFlush(d); time.sleep(0.15)
    if cmd == 'move': sys.exit(0)
    T.XTestFakeButtonEvent(d, 1, 1, 0); X.XFlush(d); time.sleep(0.08)
    T.XTestFakeButtonEvent(d, 1, 0, 0); X.XFlush(d)
elif cmd == 'win':
    w = find(X.XDefaultRootWindow(d))
    if not w: sys.exit('none')
    print(hex(w), *origin(w))
else:
    sys.exit(__doc__)
