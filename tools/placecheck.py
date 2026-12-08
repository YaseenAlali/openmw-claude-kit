#!/usr/bin/env python3
"""Check, in the real engine, that every NPC/creature a mod places isn't clipping into geometry.

usage: placecheck.py mod.json [--timeout 120] [--verbose] [--add] [--plugin PATH ...]
                     [--set GLOBAL=N ...] [--quest ID=STAGE ...]

Targets: references in the mod's Cell records whose id is an Npc/Creature defined in the same
mod. The mod must be enabled in openmw.cfg, or pass --add to load its plugin in the throwaway
profile only (e.g. a TR add-on). Runs a throwaway profile under ~/.cache/openmw-modding/placecheck/
(your openmw.cfg minus its dev lines, separate user-data, so saves and settings are untouched), opens a small game
window for a few seconds per target, and quits by itself. Interior and exterior cells both work.
--set / --quest set mwscript globals and quest stages first, for actors whose own script keeps them
disabled until then (a disabled actor runs no local scripts, so its probe would time out).
--plugin PATH (repeatable, in load order) loads another plugin first, with its folder as a data dir
for meshes, e.g. a town overhaul and its masters (BCOM: OAAB_Data.esm, then the BCOM esp), to check
a mod's spots against what it builds there.

Per target, after the actor has had ~2 s to settle under physics:
  FAIL  wall/object inside the actor's body (< 30 units; 8 directions x 3 heights, rays both ways),
        boxed in (6+ of 8 directions blocked within 150 units at head height: a slot or recess
        in a wall mesh), no floor below, a ceiling at
        head height, or it fell / got pushed far from where it was put
  WARN  something touching it (30-40 units), 5 of 8 directions blocked, no clear line of sight to any nearby pathgrid point (may be
        unreachable), it moved a little, or stands > 30 units above the floor
Exit code 0 when nothing FAILs. Pick spots with tools/spots.py.
Several refs of one record (a herd, a pack) are each probed: the ref nearest the placement is taken.
Wanderers walk off and hostile creatures chase the player during the settle time, which reads as "pushed N
units": check those spots on a scratch copy of the plugin with wander distance 0 and fight 0.
"""
import argparse, json, re, shutil, subprocess, sys, time
from pathlib import Path
import math
import testenv  # muted audio, hidden window
from tes3lib import CACHE, OPENMW_CFG, cached_json, content_files, die, find_plugin, load_json

OUT = CACHE / "placecheck"
DEBUG = False
SYSTEM_CFG = Path("/etc/openmw/openmw.cfg")
DEV_KEYS = ("skip-menu", "start", "script-run", "load-savegame", "user-data", "data-local", "config", "replace")

