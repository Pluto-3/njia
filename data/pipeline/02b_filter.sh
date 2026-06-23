#!/usr/bin/env bash
set -euo pipefail

PBF_DIR="${1:-data/raw}"
INPUT="$PBF_DIR/east-africa.osm.pbf"
HIGHWAY_PBF="$PBF_DIR/east-africa-highways.osm.pbf"
HIGHWAY_OSM="$PBF_DIR/east-africa-highways.osm"

# Filter to freight-relevant roads only — residential/track/path excluded.
# This keeps intercity corridors (the only thing freight routing needs)
# and keeps the XML small enough for osm2pgrouting to process in RAM.
echo "Filtering freight-relevant highways from $INPUT ..."
osmium tags-filter "$INPUT" \
    "w/highway=motorway" \
    "w/highway=trunk" \
    "w/highway=primary" \
    "w/highway=secondary" \
    "w/highway=tertiary" \
    "w/highway=unclassified" \
    -o "$HIGHWAY_PBF" --overwrite
echo "Highway PBF: $HIGHWAY_PBF ($(du -sh "$HIGHWAY_PBF" | cut -f1))"

echo "Converting to OSM XML ..."
osmium cat "$HIGHWAY_PBF" -o "$HIGHWAY_OSM" --overwrite
echo "Highway OSM XML: $HIGHWAY_OSM ($(du -sh "$HIGHWAY_OSM" | cut -f1))"
