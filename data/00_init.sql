-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgrouting;

-- Road network table (populated via osm2pgsql)
CREATE TABLE IF NOT EXISTS road_edges (
    id          BIGSERIAL PRIMARY KEY,
    osm_id      BIGINT,
    source      BIGINT,
    target      BIGINT,
    name        TEXT,
    name_sw     TEXT,
    road_type   TEXT,          -- tarmac, murram, seasonal, track
    quality     NUMERIC(3,2),  -- 0.0 to 1.0
    geom        GEOMETRY(LineString, 4326),
    length_m    FLOAT GENERATED ALWAYS AS (ST_Length(geom::geography)) STORED
);

-- Border checkpoints
CREATE TABLE IF NOT EXISTS checkpoints (
    id              SERIAL PRIMARY KEY,
    name            TEXT NOT NULL,
    name_sw         TEXT,
    country_from    CHAR(2),
    country_to      CHAR(2),
    location        GEOMETRY(Point, 4326),
    avg_wait_hours  NUMERIC(4,1),
    notes           TEXT
);

-- Seasonal risk zones
CREATE TABLE IF NOT EXISTS risk_zones (
    id          SERIAL PRIMARY KEY,
    name        TEXT,
    risk_type   TEXT,  -- flood_zone, poor_road, weighbridge
    severity    TEXT,  -- low, moderate, high, critical
    active_months INT[],  -- e.g. {3,4,5} for Mar-May
    geom        GEOMETRY(Polygon, 4326)
);
