\echo '=== Road Segments ==='
SELECT road_type, COUNT(*) AS segments,
       ROUND(AVG(quality)::numeric, 3) AS avg_quality,
       ROUND((SUM(length_m)/1000)::numeric) AS total_km
FROM road_edges GROUP BY road_type ORDER BY avg_quality DESC;

\echo '=== Topology ==='
SELECT COUNT(DISTINCT source) AS source_nodes,
       COUNT(DISTINCT target) AS target_nodes,
       COUNT(*) AS total_edges
FROM road_edges WHERE source IS NOT NULL;

\echo '=== Largest Connected Components ==='
SELECT component, COUNT(*) AS node_count
FROM pgr_connectedComponents(
    'SELECT id, source, target, cost, reverse_cost FROM road_edges WHERE source IS NOT NULL AND cost IS NOT NULL'
) GROUP BY component ORDER BY node_count DESC LIMIT 5;

\echo '=== Checkpoints ==='
SELECT name, country_from, country_to, avg_wait_hours FROM checkpoints ORDER BY avg_wait_hours DESC;

\echo '=== Risk Zones ==='
SELECT name, risk_type, severity FROM risk_zones ORDER BY severity DESC;

\echo '=== Test Route: Dar es Salaam → Dodoma ==='
WITH
  dar AS (
    SELECT v.id FROM road_edges_vertices_pgr v
    ORDER BY v.the_geom <-> ST_SetSRID(ST_MakePoint(39.2083, -6.7924), 4326) LIMIT 1
  ),
  dod AS (
    SELECT v.id FROM road_edges_vertices_pgr v
    ORDER BY v.the_geom <-> ST_SetSRID(ST_MakePoint(35.7395, -6.1722), 4326) LIMIT 1
  )
SELECT
    COUNT(*)                                    AS edge_count,
    ROUND((SUM(r.length_m)/1000)::numeric, 1)  AS distance_km,
    ROUND(AVG(r.quality)::numeric, 3)           AS avg_road_quality
FROM pgr_dijkstra(
    'SELECT id, source, target, cost, reverse_cost FROM road_edges WHERE source IS NOT NULL AND cost IS NOT NULL',
    (SELECT id FROM dar),
    (SELECT id FROM dod),
    directed := false
) d
JOIN road_edges r ON r.id = d.edge
WHERE d.edge > 0;
