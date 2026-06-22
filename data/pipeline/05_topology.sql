-- Build pgRouting topology on road_edges
-- Assigns source/target node IDs for A* / Dijkstra routing

-- Add vertex columns if not present (road_edges already has them from schema)
ALTER TABLE road_edges
    ALTER COLUMN source DROP NOT NULL,
    ALTER COLUMN target DROP NOT NULL;

-- Build topology: tolerance 0.00001 degrees (~1m at equator)
SELECT pgr_createTopology(
    'road_edges',
    0.00001,
    'geom',
    'id',
    'source',
    'target',
    clean := true
);

-- Analyse topology for dead ends, isolated islands
SELECT pgr_analyzeGraph('road_edges', 0.00001, 'geom', 'id', 'source', 'target');

-- Cost columns: inverse quality × length in metres
-- Lower quality = higher cost (routing avoids bad roads)
ALTER TABLE road_edges
    ADD COLUMN IF NOT EXISTS cost      FLOAT,
    ADD COLUMN IF NOT EXISTS reverse_cost FLOAT;

UPDATE road_edges
SET
    cost         = length_m / GREATEST(quality, 0.01),
    reverse_cost = length_m / GREATEST(quality, 0.01);

-- One-way support (stored during future osm tag processing)
-- reverse_cost = 1e9 for one-way roads would be set here

CREATE INDEX IF NOT EXISTS idx_road_edges_source ON road_edges(source);
CREATE INDEX IF NOT EXISTS idx_road_edges_target ON road_edges(target);
CREATE INDEX IF NOT EXISTS idx_road_edges_geom   ON road_edges USING GIST(geom);

ANALYZE road_edges;

SELECT COUNT(*) AS edges, MAX(source) AS max_vertex FROM road_edges;
