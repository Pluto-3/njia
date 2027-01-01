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
    avg_wait_hours  NUMERIC(4,1),  -- null when not known
    notes           TEXT,
    notes_sw        TEXT
);

-- Seasonal risk zones
CREATE TABLE IF NOT EXISTS risk_zones (
    id          SERIAL PRIMARY KEY,
    name        TEXT,
    name_sw     TEXT,
    risk_type   TEXT,  -- flood_zone, poor_road, weighbridge
    severity    TEXT,  -- low, moderate, high, critical
    active_months INT[],  -- e.g. {3,4,5} for Mar-May
    geom        GEOMETRY(Polygon, 4326)
);

-- API keys (hashed at rest — see data/pipeline/create_api_key.py for issuance)
CREATE TABLE IF NOT EXISTS api_keys (
    id          SERIAL PRIMARY KEY,
    key_hash    TEXT UNIQUE NOT NULL,
    tier        TEXT NOT NULL CHECK (tier IN ('free', 'paid')),
    active      BOOLEAN NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Per-request usage log — doubles as rate-limit counter and billing/analytics source
CREATE TABLE IF NOT EXISTS api_usage (
    id          BIGSERIAL PRIMARY KEY,
    api_key_id  INT NOT NULL REFERENCES api_keys(id),
    called_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_api_usage_key_date ON api_usage(api_key_id, called_at);

-- Tarmac-only vertex set, precomputed once (not per-request) so routing can
-- snap onto the fast tarmac backbone without scanning all of road_edges.
-- Populated by data/pipeline/06_tarmac_vertices.sql after topology is built.
CREATE TABLE IF NOT EXISTS tarmac_vertices (
    id       BIGINT PRIMARY KEY,
    the_geom GEOMETRY(Point, 4326)
);

CREATE INDEX IF NOT EXISTS idx_tarmac_vertices_geom ON tarmac_vertices USING GIST(the_geom);
