# njia

East African freight routing API. Given an origin, destination, truck class, and cargo type, it returns a route optimized for the realities of moving freight across Tanzania, Kenya, and Uganda — not just the shortest path.

## What it does

- Builds a road network from raw OSM data (Tanzania/Kenya/Uganda extracts), scored for road quality rather than treating every road as equal.
- Routes are annotated with:
  - **Borders** the route crosses, in order, with the expected wait, or null when it is not known
  - **Risk flags** — flood zones, poor road segments, seasonal closures — with severity levels
  - **Seasonal risk** for the requested departure date
  - **Fuel, driving time, border waits and total time**. Rest stops are not included
- Answers, warnings and errors about the route come in English or Kiswahili (`language`). API key errors and body validation messages are English only; the map page translates them.
- Tiered API key auth with daily request limits (free/paid).

## Example

```
POST /v1/route
Authorization: Bearer <api-key>

{
  "origin": "Dar es Salaam Port, Tanzania",
  "destination": "Kampala, Uganda",
  "truck_class": "semi",
  "cargo_type": "dry_goods",
  "departure_date": "2027-02-01",
  "alternatives": 1,
  "language": "en"
}
```

Places more than `MAX_SNAP_KM` (default 25 km) from the road network get a 422. The network covers Tanzania, Kenya and Uganda, so Rwanda and Zambia destinations are refused until their data is added.

Returns the place each name was read as, a main route, and up to `alternatives` other routes when the engine finds any. Each route has waypoints (road-quality-scored), distance, borders and estimates.

- **Place names** are looked up in `app/data/places.json` (cities and towns from OpenStreetMap) and the border post list, then in Nominatim, limited to the three countries. `lat, lng` also works. A region, lake or country is refused; a name that belongs to a much bigger place abroad is refused and named. When several towns share a name, or a town lies on both sides of a border, the answer says which one was used. Lookups are kept for a day and sent at most once a second per process, as Nominatim's usage policy asks.
- **Rain** gives a warning in `season.warning`. It does not change the time, because there is no data for it yet.
- **`cargo_type`** is accepted but not used yet, and the answer says so in `notices`.
- **`departure_date`** must be today (East Africa time) or up to a year ahead.

## Stack

FastAPI (async) + PostGIS/pgRouting for the road network, SQLAlchemy/asyncpg, Docker Compose for the DB. See `Makefile` for the full data pipeline (download → merge → filter → load → classify → topology → seed).

## Status

Core routing, checkpoints, risk annotation, and seasonal logic are built and verified against the live network. Path-finding currently runs on pgRouting, which works correctly but doesn't yet meet the project's own latency target at this scale — an OSRM-based migration is designed (see `njia-notes/osrm_migration_plan.md`) and in progress.

## Running locally

```bash
make db-up        # start PostGIS+pgRouting
make pipeline      # build the road network (download → ... → seed)
uvicorn app.main:app --reload
```

`GET /health` for a liveness check, `GET /docs` for the interactive API docs.

`GET /demo` opens a map page: enter two places and an API key (from `data/pipeline/create_api_key.py`) and it draws the route, coloured by road quality, with checkpoints, risks and estimates. Places outside the network show the API's "too far from the road network" message. The page never stores the key (your browser may offer to). The line joins the start of each road segment, so it is approximate near the destination. The map uses OpenStreetMap tiles, so the browser needs internet access.

## Tests

```bash
pip install -r requirements.txt
pytest
```

The tests fake the database and HTTP calls, so no running Postgres is needed.

## Updating an existing database

Run `make seed` before starting a version that adds columns or tables to the seed files. It reloads the border posts, risk zones and country outlines and leaves roads, API keys and usage alone. Each file is one transaction, so a failed load changes nothing.

Versions from before the country outlines fail on a border post with an unknown wait, so stop the old version, seed, then start the new one. To go back, check out the old version and run its `checkpoints.sql` and `risk_zones.sql` before starting it.

Town names and country outlines come from OpenStreetMap, © OpenStreetMap contributors, ODbL.