GLOBAL_LUA = r'''
local core = require('openmw.core')
local world = require('openmw.world')
local types = require('openmw.types')
local util = require('openmw.util')
local TARGETS = require('scripts.placecheck.targets')

local i, phase, wait, current = 0, 'start', 0, nil
local function player() return world.players[1] end
local function out(...) print(table.concat({ ... }, '\t')) end

local function cellOf(t)
    if t.ext then return world.getExteriorCell(t.ext[1], t.ext[2]) end
    return world.getCellByName(t.cell)
end

-- several refs can share one record (a herd, a pack): take the one nearest this target's placement
local function find(t)
    local cell = cellOf(t)
    local placed = util.vector3(t.pos[1], t.pos[2], t.pos[3])
    local best, bestD = nil, math.huge
    for _, list in ipairs({ cell:getAll(types.NPC), cell:getAll(types.Creature) }) do
        for _, o in ipairs(list) do
            if o.recordId == t.id then
                local d = (o.position - placed):length()
                if d < bestD then best, bestD = o, d end
            end
        end
    end
    return best
end

-- --set / --quest: make actors whose own scripts keep them disabled until a global or quest
-- stage is reached show up (a disabled actor runs no local scripts, so the probe would time out)
local function setup()
    local p = player()
    local g = world.mwscript.getGlobalVariables(p)
    for k, v in pairs(TARGETS.globals or {}) do g[k] = v end
    for k, v in pairs(TARGETS.quests or {}) do types.Player.quests(p)[k].stage = v end
end

local function nextTarget()
    i = i + 1
    local t = TARGETS[i]
    if not t then
        out('PC_DONE')
        core.quit()
        return
    end
    current = t
    -- park the player 400 units above the target (re-teleported every frame so it never lands on
    -- the actor): the target's cell becomes active without anything touching the target
    player():teleport(cellOf(t), util.vector3(t.pos[1], t.pos[2], t.pos[3] + 400))
    phase, wait = 'load', 0
end

return {
    engineHandlers = {
        onUpdate = function(dt)
            if phase == 'start' then
                wait = wait + 1
                if wait == 1 then setup() end
                if wait > 30 then nextTarget() end
            elseif phase == 'load' then
                wait = wait + 1
                if wait < 20 then return end
                local o = find(current)
                if o and o.enabled then -- a gated actor may start disabled: wait for its script to enable it
                    o:addScript('scripts/placecheck/probe.lua', { pos = current.pos, id = current.id, cell = current.cell, grid = current.grid })
                    phase, wait = 'probe', 0
                elseif wait > 300 then
                    out('PC_FAIL', current.id, current.cell, o and 'stays disabled (gated by its script? see --set / --quest)'
                        or 'not found in the cell (placement not loaded?)')
                    nextTarget()
                end
            elseif phase == 'probe' then
                wait = wait + 1
                local t = current
                player():teleport(cellOf(t), util.vector3(t.pos[1], t.pos[2], t.pos[3] + 400))
                if wait > 900 then
                    local o = find(t)
                    out('PC_FAIL', t.id, t.cell, (o and not o.enabled)
                        and 'probe timed out: the actor is disabled (gated by its script? see --set / --quest)'
                        or 'probe timed out')
                    nextTarget()
                end
            end
        end,
    },
    eventHandlers = {
        PC_Result = function(r)
            for _, line in ipairs(r.lines) do out(line[1], current.id, current.cell, line[2]) end
            if #r.lines == 0 then out('PC_OK', current.id, current.cell, r.summary) end
            nextTarget()
        end,
    },
}
'''

# A forced greeting (an NPC near the target running ForceGreeting) opens Dialogue and pauses the game:
# local scripts then get dt = 0 and the probe never settles. Close any menu that opens.
PLAYER_LUA = r'''
local I = require('openmw.interfaces')
return { engineHandlers = { onFrame = function()
    if I.UI.getMode() then I.UI.setMode() end
end } }
'''

