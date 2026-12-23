import sys
import time
from array import array

import numpy as np
import osmium
import shapely
from osmium.osm import WAY, NODE

TOLERANCE_DEG = 3 / 111_320


def length_km(lon, lat, same_way):
    la = np.radians(lat)
    dx = np.diff(np.radians(lon)) * np.cos((la[1:] + la[:-1]) / 2)
    return float((np.hypot(dx, np.diff(la)) * 6371.0)[same_way].sum())


def main(source, target):
    start = time.time()
    refs, xs, ys, ends = array("q"), array("i"), array("i"), array("q")
    for way in osmium.FileProcessor(source, WAY | NODE).with_locations().with_filter(osmium.filter.EntityFilter(WAY)):
        for n in way.nodes:
            refs.append(n.ref)
            xs.append(n.x)
            ys.append(n.y)
        ends.append(len(refs))
    refs, xs, ys = np.frombuffer(refs, np.int64), np.frombuffer(xs, np.int32), np.frombuffer(ys, np.int32)
    ends = np.frombuffer(ends, np.int64)
    lon, lat = xs / 1e7, ys / 1e7
    print(f"read {len(ends)} ways, {len(refs)} points in {time.time() - start:.0f}s", flush=True)

    tagged = []
    for n in osmium.FileProcessor(source, NODE).with_filter(osmium.filter.EmptyTagFilter()):
        tagged.append((n.id, {t.k: t.v for t in n.tags}))
    tagged = dict(tagged)

    ids, inverse, uses = np.unique(refs, return_inverse=True, return_counts=True)
    way_of = np.repeat(np.arange(len(ends)), np.diff(ends, prepend=0))
    last = np.zeros(len(refs), bool)
    last[ends - 1] = True
    first = np.roll(last, 1)
    keep = first | last | (uses[inverse] > 1) | np.isin(refs, np.fromiter(tagged, np.int64, len(tagged)))

    starts = np.flatnonzero(keep & ~last)
    stops = np.flatnonzero(keep & ~first)
    long = stops - starts > 1
    starts, stops = starts[long], stops[long]
    sizes = stops - starts + 1
    piece = np.repeat(np.arange(len(starts)), sizes)
    offset = np.arange(sizes.sum()) - np.repeat(np.cumsum(sizes) - sizes, sizes)
    index = starts[piece] + offset
    lines = shapely.linestrings(np.column_stack([lon[index], lat[index]]), indices=piece)
    thin = shapely.simplify(lines, TOLERANCE_DEG, preserve_topology=False)
    coords, owner = shapely.get_coordinates(thin, return_index=True)

    def key(p, x, y):
        out = np.empty(len(p), dtype=[("p", np.int64), ("x", np.int32), ("y", np.int32)])
        out["p"], out["x"], out["y"] = p, x, y
        return out.view(np.void(out.dtype.itemsize)).ravel()

    kept_keys = key(owner, np.rint(coords[:, 0] * 1e7), np.rint(coords[:, 1] * 1e7))
    keep[index[np.isin(key(piece, xs[index], ys[index]), kept_keys)]] = True

    before = length_km(lon, lat, way_of[1:] == way_of[:-1])
    after = length_km(lon[keep], lat[keep], np.diff(way_of[keep]) == 0)
    print(f"kept {keep.sum()} of {len(refs)} points, road length {before:.0f} km -> {after:.0f} km ({100 * (after / before - 1):+.3f}%)", flush=True)
    if after < before * 0.995:
        sys.exit("roads got more than 0.5% shorter, refusing to write")

    node_ids, at = np.unique(refs[keep], return_index=True)
    nx, ny = lon[keep][at].tolist(), lat[keep][at].tolist()
    kept_refs = refs[keep]
    counts = np.bincount(way_of[keep], minlength=len(ends))
    cut = np.concatenate([[0], np.cumsum(counts)])
    with osmium.SimpleWriter(target, overwrite=True) as out:
        for i, x, y in zip(node_ids.tolist(), nx, ny):
            out.add_node(osmium.osm.mutable.Node(id=i, location=(x, y), tags=tagged.get(i, {})))
        for k, way in enumerate(osmium.FileProcessor(source, WAY)):
            out.add_way(way.replace(nodes=kept_refs[cut[k]:cut[k + 1]].tolist()))
    print(f"wrote {target} in {time.time() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
