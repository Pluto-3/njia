-- Populate road_edges from osm_roads with quality scores
-- Quality 0.0–1.0: higher = better road for freight

TRUNCATE road_edges;

INSERT INTO road_edges (osm_id, name, name_sw, road_type, quality, geom)
SELECT
    r.osm_id,
    r.name,
    r.name_sw,
    CASE
        WHEN r.highway IN ('motorway', 'trunk')             THEN 'tarmac'
        WHEN r.highway IN ('primary', 'secondary')          THEN 'tarmac'
        WHEN r.highway = 'tertiary'                         THEN 'tarmac'
        WHEN r.surface IN ('asphalt', 'paved', 'concrete')  THEN 'tarmac'
        WHEN r.surface IN ('gravel', 'compacted')           THEN 'murram'
        WHEN r.surface IN ('dirt', 'earth', 'mud', 'sand')  THEN 'seasonal'
        WHEN r.highway = 'track'                            THEN 'seasonal'
        ELSE 'murram'
    END AS road_type,

    -- Base quality from highway class
    GREATEST(0.0, LEAST(1.0,
        CASE r.highway
            WHEN 'motorway'      THEN 1.0
            WHEN 'trunk'         THEN 0.95
            WHEN 'primary'       THEN 0.85
            WHEN 'secondary'     THEN 0.75
            WHEN 'tertiary'      THEN 0.60
            WHEN 'unclassified'  THEN 0.45
            WHEN 'residential'   THEN 0.40
            WHEN 'service'       THEN 0.35
            WHEN 'track'         THEN 0.20
            ELSE 0.30
        END
        -- Surface modifier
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
        -- Smoothness modifier
        + CASE r.smoothness
            WHEN 'excellent'   THEN  0.05
            WHEN 'good'        THEN  0.02
            WHEN 'intermediate' THEN 0.00
            WHEN 'bad'         THEN -0.10
            WHEN 'very_bad'    THEN -0.20
            WHEN 'horrible'    THEN -0.30
            WHEN 'very_horrible' THEN -0.40
            WHEN 'impassable'  THEN -1.00
            ELSE 0.00
        END
    )) AS quality,

    r.geom

FROM osm_roads r;

-- Mark zero-quality roads as impassable type
UPDATE road_edges SET road_type = 'impassable' WHERE quality = 0.0;

ANALYZE road_edges;

SELECT road_type, COUNT(*), ROUND(AVG(quality)::numeric, 3) AS avg_quality
FROM road_edges
GROUP BY road_type
ORDER BY avg_quality DESC;