PROBE_LUA = r'''
local core = require('openmw.core')
local self = require('openmw.self')
local nearby = require('openmw.nearby')
local util = require('openmw.util')

local RADIUS = 40           -- rays reach this far: actor half-width (~29) + margin
local BODY = 30             -- a hit closer than this is inside the actor's body
local HEIGHTS = { 25, 70, 115 }
local HEAD = 140
local SETTLE = 2.0          -- seconds of physics before measuring
local DEBUG = require('scripts.placecheck.targets').debug
local t, init = 0, nil
local SOLID = nearby.COLLISION_TYPE.World + nearby.COLLISION_TYPE.Door + nearby.COLLISION_TYPE.HeightMap

local function ray(a, b)
    return nearby.castRay(a, b, { collisionType = SOLID, ignore = self.object })
end

local function name(r)
    return r.hitObject and r.hitObject.recordId or 'static geometry'
end

local function check()
    local lines = {}
    local p = self.position
    local placed = util.vector3(init.pos[1], init.pos[2], init.pos[3])
    local drift = util.vector2(p.x - placed.x, p.y - placed.y):length()
    if p.z < placed.z - 150 then
        table.insert(lines, { 'PC_FAIL', string.format('fell %.0f units below where it was placed', placed.z - p.z) })
    end
    if drift > 60 then
        table.insert(lines, { 'PC_FAIL', string.format('pushed %.0f units from its placement (spawned inside something?)', drift) })
    elseif drift > 15 then
        table.insert(lines, { 'PC_WARN', string.format('moved %.0f units after spawning', drift) })
    end

    local floor = ray(p + util.vector3(0, 0, 50), p - util.vector3(0, 0, 250))
    if not floor.hit then
        table.insert(lines, { 'PC_FAIL', 'no floor below' })
    elseif p.z - floor.hitPos.z > 30 then
        table.insert(lines, { 'PC_WARN', string.format('%.0f units above the floor', p.z - floor.hitPos.z) })
    end

    local up = ray(p + util.vector3(0, 0, 50), p + util.vector3(0, 0, HEAD))
    if up.hit then table.insert(lines, { 'PC_FAIL', 'ceiling/object at head height: ' .. name(up) }) end

    local hits = {}
    for _, h in ipairs(HEIGHTS) do
        local c = p + util.vector3(0, 0, h)
        for k = 0, 7 do
            local a = k * math.pi / 4
            local edge = c + util.vector3(math.cos(a), math.sin(a), 0) * RADIUS
            for _, r in ipairs({ ray(c, edge), ray(edge, c) }) do
                if r.hit then
                    local key = name(r)
                    local d = util.vector2(r.hitPos.x - p.x, r.hitPos.y - p.y):length()
                    if not hits[key] or d < hits[key] then hits[key] = d end
                end
            end
        end
    end
    -- boxed in: open space around the head, where counters and furniture don't count
    local head, blocked = p + util.vector3(0, 0, 115), 0
    for k = 0, 7 do
        local a = k * math.pi / 4
        if ray(head, head + util.vector3(math.cos(a), math.sin(a), 0) * 150).hit then blocked = blocked + 1 end
    end
    if blocked >= 6 then
        table.insert(lines, { 'PC_FAIL', string.format('boxed in: %d of 8 directions blocked within 150 units (inside a wall recess/slot?)', blocked) })
    elseif blocked == 5 then
        table.insert(lines, { 'PC_WARN', '5 of 8 directions blocked within 150 units' })
    end

    -- reachable: a clear line of sight to one of the nearby pathgrid points (walkable floor)
    if init.grid and #init.grid > 0 then
        local seen = false
        for _, g in ipairs(init.grid) do
            local gp = util.vector3(g[1], g[2], g[3] + 70)
            if not ray(p + util.vector3(0, 0, 70), gp).hit then seen = true break end
        end
        if not seen then
            table.insert(lines, { 'PC_WARN', 'no clear line of sight to the ' .. #init.grid .. ' nearest pathgrid points (unreachable?)' })
        end
    end

    for key, d in pairs(hits) do
        if d < BODY then
            table.insert(lines, { 'PC_FAIL', string.format('clips %s (%.0f units from centre, body ~%d)', key, d, BODY) })
        else
            table.insert(lines, { 'PC_WARN', string.format('touching %s (%.0f units from centre)', key, d) })
        end
    end
    if DEBUG then
        for _, h in ipairs(HEIGHTS) do
            local c = p + util.vector3(0, 0, h)
            for k = 0, 7 do
                local a = k * math.pi / 4
                local far = c + util.vector3(math.cos(a), math.sin(a), 0) * 250
                local r = ray(c, far)
                print(string.format('PC_DEBUG h=%d dir=%d hit=%s %s', h, k * 45,
                    r.hit and string.format('%.0f', (r.hitPos - c):length()) or '-', r.hit and name(r) or ''))
            end
        end
    end
    core.sendGlobalEvent('PC_Result', {
        lines = lines,
        summary = string.format('clear: radius %d, %d/8 blocked at head, floor %.0f below, drift %.0f', RADIUS,
            blocked, floor.hit and (p.z - floor.hitPos.z) or -1, drift),
    })
end

return {
    engineHandlers = {
        onInit = function(data) init = data end,
        onUpdate = function(dt)
            if not init then return end
            t = t + dt
            if t >= SETTLE then
                check()
                init = nil
            end
        end,
    },
}
'''


