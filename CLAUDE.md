# njia — East African Predictive Routing Engine

FastAPI service that computes routes across a road network built from OSM data for Tanzania/Kenya/Uganda, annotated with road-quality scores, checkpoints, risk zones, and seasonal logic. Async throughout (SQLAlchemy asyncio + asyncpg).

## Status

S1-S3 done and verified live (health, geocoding, checkpoints/risk/season annotation). S4 (routing) is functionally correct but slow — see "Known issue" below, which is the current focus.

## Structure

```
app/
  main.py              FastAPI app, mounts /v1 router, /health
  api/                 route endpoints
  core/config.py       pydantic-settings, reads .env
  core/auth.py         API key auth (free/paid tier daily limits)
  db/session.py        async SQLAlchemy session
  schemas/route.py      RouteRequest/RouteOption/Waypoint/RiskFlag/SeasonInfo
  services/
    routing.py         path-finding — CURRENT MIGRATION TARGET, see below
    checkpoints.py      checkpoint annotation
    fuel.py              fuel-stop logic
data/
  pipeline/            numbered SQL/shell scripts, run in order via `make pipeline`
                        (download -> merge -> filter -> load -> classify -> topology
                        -> tarmac-vertices -> seed)
  raw/                  OSM extracts (east-africa-highways.osm.pbf, filtered, ~128MB)
tests/                 pytest, async (pytest-asyncio)
njia-notes/            planning docs — NOT code, read before touching related area
  osrm_migration_plan.md   full design for the current routing migration (read first)
  s4_hardening_notes.md    research backing the migration decision
  sprint1_notes.md
  Njia_MVP_SRS_v1.0.docx   original requirements doc (NFRs incl. <800ms p95 route latency)
```

Stack: FastAPI + PostGIS/pgRouting (via Docker Compose, `Dockerfile.db`) + asyncpg. `make db-up`/`make db-down` manage the DB container. `make pipeline` rebuilds the road network from scratch — slow, only needed after data changes.

## Known issue — routing is slow, migration planned but not executed

`POST /v1/route` (`app/services/routing.py`) works correctly against the live DB but takes **~9s per request** against the SRS's **<800ms p95** target. Root cause: `pgr_dijkstra`'s per-call graph build has a hard ~6-8s floor at this scale — confirmed not a tuning problem (every query-level fix was tried: bbox tightening, corridor buffering, tarmac-only filtering, hierarchical tarmac-backbone routing — all measured, none get under the floor).

**Full design already written, not yet built: `njia-notes/osrm_migration_plan.md`.** Short version: move path-finding out of pgRouting into an OSRM sidecar (Docker), port the existing road-quality Lua weight formula, keep Postgres for checkpoints/risk/season/quality-annotation, fall back to pgRouting if OSRM is unreachable. Known-good baseline to verify against: Dar→Dodoma, 450.21km via pgRouting.

Read that file in full before starting — it has the exact steps, file-level changes to `routing.py`, and a verification checklist.

## Conventions

- Numbered pipeline scripts (`data/pipeline/0N_*.sql|.sh`) run in strict order — don't reorder or skip.
- Services return schema objects (`app/schemas/route.py`), not raw DB rows — annotation logic (quality/name lookup) belongs in the service layer, not the route handler.
- `geocode()` and `get_risks()`/`get_season()`/`checkpoints.py`/`fuel.py` are not the bottleneck — don't touch them as part of the routing migration.
- Verify against the live DB with `curl` + a real issued API key, not just `pytest` — this project's history has caught real bugs (OOM during pipeline steps, connectivity regressions) that only showed up at real scale, not in unit tests.
