-- Precompute the tarmac-only vertex set for hierarchical routing.
-- Run once after 05_topology.sql (needs road_edges.source/target populated).
-- Only ~13.4% of vertices touch a tarmac edge — this table lets routing.py
-- snap origin/destination onto that fast backbone without a per-request scan.

TRUNCATE tarmac_vertices;

INSERT INTO tarmac_vertices (id, the_geom)
SELECT DISTINCT v.id, v.the_geom
FROM road_edges_vertices_pgr v
JOIN road_edges e ON v.id = e.source OR v.id = e.target
WHERE e.road_type = 'tarmac';

ANALYZE tarmac_vertices;

SELECT COUNT(*) AS tarmac_vertex_count FROM tarmac_vertices;
