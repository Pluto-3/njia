#!/usr/bin/env bash
set -euo pipefail

PBF="$1"
DB_URL="$2"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# osm2pgrouting requires OSM XML — use filtered highway XML
OSM_FILE="$(dirname "$PBF")/east-africa-highways.osm"
if [[ ! -f "$OSM_FILE" ]]; then
    echo "Highway OSM XML not found: $OSM_FILE"
    echo "Run 'make filter' first (step 02b)."
    exit 1
fi

# Parse connection params from URL: postgresql://user:pass@host:port/db
DB_USER=$(echo "$DB_URL" | sed 's|postgresql://||' | cut -d: -f1)
DB_PASS=$(echo "$DB_URL" | sed 's|postgresql://[^:]*:||' | cut -d@ -f1)
DB_HOST=$(echo "$DB_URL" | sed 's|.*@||' | cut -d: -f1)
DB_PORT=$(echo "$DB_URL" | sed 's|.*:||' | cut -d/ -f1)
DB_NAME=$(echo "$DB_URL" | sed 's|.*/||')

echo "Loading $OSM_FILE into PostGIS via osm2pgrouting ..."
echo "  DB: $DB_HOST:$DB_PORT/$DB_NAME"

PGPASSWORD="$DB_PASS" osm2pgrouting \
    --file "$OSM_FILE" \
    --conf "$SCRIPT_DIR/mapconfig.xml" \
    --host "$DB_HOST" \
    --port "$DB_PORT" \
    --dbname "$DB_NAME" \
    --username "$DB_USER" \
    --password "$DB_PASS" \
    --clean \
    --chunk 50000

echo "osm2pgrouting load complete."
echo "Tables created: ways, ways_vertices_pgr, configuration"
