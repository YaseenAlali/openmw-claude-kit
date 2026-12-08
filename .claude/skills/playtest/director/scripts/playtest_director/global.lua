-- Playtest director, global side. Edit SCENES for your mod; keep the helpers.
-- Numpad n (player.lua) -> PT_Stage n -> SCENES[n](). When a scene is ready it prints
-- `PT_READY <n>` to the log, which the playtest loop waits for before capturing or clicking.
local world = require('openmw.world')
local types = require('openmw.types')
local util = require('openmw.util')
local I = require('openmw.interfaces')

local function player() return world.players[1] end

-- First NPC with this record id in the named cell (works for unloaded cells)
local function findNpc(recordId, cellName)
    for _, a in ipairs(world.getCellByName(cellName):getAll(types.NPC)) do
        if a.recordId == recordId then return a end
    end
    error('no ' .. recordId .. ' in ' .. cellName)
end

-- Stand `dist` units from the NPC on side `turn` (0 = in front, pi/2 = their right...) facing them,
-- turned by `yawOff` so they sit off-center (negative: NPC to the right of the dialogue box).
-- Returns the rotation that makes the NPC face back at us.
local turn, last = 0, nil
local function standBy(npc, dist, yawOff)
    local np = npc.position
    local front = (npc.rotation * util.transform.rotateZ(turn)):apply(util.vector3(0, 1, 0))
    local pos = np + front * dist
    local d = np - pos
    player():teleport(npc.cell, pos, { rotation = util.transform.rotateZ(math.atan2(d.x, d.y) + (yawOff or 0)),
        onGround = true })
    local back = pos - np
    return util.transform.rotateZ(math.atan2(back.x, back.y))
end

-- Open dialogue with `npc` once the teleport has settled. The NPC is turned to face us on that same
-- frame: dialogue pauses the game, so they'd never turn on their own, and their AI undoes an earlier
-- rotation within a second.
local pending = nil
local function talkTo(npc, opts)
    opts = opts or {}
    player():sendEvent('PT_Camera', 'first')
    player():sendEvent('PT_Pitch', opts.pitch or 0.15)
    local rot = standBy(npc, opts.dist or 130, opts.yawOff or -0.4)
    pending = { npc = npc, rot = rot, n = 90 }
end

-- Run `fn` after the teleport settles, then report ready
local function after(fn) pending = { fn = fn, n = 90 } end

local function ready() print('PT_READY\t' .. tostring(last)) end

-- ---------------------------------------------------------------------------------------------
-- Scenes: replace with your mod's. Each one sets up state (through the mod's interface and test
-- hooks), places the player and either talks to someone or calls after()/ready().
local SCENES = {
    [1] = function()
        -- example: talk to Ra'Virr in Balmora
        talkTo(findNpc("ra'virr", "Balmora, Ra'Virr: Trader"))
    end,
}

local dressed = false
return {
    engineHandlers = {
        onUpdate = function()
            local p = player()
            if not p then return end
            if not dressed then
                dressed = true
                p:sendEvent('PT_GodMode')
                -- give the character a look for third-person shots, e.g.:
                -- local _ = world.createObject('extravagant_shirt_01', 1):moveInto(types.Actor.inventory(p))
                -- p:sendEvent('PT_Equip', { Shirt = 'extravagant_shirt_01' })
            end
            if pending then
                pending.n = pending.n - 1
                if pending.n <= 0 then
                    local job = pending
                    pending = nil
                    if job.npc then
                        job.npc:teleport(job.npc.cell, job.npc.position, { rotation = job.rot })
                        job.npc:activateBy(p)
                    end
                    if job.fn then job.fn() end
                    ready()
                end
            end
        end,
    },
    eventHandlers = {
        PT_Stage = function(n)
            if n == 0 then
                turn = turn + math.pi / 2 -- same scene, next side of the NPC
                n = last
            elseif n ~= last then
                turn = 0
            end
            last = n
            print('PT_STAGE\t' .. tostring(n))
            if n and SCENES[n] then SCENES[n]() end
        end,
    },
}
