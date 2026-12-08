-- Test helper attached on demand (obj:addScript): global scripts can't write another actor's stats.
local self = require('openmw.self')
local types = require('openmw.types')

return {
    eventHandlers = {
        MT_Kill = function() types.Actor.stats.dynamic.health(self).current = 0 end,
    },
}
