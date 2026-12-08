-- Automated tests for one mod. Run by tests/run_tests.py in a throwaway profile.
-- One continuous playthrough on a fresh character: each test builds on the previous one, so a
-- failure stops the run. Dialogue can't be clicked from Lua, so tests send the same events the mod's
-- player script forwards (with the pinned info ids), fix every dice roll through the mod's
-- I.<Mod>.force{} hook, and check state, gold, reputation and the mod's globals.
-- Output lines TEST_START / TEST_OK / TEST_FAILED / NOTE / ALL_DONE are parsed by the runner.
local core = require('openmw.core')
local world = require('openmw.world')
local types = require('openmw.types')
local I = require('openmw.interfaces')

local ok, cfg = pcall(require, 'scripts.modtest.config') -- written by run_tests.py (--only)
if not ok then cfg = {} end

local KILL = 'scripts/modtest/actor.lua'

-- Info ids pinned in the mod's TOML (copy them from <mod>.json). Lowercase, as DialogueResponse sends them.
local INFO = {
    -- intro = '1234567890123456789',
}

-- ---------------------------------------------------------------------------------------
-- tiny framework
local tests = {}
local function test(name, fn) tests[#tests + 1] = { name = name, fn = fn } end

local function frames(n) for _ = 1, (n or 1) do coroutine.yield() end end
local function fail(msg) error(msg, 0) end
local function expect(cond, msg) if not cond then fail(msg) end end
local function eq(a, b, what)
    expect(a == b, string.format('%s: expected %s, got %s', what, tostring(b), tostring(a)))
end
local function note(msg) print('NOTE\t' .. msg) end -- "what happens if..." observations, not checks

local function player() return world.players[1] end
local function G() return world.mwscript.getGlobalVariables(player()) end
local function gold() return types.Actor.inventory(player()):countOf('gold_001') end
local function giveGold(n) world.createObject('gold_001', n):moveInto(types.Actor.inventory(player())); frames(2) end

-- Find an NPC once and keep it: right after a teleport it's missing from getAll() for a frame.
local npcCache = {}
local function npc(id, cellName)
    if npcCache[id] and npcCache[id]:isValid() then return npcCache[id] end
    for _, a in ipairs(world.getCellByName(cellName):getAll(types.NPC)) do
        if a.recordId == id then npcCache[id] = a; return a end
    end
    fail('NPC ' .. id .. ' not found in ' .. cellName)
end

-- Where you arrive walking into an interior (the destination of a door leading into it)
local function entry(cellName)
    local cell = world.getCellByName(cellName)
    for _, d in ipairs(cell:getAll(types.Door)) do
        local dc = types.Door.isTeleport(d) and types.Door.destCell(d)
        if dc then
            for _, e in ipairs(dc:getAll(types.Door)) do
                local back = types.Door.isTeleport(e) and types.Door.destCell(e)
                if back and not back.isExterior and back.name == cellName then return types.Door.destPosition(e) end
            end
        end
    end
    fail('no door into ' .. cellName)
end

local function goTo(cellName)
    player():teleport(cellName, entry(cellName), { onGround = true })
    for _ = 1, 600 do
        frames(1)
        local c = player().cell
        if c and c.name == cellName then frames(30); return end
    end
    fail('teleport to ' .. cellName .. ' timed out')
end

local function killNow(a)
    if not a:hasScript(KILL) then a:addScript(KILL) end
    a:sendEvent('MT_Kill')
    for _ = 1, 300 do
        frames(1)
        if types.Actor.isDead(a) then return end
    end
    fail('actor did not die')
end

-- Send what the mod's player script would forward for a dialogue line (adapt the event name/fields).
-- local function respond(a, info)
--     core.sendGlobalEvent('XX_Response', { player = player(), actor = a, infoId = info }); frames(2)
-- end

-- ---------------------------------------------------------------------------------------
-- tests (examples: replace with the mod's own)

test('the plugin is loaded', function()
    -- e.g. a pinned info id exists:
    -- local infos = core.dialogue.topic.records['spare work'].infos
    -- local found = false
    -- for _, i in ipairs(infos) do if i.id == INFO.intro then found = true end end
    -- expect(found, 'pinned intro info missing: is the plugin loaded?')
    for _, f in ipairs(cfg.plugins or {}) do expect(core.contentFiles.has(f), f .. ' is not loaded') end
end)

test('gold arithmetic works', function()
    local before = gold()
    giveGold(100)
    eq(gold(), before + 100, 'gold after giving 100')
    note('starting gold was ' .. before)
end)

-- ---------------------------------------------------------------------------------------
local co
local startAt = nil

local function run()
    for i, t in ipairs(tests) do
        print(string.format('TEST_START\t%d\t%s', i, t.name))
        local okay, err = pcall(t.fn)
        if okay then
            print(string.format('TEST_OK\t%d\t%s', i, t.name))
        else
            print(string.format('TEST_FAILED\t%d\t%s\t%s', i, t.name, tostring(err)))
            break -- later tests build on this one
        end
        if cfg.only and t.name == cfg.only then break end
    end
    -- reset the mod's test hooks here, e.g. I.XxMod.force({})
    print('ALL_DONE')
    core.quit()
end

return {
    engineHandlers = {
        onPlayerAdded = function() startAt = startAt or 0 end,
        onUpdate = function()
            if not startAt then return end
            startAt = startAt + 1
            if startAt < 60 then return end -- let the new game settle
            co = co or coroutine.create(run)
            if coroutine.status(co) == 'suspended' then
                local okay, err = coroutine.resume(co)
                if not okay then
                    print('TEST_FAILED\t0\tharness\t' .. tostring(err))
                    print('ALL_DONE')
                    core.quit()
                end
            end
        end,
    },
}
