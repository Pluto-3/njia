-- Populate road_edges from osm_roads using ST_DumpSegments.
-- ST_DumpSegments splits each way linestring into individual vertex-pair
-- segments. Each segment's endpoints are exact OSM node coordinates, so
-- ways sharing an OSM node produce segments with identical endpoint
-- coordinates — pgr_createTopology connects them without gaps.

TRUNCATE road_edges;

INSERT INTO road_edges (osm_id, name, name_sw, road_type, quality, geom)
SELECT
    r.osm_id,
    r.name,
    r.name_sw,

    -- Road type from highway class + surface tags
    CASE
        WHEN r.surface IN ('asphalt', 'paved', 'concrete')   THEN 'tarmac'
        WHEN r.surface IN ('gravel', 'compacted')             THEN 'murram'
        WHEN r.surface IN ('dirt', 'earth', 'mud', 'sand')   THEN 'seasonal'
        WHEN r.highway IN ('motorway', 'trunk', 'primary')   THEN 'tarmac'
        WHEN r.highway = 'secondary'                          THEN 'tarmac'
        WHEN r.highway = 'tertiary'                           THEN 'tarmac'
        ELSE 'murram'
    END AS road_type,

    -- Quality score from highway class + surface + smoothness
    GREATEST(0.0, LEAST(1.0,
        CASE r.highway
            WHEN 'motorway'      THEN 1.00
            WHEN 'trunk'         THEN 0.95
            WHEN 'primary'       THEN 0.85
            WHEN 'secondary'     THEN 0.75
            WHEN 'tertiary'      THEN 0.60
            WHEN 'unclassified'  THEN 0.45
            ELSE 0.35
        END
        + CASE r.surface
            WHEN 'asphalt'    THEN  0.10
            WHEN 'paved'      THEN  0.10
            WHEN 'concrete'   THEN  0.08
            WHEN 'gravel'     THEN  0.00
            WHEN 'compacted'  THEN -0.05
            WHEN 'dirt'       THEN -0.15
            WHEN 'earth'      THEN -0.15
            WHEN 'mud'        THEN -0.30
            WHEN 'sand'       THEN -0.20
            ELSE 0.00
        END
        + CASE r.smoothness
            WHEN 'excellent'       THEN  0.05
            WHEN 'good'            THEN  0.02
            WHEN 'intermediate'    THEN  0.00
            WHEN 'bad'             THEN -0.10
            WHEN 'very_bad'        THEN -0.20
            WHEN 'horrible'        THEN -0.30
            WHEN 'very_horrible'   THEN -0.40
            WHEN 'impassable'      THEN -1.00
            ELSE 0.00
        END
    )) AS quality,

    -- Split each way into individual vertex-pair segments
    seg.geom AS geom

FROM osm_roads r,
     LATERAL ST_DumpSegments(r.geom) AS seg(path, geom);

-- Mark zero-quality segments impassable
UPDATE road_edges SET road_type = 'impassable' WHERE quality = 0.0;

ANALYZE road_edges;

SELECT road_type, COUNT(*) AS segments,
       ROUND(AVG(quality)::numeric, 3) AS avg_quality,
       ROUND((SUM(length_m)/1000)::numeric) AS total_km
FROM road_edges
GROUP BY road_type
ORDER BY avg_quality DESC;
