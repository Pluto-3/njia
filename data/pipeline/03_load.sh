#!/usr/bin/env bash
set -euo pipefail

PBF="$1"
DB_URL="$2"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Parse connection params from URL: postgresql://user:pass@host:port/db
DB_USER=$(echo "$DB_URL" | sed 's|postgresql://||' | cut -d: -f1)
DB_PASS=$(echo "$DB_URL" | sed 's|postgresql://[^:]*:||' | cut -d@ -f1)
DB_HOST=$(echo "$DB_URL" | sed 's|.*@||' | cut -d: -f1)
DB_PORT=$(echo "$DB_URL" | sed 's|.*:||' | cut -d/ -f1)
DB_NAME=$(echo "$DB_URL" | sed 's|.*/||')

echo "Loading $PBF into PostGIS via osm2pgrouting ..."
echo "  DB: $DB_HOST:$DB_PORT/$DB_NAME"

PGPASSWORD="$DB_PASS" osm2pgrouting \
    --file "$PBF" \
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
