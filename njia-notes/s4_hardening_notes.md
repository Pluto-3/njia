# S3/S4 Hardening Session — 2026-07-14

## What this covered
S3 data fixes, then wiring `POST /v1/route` to the real database for the first time and hardening it against what actually broke when it ran — not just static code review. Ended with an external research pass on why pgRouting can't hit the SRS's latency target and what the real fix looks like.

## Commits (in order)
- `ccef8a7` — S3: fixed Kasumulu's mislabeled notes (it's TZ-Malawi, not Zambia), added the missing Tunduma/Nakonde TZ-Zambia crossing (Dar-Lusaka is a named pilot corridor and had zero border coverage), added 2 Tanzania-side weighbridges.
- `bee9e72` — S4: fixed the `ways`/`road_edges` schema mismatch in `routing.py` (was querying tables from the abandoned osm2pgrouting attempt), built real API key auth (`api_keys`/`api_usage` tables, SHA-256 hashed keys, tiered rate limiting, usage logging) replacing the accept-anything stub.
- `c93e859` — S4: fixed two bugs only visible once the schema fix let queries actually reach Postgres — `pgr_dijkstra`'s untyped bind params (ambiguous overload) and a SQLAlchemy `text()` quirk that mishandles `::` casts. Also bounded the previously-unbounded `pgr_dijkstra` call (it had loaded all 19.9M edges every request and OOM-killed Postgres under test) and added error handling for geocode misses (the SRS's own example payload, "Dar es Salaam Port, Tanzania", doesn't resolve in Nominatim and was 500ing).
- `2c91e35` — S4 perf: hierarchical routing — precomputed `tarmac_vertices` table (only 13.4% of vertices touch tarmac) lets routing snap onto a fast tarmac-only backbone for the long-haul leg, with local legs for the last mile and a fallback to the full-bbox search if any leg fails.

## Bugs only found by actually running the API (not from reading the code)
Static review caught the schema mismatch. Everything below only showed up once the endpoint was actually invoked against the live 19.9M-row DB:
1. `pgr_dijkstra(unknown, unknown, ...)` — ambiguous function error, untyped bind params.
2. SQLAlchemy `text()` silently mangles a `::bigint` cast placed right after a bind param — swallows a colon, sends broken SQL. Fixed with `bindparam(type_=BigInteger)` instead of an inline cast.
3. Unbounded `edges_sql` in `pgr_dijkstra` — loaded all 19.9M rows every call, took ~40s, and **OOM-killed the Postgres container** when stress-tested directly.
4. Geocode miss → bare 500, and the SRS's own example request body triggers it.
5. `road_type = 'tarmac'` filter needed doubled quotes — it's nested inside `pgr_dijkstra`'s own single-quoted string argument, not the outer query.

## Performance investigation (all measured against the live DB, not estimated)
| Approach | Edges loaded | Time | Result |
|---|---|---|---|
| Unbounded (original bug) | 19.9M | ~40s | worked once, OOM-killed the DB under repeat testing |
| Bbox (25%/1° padding) — shipped in `c93e859` | ~1.5M | ~12s | correct |
| Bbox tighter (0.3° padding) | ~1.0M | ~8.7s | correct |
| Straight-line corridor buffer (20km) | 421k | **1m27s** | **dead end** — `ST_DWithin`/geography doesn't use the GIST index well, and it broke connectivity entirely (0 edges — real roads deviate >20km from the straight line) |
| Tarmac-only + bbox | 119k | 6.6s | correct, but confirms a ~6-8s floor regardless of edge count |
| Hierarchical (tarmac backbone + local legs) — shipped in `2c91e35` | varies | ~9s (mostly the tarmac long-haul leg + 2 geocode round-trips) | correct, verified it actually used the fast path |

**Conclusion: pgRouting has a hard floor around 6-8s for `pgr_dijkstra`'s per-call graph-build at this scale, no matter how the edge set is filtered.** The SRS's <800ms target cannot be hit by tuning queries — confirmed both empirically here and by external research (see below).

## External research findings
- pgRouting's own experimental CH implementation (`pgr_contractionHierarchies`) is **not production-viable** — the docs themselves say it's not officially part of any release, missing tests, needs C/C++ review.
- Dedicated routing engines (OSRM, GraphHopper, Valhalla) solve exactly this problem and are production-hardened. OSRM in particular: single-digit-millisecond queries via a mature C++ Contraction Hierarchies implementation, Lua-scriptable cost profiles (the existing `04_classify.sql` quality formula — highway class + surface + smoothness — could port into an OSRM profile), and realistic one-time preprocessing of 30-90 minutes for a region this size (not planet-scale).
- Full findings and sources: see the conversation this session, or the OSRM migration plan (`osrm_migration_plan.md` in this folder) written for the next session.

## Current state
- `POST /v1/route` works end-to-end against the real DB: valid key → 200 with a correct route, invalid/missing key → 401, bad place name → 422, ~9s per request.
- Not yet done: the hierarchical router's fallback path was reasoned through but never forced/tested against a real failing case. S6 (load testing, deploy, pilot onboarding) hasn't started.
- Real next step: migrate path-finding to OSRM. See `osrm_migration_plan.md`.
