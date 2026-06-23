-- osm2pgsql flex style for Njia road network
-- Loads freight-relevant highway ways as full linestrings.
-- Segment splitting at intersections is done in 04_classify.sql
-- via ST_DumpSegments(), which preserves exact OSM node coordinates.

local roads = osm2pgsql.define_way_table('osm_roads', {
    { column = 'osm_id',     type = 'bigint' },
    { column = 'name',       type = 'text' },
    { column = 'name_sw',    type = 'text' },
    { column = 'highway',    type = 'text' },
    { column = 'surface',    type = 'text' },
    { column = 'smoothness', type = 'text' },
    { column = 'oneway',     type = 'text' },
    { column = 'geom',       type = 'linestring', projection = 4326 },
})

local freight_highway_types = {
    motorway     = true,
    trunk        = true,
    primary      = true,
    secondary    = true,
    tertiary     = true,
    unclassified = true,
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
        geom       = object:as_linestring(),
    })
end