def targets(mod, plugins=()):
    recs = load_json(mod)
    own = {r["id"].lower() for r in recs if r.get("type") in ("Npc", "Creature")}
    out = []
    for r in recs:
        if r.get("type") != "Cell":
            continue
        interior = "IS_INTERIOR" in str(r["data"].get("flags", ""))
        ext = None if interior else r["data"]["grid"]
        label = r["name"] if interior else f'{r["name"] or r.get("region") or "exterior"} {ext[0]},{ext[1]}'
        for ref in r.get("references", []):
            rid = ref["id"].lower()
            if ref.get("deleted") or rid not in own:
                continue
            out.append({"cell": label, "ext": ext, "id": rid, "pos": ref["translation"]})
    # nearest pathgrid points per target (from the masters, then the mod itself)
    grids = {}

    def add_grids(rs):  # interiors by name; exteriors by grid, with the points moved to world coords
        for r in rs:
            if r.get("type") != "PathGrid":
                continue
            g = r["data"].get("grid", [0, 0])
            if g != [0, 0] or not r.get("cell") or r["cell"].endswith("Region"):
                grids[tuple(g)] = [[p["location"][0] + g[0] * 8192, p["location"][1] + g[1] * 8192, p["location"][2]]
                                   for p in r["points"]]
            else:
                grids[r["cell"].lower()] = [pt["location"] for pt in r["points"]]
    masters = next((r.get("masters", []) for r in recs if r.get("type") == "Header"), [])
    for name, _ in masters:
        p = find_plugin(name)
        if p:
            add_grids(load_json(cached_json(p)))
    for p in plugins:
        add_grids(load_json(cached_json(p)))
    add_grids(recs)
    for t in out:
        pts = grids.get(tuple(t["ext"]) if t["ext"] else t["cell"].lower(), [])
        t["grid"] = sorted(pts, key=lambda g: math.dist(g[:2], t["pos"][:2]))[:4]
    return out


SETUP = {"globals": {}, "quests": {}}


def lua_table(ts):
    rows = [f'  {{ cell = {json.dumps(t["cell"])}, id = {json.dumps(t["id"])}, '
            + (f'ext = {{ {t["ext"][0]}, {t["ext"][1]} }}, ' if t["ext"] else '')
            + f'pos = {{ {t["pos"][0]}, {t["pos"][1]}, {t["pos"][2]} }}, '
            f'grid = {{ {", ".join("{ %s, %s, %s }" % tuple(g) for g in t["grid"])} }} }},' for t in ts]
    setup = "".join(f"\n  {k} = {{ " + ", ".join(f"[{json.dumps(n)}] = {v}" for n, v in d.items()) + " },"
                    for k, d in SETUP.items())
    return "return {\n" + "\n".join(rows) + f"\n  debug = {'true' if DEBUG else 'false'},{setup}\n}}\n"


