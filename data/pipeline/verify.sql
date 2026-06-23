-- Sanity check after full pipeline run
\echo '=== Ways Table ==='
SELECT road_type, COUNT(*) AS segments,
       ROUND(AVG(quality)::numeric, 3) AS avg_quality,
       ROUND((SUM(length_m)/1000)::numeric) AS total_km
FROM ways GROUP BY road_type ORDER BY avg_quality DESC;

\echo '=== Vertex Count ==='
SELECT COUNT(*) AS total_vertices FROM ways_vertices_pgr;

\echo '=== Largest Connected Components ==='
SELECT component, COUNT(*) AS node_count
FROM pgr_connectedComponents(
    'SELECT gid AS id, source, target, cost, reverse_cost FROM ways WHERE cost > 0'
) GROUP BY component ORDER BY node_count DESC LIMIT 3;

\echo '=== Checkpoints ==='
SELECT name, country_from, country_to, avg_wait_hours FROM checkpoints ORDER BY avg_wait_hours DESC;

\echo '=== Risk Zones ==='
SELECT name, risk_type, severity FROM risk_zones ORDER BY severity DESC;

\echo '=== Test Route: Dar es Salaam → Dodoma (~450km) ==='
WITH
  dar AS (
    SELECT v.id FROM ways_vertices_pgr v
    ORDER BY v.the_geom <-> ST_SetSRID(ST_MakePoint(39.2083, -6.7924), 4326) LIMIT 1
  ),
  dod AS (
    SELECT v.id FROM ways_vertices_pgr v
    ORDER BY v.the_geom <-> ST_SetSRID(ST_MakePoint(35.7395, -6.1722), 4326) LIMIT 1
  )
SELECT
    COUNT(*)                                    AS edge_count,
    ROUND((SUM(w.length_m)/1000)::numeric, 1)  AS distance_km,
    ROUND(AVG(w.quality)::numeric, 3)           AS avg_road_quality
FROM pgr_dijkstra(
    'SELECT gid AS id, source, target, cost, reverse_cost FROM ways WHERE cost > 0',
    (SELECT id FROM dar),
    (SELECT id FROM dod),
    directed := false
) d
JOIN ways w ON w.gid = d.edge
WHERE d.edge > 0;
