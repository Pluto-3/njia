-- osm2pgsql flex style for Njia road network
-- Loads highway ways directly into road_edges with OSM tag attributes

local roads = osm2pgsql.define_way_table('osm_roads', {
    { column = 'osm_id',     type = 'bigint' },
    { column = 'name',       type = 'text' },
    { column = 'name_sw',    type = 'text' },
    { column = 'highway',    type = 'text' },
    { column = 'surface',    type = 'text' },
    { column = 'smoothness', type = 'text' },
    { column = 'oneway',     type = 'text' },
    { column = 'maxspeed',   type = 'text' },
    { column = 'geom',       type = 'linestring', projection = 4326 },
})

-- Highway types relevant to freight (ignore footways, cycleways, etc.)
local freight_highway_types = {
    motorway = true,
    trunk = true,
    primary = true,
    secondary = true,
    tertiary = true,
    unclassified = true,
    residential = true,
    track = true,
    road = true,
    service = true,
}

function osm2pgsql.process_way(object)
    local hw = object.tags.highway
    if not hw or not freight_highway_types[hw] then
        return
    end

    roads:insert({
        osm_id     = object.id,
        name       = object.tags.name,
        name_sw    = object.tags['name:sw'],
        highway    = hw,
        surface    = object.tags.surface,
        smoothness = object.tags.smoothness,
        oneway     = object.tags.oneway,
        maxspeed   = object.tags.maxspeed,
        geom       = object:as_linestring(),
    })
end
