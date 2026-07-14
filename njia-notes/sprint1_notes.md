# Sprint 1 Notes — OSM Data Pipeline
**Completed:** 2026-06-23

## What we built
Full OSM → pgRouting pipeline for the EAC road network (TZ + KE + UG).

## Final numbers
| Metric | Value |
|---|---|
| Road segments (road_edges) | 19,903,477 |
| Unique routing vertices | 19,688,701 |
| Tarmac segments | 2,652,302 (149,070 km) |
| Murram segments | 17,018,699 (539,445 km) |
| Seasonal segments | 231,858 (9,653 km) |
| Largest connected component | 18,845,327 nodes |
| Test route Dar → Dodoma | 444.8 km, quality 0.994 |

## Architecture decisions

### osm2pgsql flex mode (njia.lua)
Loads OSM ways as full linestrings into `osm_roads`. Tried splitting at node level in Lua but `object.nodes[i]` returns integer IDs, not coordinate objects — can't get lat/lon in Lua.

### ST_DumpSegments in 04_classify.sql
Split each way into per-node-pair segments. This is the key insight: every segment endpoint is an exact OSM node coordinate (float8). Two ways sharing an OSM node produce segments with IDENTICAL endpoint coordinates, so pgRouting can connect them.

### pgr_createTopology — fast after ST_DumpSegments, slow before it
First attempt ran `pgr_createTopology` directly on the pre-split `ways` table with tolerance `0.00001` (fuzzy spatial snapping across the whole graph) — ~25 hours estimated, O(N²)-ish, killed at 173k/19.9M.

Fix wasn't to replace `pgr_createTopology`, it was to give it exact-match input: `04_classify.sql`'s `ST_DumpSegments` splits every way into per-node-pair segments whose endpoints are exact OSM node coordinates. `05_topology.sql` then calls `pgr_createTopology('road_edges', 0.000001, ...)` — tolerance tightened 10x since matches are now near-exact rather than fuzzy spatial lookups, so it completes in reasonable time instead of timing out. No manual vertex table or hash join — see the actual script, it's the plain pgRouting call.

### pgr_nodeNetwork — abandoned
Tried before ST_DumpSegments. CPU-bound, ran 25+ min on 52k tarmac edges only. Killed.

### osm2pgrouting — abandoned
Tried as an alternative. Only accepts OSM XML. Filtered 128MB PBF → 2.6GB XML → still OOM on conversion. Not worth it.

## Pipeline scripts (in order)
| Script | What it does |
|---|---|
| `02b_filter.sh` | osmium: filter full PBF to highway types, output 128MB PBF |
| `03_load.sh` | osm2pgsql flex: load filtered PBF → osm_roads |
| `04_classify.sql` | ST_DumpSegments + quality scoring → road_edges (19.9M rows) |
| `05_topology.sql` | pgr_createTopology on exact-match segments + cost assignment |
| `data/seed/checkpoints.sql` | 10 border crossings with avg wait times |
| `data/seed/risk_zones.sql` | 10 risk zones (flood, poor road, weighbridge) |
| `data/pipeline/verify.sql` | Connectivity report + Dar→Dodoma test route |

## Errors we hit and fixed
- Port conflict: local PG16 on 5432 → Docker mapped to 5433
- pgRouting missing from postgis/postgis image → Dockerfile.db installs postgresql-15-pgrouting
- Stale volume mid-init → docker compose down -v for clean start
- PBF committed to git → added data/raw/ to .gitignore
- ST_DumpSegments wrong syntax: `(seg.geom).geom` → INSERT 0 → fixed to `seg.geom` with alias `AS seg(path, geom)`

## Next: Sprint 2
FastAPI server wiring `POST /v1/route` to the live DB.
- Geocode origin/destination via Nominatim
- Snap to nearest vertex in road_edges_vertices_pgr
- Run pgr_dijkstra
- Return GeoJSON route + metadata
Stub already exists at `app/services/routing.py`.

## Sprint 3 status — checkpoints & seasonal risk layer
Data now covers all 3 pilot corridors (Dar→Kigali, Dar→Nairobi, Dar→Lusaka):
- 10 border checkpoints (added Tunduma/Nakonde — TZ↔Zambia, TANZAM Highway — was missing despite Dar→Lusaka being a named pilot corridor; also fixed the Kasumulu entry's notes, which incorrectly described it as a Zambia crossing when it's actually TZ↔Malawi).
- 10 risk zones (added Vigwaza + Mikese weighbridges to give the TZ side of TANZAM some weighbridge coverage — previously both seeded weighbridges were on Kenya's A109 near Nairobi). **Their coordinates are town-level approximations, not surveyed — verify against TANROADS before relying on them for production routing.**

Still open, deferred (not seed-data fixes, need real external sourcing):
- DR-07 (fuel station locations) — no table exists yet, no data source lined up.
- DR-04 (TMA seasonal calendar) — `get_season()` in `routing.py` is a hardcoded 3-month-bucket rule, not real Tanzania Meteorological Authority data. Fine as an MVP stand-in, just not literally "integrated" as the SRS phrases it.
