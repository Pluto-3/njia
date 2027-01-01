# njia — East African Predictive Routing Engine

FastAPI service that computes routes across a road network built from OSM data for Tanzania/Kenya/Uganda, annotated with road-quality scores, checkpoints, risk zones, and seasonal logic. Async throughout (SQLAlchemy asyncio + asyncpg).

## Status

S1-S3 done and verified live (health, geocoding, checkpoints/risk/season annotation). S4 (routing) is fast since 2026-12-23, see "Routing engines" below.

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
    routing.py         path-finding, engine switch and fallback
    places.py           place name to point: own town list, border posts, then Nominatim
    borders.py          which borders a route crosses
    messages.py         every customer sentence, English and Kiswahili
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

## Routing engines

`ROUTING_ENGINE` picks the path-finder. `osrm` answers in about 25 to 55 ms. `pgrouting` is the old path at about 8 to 9 s, and is also the automatic fallback when OSRM is down, slow or returns nonsense.

- `app/services/osrm.py` calls OSRM. `find_routes` in `app/services/routing.py` chooses the engine.
- `data/routing/osrm_truck.lua` is the truck profile. Its quality numbers must match `data/pipeline/04_classify.sql`, and its `RATE` must match `RATE` in `app/services/osrm.py`.
- `make osrm-build` thins the road points and builds the network (about 4 minutes, needs about 6 GB of free memory). `make osrm-up` starts the engine.
- Results, decisions and open items: `njia-notes/osrm_results.md`.

## Conventions

- Numbered pipeline scripts (`data/pipeline/0N_*.sql|.sh`) run in strict order — don't reorder or skip.
- Services return schema objects (`app/schemas/route.py`), not raw DB rows — annotation logic (quality/name lookup) belongs in the service layer, not the route handler.
- `places.py` and `get_risks()`/`get_season()`/`borders.py`/`fuel.py` are not the bottleneck — don't touch them as part of the routing migration.
- Verify against the live DB with `curl` + a real issued API key, not just `pytest` — this project's history has caught real bugs (OOM during pipeline steps, connectivity regressions) that only showed up at real scale, not in unit tests.
