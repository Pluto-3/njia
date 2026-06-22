-- Quick sanity check after full pipeline run
\echo '=== Road Edges ==='
SELECT road_type, COUNT(*) AS segments, ROUND(AVG(quality)::numeric, 3) AS avg_quality
FROM road_edges GROUP BY road_type ORDER BY avg_quality DESC;

\echo '=== pgRouting Topology ==='
SELECT COUNT(DISTINCT source) AS source_nodes, COUNT(DISTINCT target) AS target_nodes,
       COUNT(*) AS total_edges FROM road_edges WHERE source IS NOT NULL;

\echo '=== Checkpoints ==='
SELECT name, country_from, country_to, avg_wait_hours FROM checkpoints ORDER BY avg_wait_hours DESC;

\echo '=== Risk Zones ==='
SELECT name, risk_type, severity, cardinality(active_months) AS active_month_count
FROM risk_zones ORDER BY severity DESC;

\echo '=== Test Route (Dar → Dodoma, ~450km) ==='
WITH
  dar AS (SELECT source FROM road_edges
          ORDER BY geom <-> ST_SetSRID(ST_MakePoint(39.2083, -6.7924), 4326) LIMIT 1),
  dod AS (SELECT target FROM road_edges
          ORDER BY geom <-> ST_SetSRID(ST_MakePoint(35.7395, -6.1722), 4326) LIMIT 1)
SELECT SUM(r.length_m) / 1000 AS distance_km, COUNT(*) AS edge_count,
       ROUND(AVG(r.quality)::numeric, 3) AS avg_road_quality
FROM pgr_dijkstra(
    'SELECT id, source, target, cost, reverse_cost FROM road_edges',
    (SELECT source FROM dar),
    (SELECT target FROM dod),
    directed := false
) d
JOIN road_edges r ON r.id = d.edge
WHERE d.edge > 0;
