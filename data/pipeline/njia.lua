-- osm2pgsql flex style for Njia road network
-- Outputs each way as INDIVIDUAL NODE-PAIR SEGMENTS so that
-- shared OSM nodes become shared endpoints — pgr_createTopology
-- then connects roads correctly at every intersection.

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

    local nodes = object.nodes
    for i = 1, #nodes - 1 do
        local n1 = nodes[i]
        local n2 = nodes[i + 1]

        if n1.location.valid and n2.location.valid then
            local lon1, lat1 = n1.location.lon, n1.location.lat
            local lon2, lat2 = n2.location.lon, n2.location.lat

            -- Skip degenerate zero-length segments
            if not (lon1 == lon2 and lat1 == lat2) then
                roads:insert({
                    osm_id     = object.id,
                    name       = object.tags.name,
                    name_sw    = object.tags['name:sw'],
                    highway    = hw,
                    surface    = object.tags.surface,
                    smoothness = object.tags.smoothness,
                    oneway     = object.tags.oneway,
                    geom       = string.format(
                        'LINESTRING(%.7f %.7f, %.7f %.7f)',
                        lon1, lat1, lon2, lat2
                    ),
                })
            end
        end
    end
end
