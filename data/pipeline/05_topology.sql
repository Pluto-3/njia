-- Build pgRouting topology on road_edges (now segment-level granularity)
-- Shared OSM node coordinates = shared endpoints = perfect connectivity

ALTER TABLE road_edges
    ALTER COLUMN source DROP NOT NULL,
    ALTER COLUMN target DROP NOT NULL;

SELECT pgr_createTopology(
    'road_edges',
    0.000001,
    'geom',
    'id',
    'source',
    'target',
    clean := true
);

-- Cost columns
ALTER TABLE road_edges
    ADD COLUMN IF NOT EXISTS cost         FLOAT,
    ADD COLUMN IF NOT EXISTS reverse_cost FLOAT;

UPDATE road_edges
SET
    cost         = length_m / GREATEST(quality, 0.01),
    reverse_cost = length_m / GREATEST(quality, 0.01);

CREATE INDEX IF NOT EXISTS idx_road_edges_source  ON road_edges(source);
CREATE INDEX IF NOT EXISTS idx_road_edges_target  ON road_edges(target);
CREATE INDEX IF NOT EXISTS idx_road_edges_geom    ON road_edges USING GIST(geom);

ANALYZE road_edges;

-- Connectivity report
SELECT component, COUNT(*) AS node_count
FROM pgr_connectedComponents(
    'SELECT id, source, target, cost, reverse_cost FROM road_edges WHERE source IS NOT NULL AND cost IS NOT NULL'
)
GROUP BY component ORDER BY node_count DESC LIMIT 5;
