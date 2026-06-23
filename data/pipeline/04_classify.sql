-- Add Njia quality scores to the ways table created by osm2pgrouting
-- ways table already has: gid, name, source, target, cost, reverse_cost, the_geom, length_m, class_id

-- Add our columns
ALTER TABLE ways
    ADD COLUMN IF NOT EXISTS quality    NUMERIC(3,2),
    ADD COLUMN IF NOT EXISTS road_type  TEXT,
    ADD COLUMN IF NOT EXISTS name_sw    TEXT;

-- Map osm2pgrouting class_id to quality score and road_type
-- class_ids match mapconfig.xml
UPDATE ways SET
    road_type = CASE class_id
        WHEN 101 THEN 'tarmac'
        WHEN 102 THEN 'tarmac'
        WHEN 103 THEN 'tarmac'
        WHEN 104 THEN 'tarmac'
        WHEN 105 THEN 'tarmac'
        WHEN 106 THEN 'murram'
        WHEN 107 THEN 'murram'
        WHEN 108 THEN 'murram'
        WHEN 109 THEN 'seasonal'
        WHEN 110 THEN 'murram'
        ELSE 'murram'
    END,
    quality = CASE class_id
        WHEN 101 THEN 1.00
        WHEN 102 THEN 0.95
        WHEN 103 THEN 0.85
        WHEN 104 THEN 0.75
        WHEN 105 THEN 0.60
        WHEN 106 THEN 0.45
        WHEN 107 THEN 0.40
        WHEN 108 THEN 0.35
        WHEN 109 THEN 0.20
        WHEN 110 THEN 0.40
        ELSE 0.35
    END;

-- Override cost with quality-weighted cost (length / quality = higher cost for bad roads)
UPDATE ways
SET
    cost         = length_m / GREATEST(quality, 0.01),
    reverse_cost = CASE WHEN reverse_cost < 0 THEN -1
                        ELSE length_m / GREATEST(quality, 0.01)
                   END;

ANALYZE ways;

SELECT road_type, COUNT(*) AS segments,
       ROUND(AVG(quality)::numeric, 3) AS avg_quality,
       ROUND((SUM(length_m)/1000)::numeric) AS total_km
FROM ways
GROUP BY road_type
ORDER BY avg_quality DESC;
