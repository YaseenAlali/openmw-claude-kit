-- Test helper on the player: things only the player's own script may do.
local self = require('openmw.self')
local types = require('openmw.types')
local I = require('openmw.interfaces')

return {
    eventHandlers = {
        -- keep the test character alive through fights
        MT_GodMode = function()
            local hp = types.Actor.stats.dynamic.health(self)
            hp.base = 100000
            hp.current = 100000
        end,
        -- close any window or dialogue a test opened (an open window pauses the game)
        MT_CloseUi = function() I.UI.setMode() end,
    },
}