def build_profile(ts, add=None, plugins=()):
    shutil.rmtree(OUT, ignore_errors=True)
    gen = OUT / "gen" / "scripts" / "placecheck"
    gen.mkdir(parents=True)
    (gen / "global.lua").write_text(GLOBAL_LUA)
    (gen / "probe.lua").write_text(PROBE_LUA)
    (gen / "targets.lua").write_text(lua_table(ts))
    (OUT / "gen" / "placecheck.omwscripts").write_text(
        "GLOBAL: scripts/placecheck/global.lua\nCUSTOM: scripts/placecheck/probe.lua\nPLAYER: scripts/placecheck/player.lua\n")
    (gen / "player.lua").write_text(PLAYER_LUA)
    lines = []
    for src in (SYSTEM_CFG, OPENMW_CFG):
        if src.exists():
            for l in src.read_text().splitlines():
                key = l.split("=", 1)[0].strip()
                if l.strip() and not l.lstrip().startswith("#") and key not in DEV_KEYS:
                    lines.append(l)
    for p in plugins:  # extra plugins (and their folders' assets), after openmw.cfg's
        lines += [f'data="{p.parent.resolve()}"', f"content={p.name}"]
    if add:  # a plugin openmw.cfg doesn't load (its folder must be a data= dir): after everything else
        lines += [f'data="{add.parent.resolve()}"', f"content={add.name}"]
    lines += [f'data="{OUT / "gen"}"', f'user-data="{OUT / "userdata"}"', "content=placecheck.omwscripts"]
    (OUT / "config").mkdir()
    (OUT / "config" / "openmw.cfg").write_text("\n".join(lines) + "\n")
    (OUT / "config" / "settings.cfg").write_text(
        "[Video]\nwindow mode = 2\nresolution x = 800\nresolution y = 600\nframerate limit = 60\n" + testenv.SETTINGS)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mod", help="the mod's tes3conv JSON (e.g. mods/xx_mod/xx_mod.json)")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--debug", action="store_true", help="print every ray's hit (physics and rendering) out to 250 units")
    ap.add_argument("--add", action="store_true",
                    help="load the mod's plugin in the throwaway profile when openmw.cfg doesn't (e.g. an add-on)")
    ap.add_argument("--plugin", action="append", default=[], type=Path,
                    help="load this plugin (and its folder as a data dir) before the mod; repeatable, in load order")
    ap.add_argument("--set", action="append", default=[], metavar="GLOBAL=N",
                    help="set a mwscript global before probing (actors gated on it); repeatable")
    ap.add_argument("--quest", action="append", default=[], metavar="ID=STAGE",
                    help="set a quest stage before probing (actors gated on it); repeatable")
    a = ap.parse_args()
    for kv, key in [(x, "globals") for x in a.set] + [(x, "quests") for x in a.quest]:
        name, val = kv.split("=", 1)
        SETUP[key][name] = int(val)
    global DEBUG
    DEBUG = a.debug

    mod = Path(a.mod)
    plugin = mod.with_suffix(".omwaddon").name
    add = None
    if plugin.lower() not in (c.lower() for c in content_files()):
        if not a.add:
            die(f"{plugin} isn't enabled in {OPENMW_CFG}; enable it first (or pass --add)")
        add = mod.with_suffix(".omwaddon")
    ts = targets(mod, a.plugin)
    if not ts:
        die("the mod places no NPCs/creatures of its own")
    build_profile(ts, add, a.plugin)
    print(f"checking {len(ts)} placement(s) from {mod.name} ...")
    cmd = ["openmw", "--replace=config", "--config", str(OUT / "config"), "--skip-menu",
           "--start", "Seyda Neen" if ts[0]["ext"] else ts[0]["cell"], "--no-grab"]
    fails, warns, done, log = 0, 0, False, []
    t0 = time.time()
    proc = subprocess.Popen(testenv.wrap(cmd), env=testenv.env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    try:
        for line in proc.stdout:
            log.append(line)
            if a.verbose:
                sys.stdout.write(line)
            m = re.search(r"PC_(OK|WARN|FAIL)\t([^\t]*)\t([^\t]*)\t(.*)", line)
            if m:
                kind, rid, cell, msg = m.groups()
                fails += kind == "FAIL"
                warns += kind == "WARN"
                print(f"  {kind:4}  {rid} @ {cell}: {msg}", flush=True)
            if "PC_DEBUG" in line and not a.verbose:
                print("   " + line.split("PC_DEBUG", 1)[1].rstrip())
            if "PC_DONE" in line:
                done = True
            if re.search(r"Lua error|\[E\].*placecheck", line) and not a.verbose:
                print("  log: " + line.rstrip())
            if time.time() - t0 > a.timeout:
                print(f"  FAIL  timeout after {a.timeout}s")
                break
    finally:
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
    (OUT / "run.log").write_text("".join(log))
    if not done:
        fails += 1
        print(f"  FAIL  the run never finished; see {OUT / 'run.log'}")
    print(f"{fails} failed, {warns} warnings ({time.time() - t0:.0f}s)")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
