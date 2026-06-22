#!/usr/bin/env bash
set -euo pipefail

PBF="$1"
DB_URL="$2"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Loading $PBF into PostGIS ..."

osm2pgsql \
    --database "$DB_URL" \
    --output flex \
    --style "$SCRIPT_DIR/njia.lua" \
    --slim \
    --drop \
    --number-processes 4 \
    "$PBF"

echo "OSM load complete. osm_roads table populated."
