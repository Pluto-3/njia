#!/usr/bin/env bash
set -euo pipefail

PBF="$1"
DB_URL="$2"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Use the highway-filtered PBF (128MB) — referenced nodes are included by osmium default
HIGHWAY_PBF="$(dirname "$PBF")/east-africa-highways.osm.pbf"

if [[ ! -f "$HIGHWAY_PBF" ]]; then
    echo "Highway PBF not found: $HIGHWAY_PBF"
    echo "Run 'make filter' first."
    exit 1
fi

echo "Loading $HIGHWAY_PBF into PostGIS via osm2pgsql (segment-split mode) ..."

osm2pgsql \
    --database "$DB_URL" \
    --output flex \
    --style "$SCRIPT_DIR/njia.lua" \
    --slim \
    --drop \
    --number-processes 4 \
    "$HIGHWAY_PBF"

echo "osm2pgsql load complete. osm_roads table populated with per-segment rows."
