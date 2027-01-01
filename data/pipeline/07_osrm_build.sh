#!/usr/bin/env bash
set -euo pipefail

PBF_DIR="$(realpath "${1:-data/raw}")"
PROFILE_DIR="$(realpath "$(dirname "$0")/../routing")"
OUT="$PBF_DIR/osrm"
IMAGE="ghcr.io/project-osrm/osrm-backend:v6.0.0"
MEMORY="${OSRM_BUILD_MEMORY:-5g}"
MIN_FREE_MB="${OSRM_MIN_FREE_MB:-1200}"
NAME="njia-osrm-build"

BUILD="$PBF_DIR/osrm-build"
rm -rf "$BUILD"
mkdir -p "$BUILD"
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true; rm -rf "$BUILD"' EXIT
"${PYTHON:-.venv/bin/python}" "$(dirname "$0")/06b_simplify.py" "$PBF_DIR/east-africa-highways.osm.pbf" "$BUILD/east-africa.osm.pbf"

run() {
    local start=$SECONDS peak=0 used free
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    docker run -d --name "$NAME" --memory "$MEMORY" --memory-swap "$MEMORY" --cpus 7 --user "$(id -u):$(id -g)" \
        -v "$BUILD:/data" -v "$PROFILE_DIR:/profiles:ro" "$IMAGE" "$@" >/dev/null
    while [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" = true ]; do
        free=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
        if [ "$free" -lt "$MIN_FREE_MB" ]; then
            docker kill "$NAME" >/dev/null || true
            echo "$1 stopped: only ${free} MB of memory left on this machine" >&2
            exit 1
        fi
        used=$(( $(cat "/sys/fs/cgroup/system.slice/docker-$(docker inspect -f '{{.Id}}' "$NAME").scope/memory.current" 2>/dev/null || echo 0) / 1048576 ))
        [ "$used" -gt "$peak" ] && peak=$used
        sleep 1
    done
    if [ "$(docker inspect -f '{{.State.ExitCode}}' "$NAME")" != 0 ]; then
        docker logs --tail 5 "$NAME" >&2
        echo "$1 failed (out of memory: $(docker inspect -f '{{.State.OOMKilled}}' "$NAME"))" >&2
        exit 1
    fi
    echo "$1 done in $((SECONDS - start))s, peak ${peak} MB"
}

run osrm-extract -t 5 -p /profiles/osrm_truck.lua /data/east-africa.osm.pbf
run osrm-partition -t 7 /data/east-africa.osrm
run osrm-customize -t 7 /data/east-africa.osrm

rm -f "$BUILD/east-africa.osm.pbf"
rm -rf "$OUT"
mv "$BUILD" "$OUT"
echo "Road network ready in $OUT ($(du -sh "$OUT" | cut -f1))"
