-- Playtest director, player side: numpad 1-9 stage a scene (global.lua), numpad 0 restages the last
-- scene from the next side of the NPC (for NPCs that face a wall). Camera, gear and god mode helpers.
local core = require('openmw.core')
local self = require('openmw.self')
local input = require('openmw.input')
local camera = require('openmw.camera')
local types = require('openmw.types')

local KEYS = { [input.KEY.NP_0] = 0, [input.KEY.NP_1] = 1, [input.KEY.NP_2] = 2, [input.KEY.NP_3] = 3,
    [input.KEY.NP_4] = 4, [input.KEY.NP_5] = 5, [input.KEY.NP_6] = 6, [input.KEY.NP_7] = 7,
    [input.KEY.NP_8] = 8, [input.KEY.NP_9] = 9 }

return {
    engineHandlers = {
        onKeyPress = function(key)
            local n = KEYS[key.code]
            if n then core.sendGlobalEvent('PT_Stage', n) end
        end,
    },
    eventHandlers = {
        PT_GodMode = function()
            local hp = types.Actor.stats.dynamic.health(self)
            hp.base, hp.current = 100000, 100000
        end,
        -- 'first' | 'third'
        PT_Camera = function(mode)
            camera.setMode(mode == 'third' and camera.MODE.ThirdPerson or camera.MODE.FirstPerson)
        end,
        -- positive looks down
        PT_Pitch = function(v) camera.setPitch(v) end,
        -- { Shirt = 'id', CarriedRight = 'id', ... } (EQUIPMENT_SLOT names); items must be in the inventory
        PT_Equip = function(items)
            local eq = {}
            for slot, id in pairs(items) do
                local it = types.Actor.inventory(self):find(id)
                if it then eq[types.Actor.EQUIPMENT_SLOT[slot]] = it end
            end
            types.Actor.setEquipment(self, eq)
        end,
    },
}
