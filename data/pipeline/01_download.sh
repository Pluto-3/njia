#!/usr/bin/env bash
set -euo pipefail

PBF_DIR="${1:-data/raw}"
BASE="https://download.geofabrik.de/africa"

declare -A COUNTRIES=(
    ["tanzania"]="tanzania-latest.osm.pbf"
    ["kenya"]="kenya-latest.osm.pbf"
    ["uganda"]="uganda-latest.osm.pbf"
)

mkdir -p "$PBF_DIR"

for country in "${!COUNTRIES[@]}"; do
    file="${COUNTRIES[$country]}"
    dest="$PBF_DIR/$file"
    url="$BASE/$file"

    if [[ -f "$dest" ]]; then
        echo "[$country] Already downloaded: $dest — skipping."
    else
        echo "[$country] Downloading $url ..."
        wget --progress=dot:giga -O "$dest" "$url"
        echo "[$country] Done: $dest"
    fi
done

echo "All PBF files ready in $PBF_DIR"
