#!/usr/bin/env bash
set -euo pipefail

PBF_DIR="${1:-data/raw}"
OUTPUT="$PBF_DIR/east-africa.osm.pbf"

echo "Merging country PBFs into $OUTPUT ..."

osmium merge \
    "$PBF_DIR/tanzania-latest.osm.pbf" \
    "$PBF_DIR/kenya-latest.osm.pbf" \
    "$PBF_DIR/uganda-latest.osm.pbf" \
    --output="$OUTPUT" \
    --overwrite

echo "Merged PBF: $OUTPUT ($(du -sh "$OUTPUT" | cut -f1))"
