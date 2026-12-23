# OSRM results, 2026-12-23

Branch `fast-routing`, not pushed.

## Speed, measured on the laptop

| Route | Old engine | OSRM | Distance old / new |
|---|---|---|---|
| Dar to Dodoma | 7.6 to 8.7 s | 25 ms | 450.8 / 450.9 km |
| Nairobi to Kampala | 9.4 s | 37 ms | 653.8 / 653.7 km |
| Dar to Kampala | not run | 56 ms | 1,472 km |

- 200 requests, 20 at a time, Dar to Kampala: all succeeded, median 53 ms, 95th percentile 83 ms (OSRM alone).
- Whole API request: 0.7 to 1.8 s, with one at 5.4 s. Nearly all of that is the outside place-name lookup (Nominatim). The 800 ms target is met by routing, not yet by the whole request.
- OSRM uses about 870 MB of memory while running.
- Fallback proved by stopping OSRM: the same request returned 450.21 km in 9.0 s, the known-good figure.

## Why OSRM and not Valhalla

Valhalla's advantage is truck limits per request. In 565,732 road ways across Tanzania, Kenya and Uganda, 36 have a weight limit and 71 a height limit. There is almost nothing for it to check, so it was downloaded but not built or timed. Look again if limits data appears.

## Decisions made while building

- Full network needed more than 7 GB to build. `06b_simplify.py` drops points that move a road less than 3 m and keeps every junction and tagged point: 20.5 million points to 8.5 million, total length 0.11% shorter. Build peak is then 3.3 GB. The thinning step itself uses about 4.2 GB.
- The build stops itself if the machine drops under 1.2 GB of free memory, and keeps the previous network if it fails.
- Unlike the old engine, OSRM respects one-way streets.
- Roads with no name now show their number (T1) if they have one.
- A place more than 50 km from any road is refused.
- One truck size is built in: 4.2 m high, 2.5 m wide, 17 m long, 30 t.

## Open

1. Place-name lookup is now the slow part. Proposed: cache answers, look up both places at once.
2. `get_risks` only looks at the first 50 points of a route, so risk zones further along are missed. Older bug, not touched.
3. Transit times look optimistic: 5.1 to 7.3 h for Dar to Dodoma in a semi. The formula in `fuel.py` ignores traffic, weighbridges and stops. Needs real trip times.
4. Rwanda and Zambia are not in the road data, although the README examples and the corridors need them.
5. `truck_class` still only changes fuel, not the route.
6. The map data is from June 2026.
