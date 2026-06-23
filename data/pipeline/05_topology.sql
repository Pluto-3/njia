-- osm2pgrouting already creates topology (ways_vertices_pgr).
-- This step adds spatial indexes and verifies connectivity.

CREATE INDEX IF NOT EXISTS idx_ways_source  ON ways(source);
CREATE INDEX IF NOT EXISTS idx_ways_target  ON ways(target);
CREATE INDEX IF NOT EXISTS idx_ways_geom    ON ways USING GIST(the_geom);
CREATE INDEX IF NOT EXISTS idx_ways_quality ON ways(quality);

ANALYZE ways;
ANALYZE ways_vertices_pgr;

-- Connectivity check: largest component
SELECT component, COUNT(*) AS node_count
FROM pgr_connectedComponents(
    'SELECT gid AS id, source, target, cost, reverse_cost FROM ways WHERE cost > 0'
)
GROUP BY component
ORDER BY node_count DESC
LIMIT 5;
