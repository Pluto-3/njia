# OSRM migration — replace pgRouting path-finding to hit the SRS's <800ms target

**Done 2026-12-23. See `osrm_results.md` for what was built and measured.**

## Context

`POST /v1/route` works correctly against the live DB (verified 2026-07-14) but takes ~9s per request against pgRouting, against the SRS's <800ms p95 NFR. Every safe query-level fix was tried and measured: bbox tightening (12s→8.7s), a straight-line corridor buffer (dead end — 1m27s and broke connectivity), tarmac-only filtering (6.6s), and hierarchical tarmac-backbone routing (shipped in `2c91e35`, ~9s in practice). All confirm a hard ~6-8s floor from `pgr_dijkstra`'s per-call graph-build at this scale, independent of edge count.

External research confirmed this isn't a tuning problem: pgRouting's own contraction-hierarchies function (`pgr_contractionHierarchies`) is explicitly experimental and not production-viable per its own docs (no tests, needs C/C++ review, not part of any official release). Dedicated routing engines solve exactly this problem — OSRM in particular gets single-digit-millisecond queries via a mature, production-hardened Contraction Hierarchies implementation, with Lua-scriptable cost profiles that can port njia's existing quality formula. Full findings: `s4_hardening_notes.md` in this folder.

**Goal:** move path-finding out of Postgres/pgRouting into OSRM, running as a sidecar service, while keeping PostGIS for what it already does well — checkpoints, risk zones, seasonal logic, and quality-score annotation.

## Design

### 1. OSRM as a Docker sidecar
Add an `osrm` service to `docker-compose.yml` alongside the existing `db` service. Reuse `data/raw/east-africa-highways.osm.pbf` (the already-filtered 128MB extract `02b_filter.sh` produced for `osm2pgsql` — no need to re-download/re-merge/re-filter).

Preprocessing pipeline (new `data/pipeline/07_osrm_build.sh`, mirrors the existing numbered-script convention):
```
osrm-extract -p /profiles/njia.lua east-africa-highways.osm.pbf
osrm-partition east-africa-highways.osrm   # MLD, not CH — see note below
osrm-customize east-africa-highways.osrm
```
Then `osrm-routed --algorithm mld east-africa-highways.osrm` serves the HTTP API on an internal Docker network port (e.g. `5001`), not exposed to the host.

**MLD vs CH, undecided, resolve with real numbers next session:** CH gives faster queries but slower rebuilds; MLD rebuilds faster (relevant since the SRS wants monthly data refreshes) at ~5x slower query time — likely still far under 800ms either way, but time both against the real extract before picking.

### 2. Custom Lua profile — port the existing quality formula
New OSRM profile file (name it `osrm_profile.lua` to avoid clashing with the existing `data/pipeline/njia.lua` used by osm2pgsql flex mode, which is a different, unrelated file). Start from OSRM's stock `car.lua`, replace the weight calculation with the same logic as `04_classify.sql`'s quality formula (highway class base score + surface adjustment + smoothness adjustment) so OSRM's chosen route reflects the same road-quality preference njia already computes, not just fastest-by-distance. Validate by spot-checking 2-3 known corridors (e.g. Dar→Dodoma) against the current pgRouting-based quality/distance output before trusting it.

### 3. `app/services/routing.py` — replace the path-finding core
- Delete `_run_dijkstra`, `_try_hierarchical_route`, and the bbox/padding logic entirely (all pgRouting-specific).
- New `_osrm_route(origin_lng, origin_lat, dest_lng, dest_lat) -> dict`: `httpx` GET to `http://osrm:5001/route/v1/driving/{o_lng},{o_lat};{d_lng},{d_lat}?geometries=geojson&steps=true` — same client pattern already used for `geocode()` in this file. Returns distance, duration, and the route geometry.
- Quality/name annotation: snap the returned geometry's points back to `road_edges` (e.g. `ST_DWithin` per sampled point, or a single spatial join against a buffered version of the route line) to populate `Waypoint.quality`/`name`/`name_sw` for the existing response schema — OSRM's own `steps` may already carry road names from OSM tags, worth checking whether that removes the need for a DB lookup for names specifically (quality still needs `road_edges`, since that's njia's own derived field, not an OSM tag).
- `_nearest_vertex` goes away — OSRM handles snapping internally.
- Keep `geocode()`, `get_risks()`, `get_season()`, and `app/services/checkpoints.py`/`fuel.py` untouched — none of them are the bottleneck.
- **Fallback:** if the OSRM call fails or times out, fall back to the hierarchical pgRouting path (`2c91e35`) — never remove a working path when adding a faster one, even though pgRouting becomes the "slow but correct" backup rather than the primary.

### 4. Ops
- `requirements.txt`: no new Python deps (still just `httpx`).
- `Makefile`: new `osrm-build` target wired into the `pipeline` chain (after `tarmac-vertices`), matching the existing convention.
- `.env.example`: add `OSRM_URL` alongside `DATABASE_URL`.

## Risks to resolve with real measurements, not assumptions
- **Preprocessing time/memory on this environment specifically**, given the OOM history with `pgr_createTopology` and the live crash during this session's testing — watch `docker stats`/`docker compose logs` during `osrm-extract`/`osrm-partition`/`osrm-customize`, same caution as every other heavy step.
- **Quality-profile correctness** — the ported Lua weight formula needs validation against known corridors before trusting OSRM's chosen route matches njia's intended quality preference, not just shortest/fastest.
- **Docker resource contention** running Postgres + OSRM simultaneously — check available memory before starting both (host had 14GB total, ~5GB free after the earlier crash, at time of writing).

## Verification (next session)
- Build the OSRM data, confirm no crash (watch memory/logs live, don't assume success from exit code alone).
- Query OSRM's HTTP API directly first (bypass the app entirely) for Dar→Dodoma, confirm distance is sane (~450km) and time it — this is the moment that proves or disproves the whole migration, do it before touching `routing.py`.
- Only then wire `routing.py`, restart the app, and repeat the same live end-to-end test used throughout the prior session (`curl` with a real issued key against the live DB) — compare distance/waypoints against the pgRouting baseline (450.21km, known-good) and confirm it's now sub-second.
- Re-run `pytest tests/` to confirm existing tests still pass.
- Force the fallback path (e.g. stop the OSRM container) and confirm `POST /v1/route` still returns a correct (slower) route via pgRouting rather than erroring — never actually forced-tested for the pgRouting fallback either; worth finally doing here.
